import json
import logging
import os
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError
from standardwebhooks.webhooks import Webhook, WebhookVerificationError

from . import cfdi, store

log = logging.getLogger(__name__)
router = APIRouter()
ID = r"^[A-Za-z0-9_-]{1,128}$"


class Metadata(BaseModel):
    trackingKey: str | None = None
    externalMetadata: dict | None = None
    # The payer's account, when pey sends it.
    clabe: str | None = None
    bankCode: int | str | None = None
    accountType: int | str | None = None


class Payment(BaseModel):
    transactionId: str = Field(pattern=ID)
    amount: Decimal = Field(gt=0, allow_inf_nan=False)
    datePaid: int | None = None
    metadata: Metadata = Metadata()


class QrPayment(Payment):
    codiQrId: str = Field(pattern=ID)


EVENTS = {"codi.qr.payment_received": QrPayment, "codi.pn.payment_received": Payment}


async def verified_event(request: Request) -> dict:
    secret = os.getenv("PEY_WEBHOOK_SECRET")
    if not secret:
        log.error("PEY_WEBHOOK_SECRET is not set")
        raise HTTPException(503, "Webhook not configured")
    raw = await request.body()  # the signature covers the exact bytes
    try:
        Webhook(secret).verify(raw, dict(request.headers))
        event = json.loads(raw)
    except (WebhookVerificationError, ValueError):
        raise HTTPException(400, "Invalid signature or body")
    if not isinstance(event, dict):
        raise HTTPException(400, "Invalid body")
    return event


@router.post("/api/webhooks/pey")
def pey_webhook(event: dict = Depends(verified_event)):
    # Errors below become a 5xx, so pey can deliver the event again.
    model = EVENTS.get(event.get("type"))
    if model is None:
        return {"result": "ignored"}
    try:
        payment = model.model_validate(event)
    except ValidationError:
        log.error("Signed event with an unexpected shape")
        raise HTTPException(422, "Unexpected payload")
    # A QR is matched by its id; a push request by the transaction id pey gave when it was sent.
    charge_id = payment.codiQrId if isinstance(payment, QrPayment) else payment.transactionId
    outcome = store.record_payment(
        transaction_id=payment.transactionId, charge_id=charge_id,
        amount_cents=store.to_cents(payment.amount), date_paid=payment.datePaid,
        tracking_key=payment.metadata.trackingKey, metadata=payment.metadata.externalMetadata,
        source="webhook", payer=payment.metadata.model_dump(include={"clabe", "bankCode", "accountType"}),
    )
    if outcome.result == "unmatched":
        log.error("Payment %s does not match any invoice", payment.transactionId)
    else:
        # The payment is safe in Firestore; a complement that fails stays visible and can be retried.
        cfdi.issue_payment_complements(outcome.bid, outcome.invoice_id)
    return {"result": outcome.result}
