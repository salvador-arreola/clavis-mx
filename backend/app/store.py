"""Firestore writes for invoices, charges and payments. All money is integer cents."""
import secrets
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache

from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore

from .access import is_sandbox

QR_SECONDS = 7 * 24 * 3600
LOCK = timedelta(seconds=45)
DEMO_MAX_CENTS = 100
DEMO_DAILY_QRS = 30
SANDBOX_MAX_INVOICES = 50


class Conflict(Exception):
    pass


class NotFound(Exception):
    pass


class QuotaExceeded(Exception):
    pass


def now() -> datetime:
    return datetime.now(timezone.utc)


def to_cents(amount) -> int:
    return int((Decimal(str(amount)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


@lru_cache
def db() -> firestore.Client:
    return firestore.Client()


def _business(bid: str):
    return db().collection("businesses").document(bid)


def _invoice(bid: str, invoice_id: str):
    return _business(bid).collection("invoices").document(invoice_id)


def create_invoice(bid: str, customer: str, concept: str, total_cents: int) -> str:
    client = db()
    counter = _business(bid).collection("meta").document("counters")
    ref = _business(bid).collection("invoices").document()
    pay_token = secrets.token_urlsafe(24)

    @firestore.transactional
    def run(tx):
        folio = ((counter.get(transaction=tx).to_dict() or {}).get("folio") or 0) + 1
        if is_sandbox(bid) and folio > SANDBOX_MAX_INVOICES:
            raise QuotaExceeded
        if folio > 9_999_999:
            raise Conflict("No more folios")  # numRef holds 7 digits
        tx.set(counter, {"folio": folio}, merge=True)
        tx.create(ref, {
            "folio": folio, "customerName": customer, "concept": concept,
            "totalCents": total_cents, "paidCents": 0, "status": "pending",
            "payToken": pay_token, "activeCharge": None, "createdAt": now(),
        })
        # Top level, so the browser can never read it.
        tx.create(client.collection("pay_links").document(pay_token), {"bid": bid, "invoiceId": ref.id})

    run(client.transaction())
    return ref.id


def _active(invoice: dict) -> dict | None:
    charge = invoice.get("activeCharge")
    remaining = invoice["totalCents"] - invoice["paidCents"]
    if charge and charge["amountCents"] == remaining and charge["expiresAt"] > now() + timedelta(minutes=5):
        return charge
    return None


def begin_charge(bid: str, invoice_id: str, *, demo: bool) -> tuple[dict, dict | None]:
    """Return the invoice and its live QR, or take the lock so only one QR gets created."""
    client = db()
    ref = _invoice(bid, invoice_id)
    quota = _business(bid).collection("meta").document(f"qr-{now():%Y%m%d}")

    @firestore.transactional
    def run(tx):
        snap = ref.get(transaction=tx)
        if not snap.exists:
            raise NotFound
        invoice = snap.to_dict()
        remaining = invoice["totalCents"] - invoice["paidCents"]
        if remaining <= 0:
            raise Conflict("La factura ya está pagada")
        if charge := _active(invoice):
            return invoice, charge
        if (lock := invoice.get("chargeLock")) and lock > now() - LOCK:
            raise Conflict("Ya se está generando el cobro")
        if demo:
            used = (quota.get(transaction=tx).to_dict() or {}).get("count", 0)
            if remaining > DEMO_MAX_CENTS or used >= DEMO_DAILY_QRS:
                raise QuotaExceeded
            tx.set(quota, {"count": used + 1})
        tx.update(ref, {"chargeLock": now()})
        return invoice, None

    return run(client.transaction())


def release_charge(bid: str, invoice_id: str) -> None:
    _invoice(bid, invoice_id).update({"chargeLock": None})


def finish_charge(bid: str, invoice_id: str, qr: dict, amount_cents: int) -> dict:
    client = db()
    charge = {
        "id": qr["id"], "qrString": qr["qrString"], "amountCents": amount_cents,
        "expiresAt": now() + timedelta(seconds=QR_SECONDS),
    }
    batch = client.batch()
    batch.create(_business(bid).collection("charges").document(qr["id"]), {
        **charge, "kind": "qr", "invoiceId": invoice_id, "createdAt": now(),
    })
    batch.create(client.collection("charge_index").document(qr["id"]), {"bid": bid, "invoiceId": invoice_id})
    batch.update(_invoice(bid, invoice_id), {"activeCharge": charge, "chargeLock": None})
    batch.commit()
    return charge


def get_invoice(bid: str, invoice_id: str) -> dict:
    snap = _invoice(bid, invoice_id).get()
    if not snap.exists:
        raise NotFound
    return snap.to_dict()


def invoice_charge_ids(bid: str, invoice_id: str) -> list[str]:
    query = _business(bid).collection("charges").where(
        filter=firestore.FieldFilter("invoiceId", "==", invoice_id))
    return [d.id for d in query.stream()]


def public_invoice(token: str) -> dict:
    link = db().collection("pay_links").document(token).get()
    if not link.exists:
        raise NotFound
    target = link.to_dict()
    invoice = get_invoice(target["bid"], target["invoiceId"])
    charge = _active(invoice) if invoice["status"] in ("pending", "partial") else None
    return {
        "concept": invoice["concept"], "status": invoice["status"],
        "remainingCents": max(0, invoice["totalCents"] - invoice["paidCents"]),
        "qrString": charge["qrString"] if charge else None,
        "simulated": is_sandbox(target["bid"]),
    }


def record_payment(*, transaction_id: str, qr_id: str, amount_cents: int, date_paid: int | None,
                   tracking_key: str | None, metadata: dict | None, source: str) -> str:
    """Idempotent by transactionId, shared by the webhook and the polling fallback."""
    client = db()
    index = client.collection("charge_index").document(qr_id).get().to_dict()
    if not index:
        # Our own metadata covers a crash between creating the QR and indexing it.
        meta = metadata or {}
        bid, invoice_id = meta.get("bid"), meta.get("invoiceId")
        if (isinstance(bid, str) and isinstance(invoice_id, str) and bid and invoice_id
                and "/" not in bid + invoice_id and _invoice(bid, invoice_id).get().exists):
            index = {"bid": bid, "invoiceId": invoice_id}
    payment = {
        "chargeId": qr_id, "amountCents": amount_cents, "trackingKey": tracking_key, "source": source,
        "paidAt": datetime.fromtimestamp(date_paid, timezone.utc) if date_paid else now(),
        "recordedAt": now(),
    }
    if not index:
        try:
            client.collection("unmatched_payments").document(transaction_id).create(payment)
        except AlreadyExists:
            pass
        return "unmatched"

    bid, invoice_id = index["bid"], index["invoiceId"]
    # Simulated and real payments never mix.
    if is_sandbox(bid) != (source == "simulated"):
        raise RuntimeError("Payment source does not match the business")
    ref = _invoice(bid, invoice_id)
    pay_ref = _business(bid).collection("payments").document(transaction_id)

    @firestore.transactional
    def run(tx):
        if pay_ref.get(transaction=tx).exists:
            return "duplicate"
        invoice = ref.get(transaction=tx).to_dict()
        paid = invoice["paidCents"] + amount_cents
        total = invoice["totalCents"]
        status = "partial" if paid < total else "paid" if paid == total else "overpaid"
        tx.create(pay_ref, {**payment, "invoiceId": invoice_id})
        tx.update(ref, {"paidCents": paid, "status": status, "activeCharge": None, "lastPaidAt": payment["paidAt"]})
        return "recorded"

    return run(client.transaction())


def simulate_payment(bid: str, invoice_id: str, kind: str) -> str:
    """Pay a sandbox invoice. Amounts and ids are ours, so retries and double clicks count once."""
    if not is_sandbox(bid):
        raise RuntimeError("Only sandboxes can simulate payments")
    invoice = get_invoice(bid, invoice_id)
    remaining = invoice["totalCents"] - invoice["paidCents"]
    if kind == "again":
        if invoice["status"] != "paid":
            raise Conflict("Solo una factura pagada se puede pagar de nuevo")
        qr_id, tx_id, amount = invoice_charge_ids(bid, invoice_id)[0], f"SIM-{invoice_id}-again", invoice["totalCents"]
    else:
        charge = _active(invoice)
        if charge is None:
            raise Conflict("Genera un QR antes de simular el pago")
        if kind == "partial" and remaining < 2:
            raise Conflict("El monto es muy pequeño para un pago parcial")
        # One payment per QR: full and partial share the id.
        qr_id, tx_id = charge["id"], f"SIM-{charge['id']}"
        amount = remaining if kind == "full" else remaining // 2
    return record_payment(
        transaction_id=tx_id, qr_id=qr_id, amount_cents=amount, date_paid=None,
        tracking_key=None, metadata=None, source="simulated",
    )
