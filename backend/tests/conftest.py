from types import SimpleNamespace
from uuid import uuid4

import pytest

from app import facturapi, mailer
from app.facturapi import FacturapiError


@pytest.fixture(autouse=True)
def fapi(monkeypatch):
    """In-memory Facturapi: keys are idempotent and complements must fit the balance, as in the real one."""
    state = SimpleNamespace(docs={}, keys={}, calls=[], fail=None, stamp_status="valid", cancel_mode="accepted")

    def check_fail(name):
        state.calls.append(name)
        if state.fail and state.fail[0] == name:
            error, state.fail = state.fail[1], None
            raise error

    def summary(doc):
        return {k: doc[k] for k in ("id", "status", "uuid", "series", "folio", "customerId", "cancellationStatus")}

    def add(key, kind, **extra):
        if key in state.keys:
            raise FacturapiError(409, "idempotency_key_in_use", "La llave ya se usó")
        series = "F" if kind == "I" else "P"
        doc = {"id": uuid4().hex[:24], "status": state.stamp_status, "uuid": str(uuid4()).upper(),
               "series": series, "folio": sum(d["series"] == series for d in state.docs.values()) + 1,
               "customerId": "cus_1", "cancellationStatus": "none", "type": kind, **extra}
        state.docs[doc["id"]] = doc
        state.keys[key] = doc["id"]
        return summary(doc)

    def create_invoice(*, customer, use, concept, total_cents, key, conditions=None):
        check_fail("create_invoice")
        return add(key, "I", customer=customer, use=use, concept=concept, total=total_cents, due=total_cents, reps=0,
                   conditions=conditions)

    def create_payment_complement(*, invoice_id, customer_id, amount_cents, paid_at, key):
        check_fail("create_payment_complement")
        invoice = state.docs[invoice_id]
        if key in state.keys:
            raise FacturapiError(409, "idempotency_key_in_use", "La llave ya se usó")
        if amount_cents > invoice["due"]:
            raise FacturapiError(400, "amount_exceeds_related_document_balance", "El monto excede el saldo")
        invoice["reps"] += 1
        rep = add(key, "P", invoice=invoice_id, amount=amount_cents, installment=invoice["reps"],
                  last_balance=invoice["due"], paid_at=paid_at)
        invoice["due"] -= amount_cents
        return rep

    def find(key):
        check_fail("find")
        return summary(state.docs[state.keys[key]]) if key in state.keys else None

    def get_invoice(invoice_id):
        check_fail("get_invoice")
        return summary(state.docs[invoice_id])

    def cancel_invoice(invoice_id, motive):
        check_fail("cancel_invoice")
        doc = state.docs[invoice_id]
        if state.cancel_mode == "accepted":
            doc.update(status="canceled", cancellationStatus="accepted")
        else:
            doc["cancellationStatus"] = state.cancel_mode
        return summary(doc)

    def download(invoice_id, fmt):
        check_fail("download")
        return (b"%PDF-1.4 " if fmt == "pdf" else b"<cfdi/> ") + invoice_id.encode()

    def download_cancellation(invoice_id, fmt):
        check_fail("download_cancellation")
        if state.docs[invoice_id]["status"] != "canceled":
            raise FacturapiError(404, "not_found")
        return (b"%PDF-1.4 acuse " if fmt == "pdf" else b"<Acuse/> ") + invoice_id.encode()

    for name, fn in [("create_invoice", create_invoice), ("create_payment_complement", create_payment_complement),
                     ("find", find), ("get_invoice", get_invoice), ("cancel_invoice", cancel_invoice),
                     ("download", download), ("download_cancellation", download_cancellation)]:
        monkeypatch.setattr(facturapi, name, fn)
    return state


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    """Captured emails. Set `outbox.fail` to a MailError to make the next send fail."""
    state = SimpleNamespace(sent=[], fail=None, keys={})

    def send(*, to, subject, html, text, attachments, key):
        if state.fail:
            error, state.fail = state.fail, None
            raise error
        if key in state.keys:  # Resend replays the first result for a repeated key
            return state.keys[key]
        state.sent.append(SimpleNamespace(to=to, subject=subject, html=html, text=text, key=key,
                                          files=[name for name, _ in attachments]))
        state.keys[key] = "msg_" + uuid4().hex[:8]
        return state.keys[key]

    monkeypatch.setattr(mailer, "send", send)
    return state
