"""CFDI lifecycle: stamp the invoice, issue a payment complement per payment, cancel unpaid invoices.

Firestore is the source of truth for money; Facturapi only for fiscal documents. Every Facturapi call
carries a key derived from our ids, so a retry finds the document instead of stamping it twice.
"""
import logging
from datetime import date, timedelta, timezone

from . import facturapi, notify, store
from .facturapi import FacturapiError

log = logging.getLogger(__name__)
MEXICO = timezone(timedelta(hours=-6))  # Mexico City has no daylight saving time since 2022
STUCK = timedelta(minutes=5)


def _issue(key: str, create) -> dict:
    try:
        return create()
    except FacturapiError as e:
        if e.status == 409 and e.code == "idempotency_key_in_use":
            # Already stamped, or still in progress: look it up instead of stamping again.
            if found := facturapi.find(key):
                return found
        raise


def stamp_invoice(bid: str, invoice_id: str, customer: dict, concept: str, total_cents: int,
                  due_date: date | None = None) -> dict:
    key = f"{bid}:{invoice_id}:I"
    fiscal = {
        "legal_name": customer["legalName"], "tax_id": customer["taxId"], "tax_system": customer["taxSystem"],
        "address": {"zip": customer["zip"]},  # no email: Clavis sends its own, with the payment link
    }
    return _issue(key, lambda: facturapi.create_invoice(
        customer=fiscal, use=customer["use"], concept=concept, total_cents=total_cents, key=key,
        conditions=f"Fecha límite de pago: {due_date:%d/%m/%Y}" if due_date else None))


def _rep_error(e: FacturapiError) -> str:
    return e.message or "No pudimos comunicarnos con el servicio de facturación"


def issue_payment_complements(bid: str, invoice_id: str) -> None:
    """Issue every complement this invoice owes, oldest payment first. Never raises: a failure stays visible."""
    if not store.take_rep_lease(bid, invoice_id):
        return  # another worker is on it and will pick up this payment too
    try:
        invoice = store.get_invoice(bid, invoice_id)
        cfdi = invoice.get("cfdi") or {}
        if cfdi.get("status") != "valid":
            return
        for payment_id, payment in store.payments_needing_rep(bid, invoice_id):
            key = f"{bid}:{payment_id}:P"
            try:
                rep = _issue(key, lambda: facturapi.create_payment_complement(
                    invoice_id=cfdi["id"], customer_id=cfdi["customerId"], amount_cents=payment["appliedCents"],
                    paid_at=payment["paidAt"].astimezone(MEXICO).replace(microsecond=0), key=key))
            except FacturapiError as e:
                log.warning("Payment complement for %s failed: %s", payment_id, e.code)
                store.set_rep(bid, payment_id, {"status": "failed", "error": _rep_error(e), "at": store.now()})
                break  # later installments depend on this one
            store.set_rep(bid, payment_id, rep)
            if rep["status"] != "valid":
                break  # pending at the SAT: the next installment waits for it
            notify.receipt(bid, invoice_id, payment_id)
    except Exception:
        log.exception("Payment complements for %s stopped", invoice_id)
    finally:
        store.release_rep_lease(bid, invoice_id)


def cancel(bid: str, invoice_id: str, motive: str) -> dict:
    invoice = store.begin_cancel(bid, invoice_id, motive)
    try:
        result = facturapi.cancel_invoice(invoice["cfdi"]["id"], motive)
    except FacturapiError:
        store.set_cancel(bid, invoice_id, None)
        raise
    state = _cancel_state(result, motive)
    store.set_cancel(bid, invoice_id, state, {**invoice["cfdi"], **result})
    notify.cancellation(bid, invoice_id)  # only once the SAT accepted it
    return state


def _cancel_state(doc: dict, motive: str) -> dict | None:
    if doc["status"] == "canceled":
        status = "accepted"
    elif doc.get("cancellationStatus") in ("pending", "verifying"):
        status = doc["cancellationStatus"]  # the customer has to accept it
    else:
        return None  # rejected, expired or never started: the invoice stays valid
    return {"status": status, "motive": motive, "updatedAt": store.now()}


def refresh(bid: str, invoice_id: str) -> None:
    """Catch up with anything still open at the SAT: stamping, a cancellation or a complement."""
    invoice = store.get_invoice(bid, invoice_id)
    cfdi = invoice.get("cfdi") or {}
    if not cfdi.get("id"):
        return
    cancel_state = invoice.get("cancel") or {}
    open_cancel = cancel_state.get("status") in ("pending", "verifying") or (
        cancel_state.get("status") == "requested" and cancel_state["requestedAt"] < store.now() - STUCK)
    if cfdi.get("status") == "pending" or open_cancel:
        current = {**cfdi, **facturapi.get_invoice(cfdi["id"])}
        if open_cancel:
            store.set_cancel(bid, invoice_id, _cancel_state(current, cancel_state.get("motive", "")), current)
            notify.cancellation(bid, invoice_id)
        else:
            store.set_cfdi(bid, invoice_id, current)
    if (store.get_invoice(bid, invoice_id).get("cancelMail") or {}).get("status") == "failed":
        notify.cancellation(bid, invoice_id)
    # A pending complement is looked up again through its key.
    issue_payment_complements(bid, invoice_id)
