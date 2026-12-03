"""Creating CoDi charges: QR codes and push requests. Shared by the dashboard, the payment page and reminders.

Store errors (NotFound, Conflict, QuotaExceeded) and pey.PeyError propagate; callers decide how to report them.
"""
import secrets

from . import pey, store
from .access import is_sandbox


def _simulated_qr() -> dict:
    # Plain text: no banking app can read it as a CoDi charge.
    qr_id = "sim-" + secrets.token_hex(6)
    return {"id": qr_id, "qrString": f"SIMULACION DE CLAVIS. NO ES UN COBRO CODI. {qr_id}"}


def ensure_qr(bid: str, invoice_id: str, *, demo: bool, public: bool = False) -> dict:
    """The invoice's live QR, creating one if needed: simulated in a sandbox, real otherwise."""
    invoice, charge = store.begin_charge(bid, invoice_id, demo=demo, public=public)
    if charge is None:
        amount = invoice["totalCents"] - invoice["paidCents"]
        seconds = store.qr_seconds(invoice)
        try:
            if is_sandbox(bid):
                qr = _simulated_qr()
            else:
                qr = pey.create_qr(
                    amount_cents=amount, concept=invoice["concept"], expiration=seconds,
                    num_ref=str(invoice["folio"]), metadata={"bid": bid, "invoiceId": invoice_id},
                )
        except pey.PeyError:
            store.release_charge(bid, invoice_id)
            raise
        charge = store.finish_charge(bid, invoice_id, qr, amount, seconds)
    return {"qrString": charge["qrString"], "amountCents": charge["amountCents"], "expiresAt": charge["expiresAt"]}


def send_push(bid: str, invoice_id: str, phone: str, *, demo: bool) -> dict:
    """Ask the customer's bank app for the remaining balance. Simulated in a sandbox."""
    invoice = store.begin_push(bid, invoice_id, phone, demo=demo)
    amount = invoice["totalCents"] - invoice["paidCents"]
    try:
        if is_sandbox(bid):
            transaction_id = "SIMPN-" + secrets.token_hex(8)  # no request reaches any phone
        else:
            transaction_id = pey.create_push(
                amount_cents=amount, phone=phone, concept=invoice["concept"], expiration=store.PUSH_SECONDS,
                num_ref=str(invoice["folio"]), metadata={"bid": bid, "invoiceId": invoice_id})
    except pey.PeyError:
        store.release_push(bid, invoice_id)
        raise
    push = store.finish_push(bid, invoice_id, transaction_id, phone, amount)
    return {"amountCents": amount, "expiresAt": push["expiresAt"]}
