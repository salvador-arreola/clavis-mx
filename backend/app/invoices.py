import logging
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from . import pey, store
from .access import Access
from .auth import require_role

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")
can_charge = require_role("owner", "demo")  # real money
can_invoice = require_role("owner", "demo", "sandbox")
in_sandbox = require_role("sandbox")


class NewInvoice(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    customerName: str = Field(min_length=1, max_length=120)
    concept: str = Field(min_length=1, max_length=40)
    totalCents: int = Field(strict=True, ge=1, le=100_000_000)


def _pey_failure(error: pey.PeyError) -> HTTPException:
    if error.status in (429, 503):
        return HTTPException(503, "El servicio de cobro está ocupado. Intenta en un momento.")
    return HTTPException(502, "No pudimos comunicarnos con el servicio de cobro.")


class Simulation(BaseModel):
    kind: Literal["full", "partial", "again"] = "full"


def _simulated_qr() -> dict:
    # Plain text: no banking app can read it as a CoDi charge.
    qr_id = "sim-" + secrets.token_hex(6)
    return {"id": qr_id, "qrString": f"SIMULACION DE CLAVIS. NO ES UN COBRO CODI. {qr_id}"}


@router.post("/invoices", status_code=201)
def create_invoice(body: NewInvoice, access: Access = Depends(can_invoice)):
    if access.role == "demo" and body.totalCents > store.DEMO_MAX_CENTS:
        raise HTTPException(422, "La cuenta demo permite cobros de hasta $1.00")
    try:
        return {"id": store.create_invoice(access.bid, body.customerName, body.concept, body.totalCents)}
    except store.QuotaExceeded:
        raise HTTPException(429, "Tu espacio de prueba llegó a su límite de facturas")


@router.post("/invoices/{invoice_id}/qr")
def create_qr(invoice_id: str, access: Access = Depends(can_invoice)):
    try:
        invoice, charge = store.begin_charge(access.bid, invoice_id, demo=access.role == "demo")
    except store.NotFound:
        raise HTTPException(404, "Factura no encontrada")
    except store.Conflict as e:
        raise HTTPException(409, str(e))
    except store.QuotaExceeded:
        raise HTTPException(429, "Límite de la cuenta demo alcanzado")
    if charge is None:
        amount = invoice["totalCents"] - invoice["paidCents"]
        try:
            if access.role == "sandbox":
                qr = _simulated_qr()
            else:
                qr = pey.create_qr(
                    amount_cents=amount, concept=invoice["concept"], expiration=store.QR_SECONDS,
                    num_ref=str(invoice["folio"]), metadata={"bid": access.bid, "invoiceId": invoice_id},
                )
        except pey.PeyError as e:
            store.release_charge(access.bid, invoice_id)
            raise _pey_failure(e)
        charge = store.finish_charge(access.bid, invoice_id, qr, amount)
    return {"qrString": charge["qrString"], "amountCents": charge["amountCents"], "expiresAt": charge["expiresAt"]}


@router.post("/invoices/{invoice_id}/sync")
def sync(invoice_id: str, access: Access = Depends(can_charge)):
    """Ask pey directly, in case a webhook did not arrive."""
    try:
        store.get_invoice(access.bid, invoice_id)
    except store.NotFound:
        raise HTTPException(404, "Factura no encontrada")
    recorded = 0
    try:
        for qr_id in store.invoice_charge_ids(access.bid, invoice_id):
            for tx in pey.qr_transactions(qr_id):
                if tx.get("status") != "PAID":
                    continue
                meta = tx.get("metadata") or {}
                recorded += store.record_payment(
                    transaction_id=tx["id"], qr_id=qr_id, amount_cents=store.to_cents(tx["amount"]),
                    date_paid=tx.get("datePaid"), tracking_key=meta.get("trackingKey"),
                    metadata=meta.get("externalMetadata"), source="sync",
                ) == "recorded"
    except pey.PeyError as e:
        raise _pey_failure(e)
    return {"recorded": recorded}


@router.post("/invoices/{invoice_id}/simulate-payment")
def simulate_payment(invoice_id: str, body: Simulation, access: Access = Depends(in_sandbox)):
    try:
        return {"result": store.simulate_payment(access.bid, invoice_id, body.kind)}
    except store.NotFound:
        raise HTTPException(404, "Factura no encontrada")
    except store.Conflict as e:
        raise HTTPException(409, str(e))


@router.get("/public/pay/{token}")
def public_pay(token: str):
    try:
        return store.public_invoice(token)
    except store.NotFound:
        raise HTTPException(404, "Cobro no encontrado")
