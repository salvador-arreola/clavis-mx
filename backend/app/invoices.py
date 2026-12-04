import logging
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import cfdi, charges, facturapi, notify, pey, reminders, store
from .access import DEMO, Access
from .auth import require_role

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")
can_charge = require_role("owner", "demo")  # real money
can_invoice = require_role("owner", "demo", "sandbox")
in_sandbox = require_role("sandbox")


# SAT catalogs, trimmed to what a small business invoicing services uses.
TAX_SYSTEMS = ("601", "603", "605", "606", "607", "608", "610", "611", "612", "614", "615", "616", "620",
               "621", "622", "623", "624", "625", "626")
Use = Literal["G01", "G03", "I04", "I08", "S01"]
EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class Customer(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    legalName: str = Field(min_length=1, max_length=254)
    taxId: str = Field(pattern=r"^[A-ZÑ&]{3,4}[0-9]{6}[A-Z0-9]{3}$")
    taxSystem: Literal[TAX_SYSTEMS]  # type: ignore[valid-type]
    zip: str = Field(pattern=r"^[0-9]{5}$")
    use: Use
    email: str | None = Field(default=None, max_length=254, pattern=EMAIL)
    phone: str | None = Field(default=None, pattern=r"^[0-9]{10}$")  # for CoDi push requests


# pey's terms (clause 9.2) make Clavis answer for the payer's consent before their phone or email is used. The
# business confirms it in the form, and each confirmation is recorded with who gave it and when.
CONSENT_REQUIRED = "Confirma que tu cliente aceptó recibir cobros y avisos en este correo o celular"


class NewInvoice(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    customer: Customer
    contactConsent: bool = False  # required when the customer has an email or a phone
    concept: str = Field(min_length=1, max_length=40)
    totalCents: int = Field(strict=True, ge=1, le=100_000_000)
    dueDate: date | None = None  # last day to pay; defaults to a week from today

    @field_validator("dueDate")
    @classmethod
    def reasonable(cls, value: date | None) -> date | None:
        # A past date is allowed (the invoice is born overdue, useful to show reminders), within limits.
        if value and not (store.today() - timedelta(days=30) <= value <= store.today() + timedelta(days=365)):
            raise ValueError("La fecha límite debe estar entre hace 30 días y dentro de un año")
        return value


class Resend(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    email: str | None = Field(default=None, max_length=254, pattern=EMAIL)  # new address, or keep the one on file
    consent: bool = False  # required for a new address


class Push(BaseModel):
    phone: str | None = Field(default=None, pattern=r"^[0-9]{10}$")  # new number, or keep the one on file
    consent: bool = False  # required for a new number


class Refund(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    trackingKey: str = Field(pattern=r"^[A-Za-z0-9]{1,30}$")  # SPEI clave de rastreo


class Cancellation(BaseModel):
    motive: Literal["02", "03"]  # errors without a replacement; the sale did not happen


# Provider failures answer 503, never 502 or 504: Cloudflare replaces those with its own page,
# and the dashboard would lose the message.
NOT_CONFIGURED = (401, 403)


def _cfdi_failure(error: facturapi.FacturapiError) -> HTTPException:
    if error.rejected and error.message:
        return HTTPException(422, f"El SAT o el PAC rechazaron la factura: {error.message}")
    if error.status in NOT_CONFIGURED:
        log.error("Facturapi refused the key (%s)", error.status)
        return HTTPException(503, "La facturación no está configurada: el PAC rechazó la llave de Clavis.")
    return HTTPException(503, "No pudimos comunicarnos con el servicio de facturación. Intenta en un momento.")


def _pey_failure(error: pey.PeyError) -> HTTPException:
    if error.status in NOT_CONFIGURED:
        log.error("pey refused the key (%s)", error.status)
        return HTTPException(503, "El cobro no está configurado: pey rechazó la llave de Clavis.")
    if error.status in (429, 503):
        return HTTPException(503, "El servicio de cobro está ocupado. Intenta en un momento.")
    return HTTPException(503, "No pudimos comunicarnos con el servicio de cobro. Intenta en un momento.")


class Simulation(BaseModel):
    kind: Literal["full", "partial", "again", "late", "push"] = "full"


def _spend_demo_mail(access: Access, email: str | None) -> None:
    """The demo can write to anyone, a few times a day: its password goes to several judges."""
    if access.role != "demo" or not email or email.lower() == (access.email or "").lower():
        return
    try:
        store.spend_demo_mail(access.bid)
    except store.MailQuota:
        raise HTTPException(429, f"La cuenta de demostración ya envió {store.DEMO_DAILY_MAILS} correos hoy. "
                                 "Deja el correo vacío o usa el de la cuenta")


@router.post("/invoices", status_code=201)
def create_invoice(body: NewInvoice, access: Access = Depends(can_invoice)):
    if access.role == "demo" and body.totalCents > store.DEMO_MAX_CENTS:
        raise HTTPException(422, "La cuenta demo permite cobros de hasta $1.00")
    customer = body.customer.model_dump(exclude_none=True)
    contacts = {channel: customer[channel] for channel in ("email", "phone") if customer.get(channel)}
    if contacts and not body.contactConsent:
        raise HTTPException(422, CONSENT_REQUIRED)
    try:
        notify.check_recipient(access.role, access.email, customer.get("email"))
    except notify.NotAllowed as e:
        raise HTTPException(422, str(e))
    _spend_demo_mail(access, customer.get("email"))
    try:
        store.check_quota(access.bid)
        invoice_id = store.new_invoice_id(access.bid)
        # Stamp first: an invoice the SAT rejects is never saved or charged.
        due = body.dueDate or store.today() + timedelta(days=7)
        stamped = cfdi.stamp_invoice(access.bid, invoice_id, customer, body.concept, body.totalCents, due)
        store.create_invoice(access.bid, invoice_id, customer, body.concept, body.totalCents, stamped, due,
                             consent=store.consent_record(access, contacts) if contacts else None)
    except store.QuotaExceeded:
        raise HTTPException(429, "Tu espacio de prueba llegó a su límite de facturas")
    except facturapi.FacturapiError as e:
        raise _cfdi_failure(e)
    mail = notify.invoice(access.bid, invoice_id) if customer.get("email") else None
    return {"id": invoice_id, "mail": mail and mail["status"]}


@router.post("/invoices/{invoice_id}/qr")
def create_qr(invoice_id: str, access: Access = Depends(can_invoice)):
    try:
        return charges.ensure_qr(access.bid, invoice_id, demo=access.role == "demo")
    except store.NotFound:
        raise HTTPException(404, "Factura no encontrada")
    except store.Conflict as e:
        raise HTTPException(409, str(e))
    except store.QuotaExceeded:
        raise HTTPException(429, "Límite de la cuenta demo alcanzado")
    except pey.PeyError as e:
        raise _pey_failure(e)


@router.post("/invoices/{invoice_id}/push")
def send_push(invoice_id: str, body: Push, access: Access = Depends(can_invoice)):
    """Send a CoDi payment request to the customer's phone, for the remaining balance."""
    try:
        on_file = (store.get_invoice(access.bid, invoice_id).get("customer") or {}).get("phone")
        phone = body.phone or on_file
        if not phone:
            raise HTTPException(422, "Escribe el celular del cliente (10 dígitos)")
        if phone != on_file:
            if not body.consent:
                raise HTTPException(422, CONSENT_REQUIRED)
            store.add_consent(access.bid, invoice_id, store.consent_record(access, {"phone": phone}))
        return charges.send_push(access.bid, invoice_id, phone, demo=access.role == "demo")
    except store.NotFound:
        raise HTTPException(404, "Factura no encontrada")
    except store.Conflict as e:
        raise HTTPException(409, str(e))
    except store.QuotaExceeded:
        raise HTTPException(429, "Límite de la cuenta demo alcanzado")
    except pey.PeyError as e:
        raise _pey_failure(e)


def _charge_transactions(bid: str, invoice_id: str):
    for qr_id in store.invoice_charges(bid, invoice_id, "qr"):
        yield qr_id, pey.qr_transactions(qr_id)
    for push_id in store.invoice_charges(bid, invoice_id, "push"):
        try:
            yield push_id, [pey.transaction(push_id)]
        except pey.PeyError as e:
            if e.status != 404:  # not paid yet
                raise


@router.post("/invoices/{invoice_id}/sync")
def sync(invoice_id: str, access: Access = Depends(can_charge)):
    """Ask pey directly, in case a webhook did not arrive."""
    try:
        store.get_invoice(access.bid, invoice_id)
    except store.NotFound:
        raise HTTPException(404, "Factura no encontrada")
    recorded = 0
    try:
        for charge_id, txs in _charge_transactions(access.bid, invoice_id):
            for tx in txs:
                if tx.get("status") != "PAID":
                    continue
                meta = tx.get("metadata") or {}
                recorded += store.record_payment(
                    transaction_id=tx["id"], charge_id=charge_id, amount_cents=store.to_cents(pey.base_amount(tx)),
                    date_paid=tx.get("datePaid"), tracking_key=meta.get("trackingKey"),
                    metadata=meta.get("externalMetadata"), source="sync", payer=meta,
                ).result == "recorded"
    except pey.PeyError as e:
        raise _pey_failure(e)
    cfdi.issue_payment_complements(access.bid, invoice_id)
    return {"recorded": recorded}


@router.post("/invoices/{invoice_id}/simulate-payment")
def simulate_payment(invoice_id: str, body: Simulation, access: Access = Depends(in_sandbox)):
    try:
        outcome = store.simulate_payment(access.bid, invoice_id, body.kind)
    except store.NotFound:
        raise HTTPException(404, "Factura no encontrada")
    except store.Conflict as e:
        raise HTTPException(409, str(e))
    cfdi.issue_payment_complements(access.bid, invoice_id)
    return {"result": outcome.result}


@router.post("/invoices/{invoice_id}/cancel")
def cancel(invoice_id: str, body: Cancellation, access: Access = Depends(can_invoice)):
    try:
        return {"cancel": cfdi.cancel(access.bid, invoice_id, body.motive)}
    except store.NotFound:
        raise HTTPException(404, "Factura no encontrada")
    except store.Conflict as e:
        raise HTTPException(409, str(e))
    except facturapi.FacturapiError as e:
        if e.rejected and e.message:
            raise HTTPException(422, f"El SAT o el PAC rechazaron la cancelación: {e.message}")
        raise _cfdi_failure(e)


@router.post("/invoices/{invoice_id}/email")
def email_invoice(invoice_id: str, body: Resend, access: Access = Depends(can_invoice)):
    """Send the invoice again, optionally to a new address."""
    try:
        invoice = store.get_invoice(access.bid, invoice_id)
        email = body.email or (invoice.get("customer") or {}).get("email")
        if not email:
            raise HTTPException(422, "Escribe el correo del cliente")
        notify.check_recipient(access.role, access.email, email)
        if invoice.get("cancel"):
            raise HTTPException(409, "La factura está cancelada")
        if (invoice.get("cfdi") or {}).get("status") != "valid":
            raise HTTPException(409, "La factura aún no está timbrada")
        if body.email and body.email.lower() != ((invoice.get("customer") or {}).get("email") or "").lower():
            if not body.consent:
                raise HTTPException(422, CONSENT_REQUIRED)
            store.add_consent(access.bid, invoice_id, store.consent_record(access, {"email": body.email}))
        if body.email:
            store.set_customer_email(access.bid, invoice_id, body.email)
        _spend_demo_mail(access, email)
        mail = notify.invoice(access.bid, invoice_id)
    except store.NotFound:
        raise HTTPException(404, "Factura no encontrada")
    except notify.NotAllowed as e:
        raise HTTPException(422, str(e))
    except store.QuotaExceeded:
        raise HTTPException(429, f"Esta factura ya se envió {notify.MAX_SENDS} veces")
    if not mail:
        raise HTTPException(409, "No hay nada que enviar para esta factura")
    if mail["status"] != "sent":
        raise HTTPException(503, mail["error"])
    return {"mail": mail}


class Reminders(BaseModel):
    enabled: bool


@router.post("/invoices/{invoice_id}/remind")
def remind_now(invoice_id: str, access: Access = Depends(can_invoice)):
    """Send a reminder now, outside the schedule (up to five per invoice)."""
    try:
        result = reminders.send(access.bid, invoice_id, None)
    except store.NotFound:
        raise HTTPException(404, "Factura no encontrada")
    except store.Conflict as e:
        raise HTTPException(409, str(e))
    except store.QuotaExceeded:
        raise HTTPException(429, f"Esta factura ya recibió {store.MAX_MANUAL_REMINDERS} recordatorios manuales")
    if result["status"] == "skipped" and not (result["email"] or result["push"]):
        raise HTTPException(422, "La factura no tiene correo ni celular para recordarle")
    return {"reminder": result}


@router.post("/invoices/{invoice_id}/reminders")
def set_reminders(invoice_id: str, body: Reminders, access: Access = Depends(can_invoice)):
    try:
        store.set_reminders_enabled(access.bid, invoice_id, body.enabled)
    except store.NotFound:
        raise HTTPException(404, "Factura no encontrada")
    return {"enabled": body.enabled}


@router.post("/payments/{payment_id}/refund")
def register_refund(payment_id: str, body: Refund, access: Access = Depends(can_invoice)):
    """The business sends the money from its bank; Clavis keeps the SPEI tracking key as proof."""
    try:
        return {"refund": store.register_refund(access.bid, payment_id, body.trackingKey.upper())}
    except store.NotFound:
        raise HTTPException(404, "Pago no encontrado")
    except store.Conflict as e:
        raise HTTPException(409, str(e))


@router.post("/invoices/{invoice_id}/cfdi/refresh")
def refresh_cfdi(invoice_id: str, access: Access = Depends(can_invoice)):
    """Check stamping, cancellation and payment complements that were left open at the SAT."""
    try:
        cfdi.refresh(access.bid, invoice_id)
    except store.NotFound:
        raise HTTPException(404, "Factura no encontrada")
    except facturapi.FacturapiError as e:
        raise _cfdi_failure(e)
    return {"ok": True}


def _file(doc: dict | None, fmt: str, name: str) -> Response:
    if not doc or not doc.get("id") or doc.get("status") not in ("valid", "canceled"):
        raise HTTPException(404, "El documento aún no está timbrado")
    try:
        content = facturapi.download(doc["id"], fmt)
    except facturapi.FacturapiError as e:
        raise _cfdi_failure(e)
    media = "application/pdf" if fmt == "pdf" else "application/xml"
    return Response(content, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{name}.{fmt}"', "Cache-Control": "private, no-store"})


def _name(doc: dict, fallback: str) -> str:
    series, folio = doc.get("series"), doc.get("folio")
    return f"{series}-{folio}" if series and folio else fallback


@router.get("/invoices/{invoice_id}/cfdi.{fmt}")
def invoice_file(invoice_id: str, fmt: Literal["xml", "pdf"], access: Access = Depends(can_invoice)):
    try:
        doc = store.get_invoice(access.bid, invoice_id).get("cfdi")
    except store.NotFound:
        raise HTTPException(404, "Factura no encontrada")
    return _file(doc, fmt, _name(doc or {}, "factura"))


@router.get("/payments/{payment_id}/rep.{fmt}")
def payment_file(payment_id: str, fmt: Literal["xml", "pdf"], access: Access = Depends(can_invoice)):
    try:
        doc = store.get_payment(access.bid, payment_id).get("rep")
    except store.NotFound:
        raise HTTPException(404, "Pago no encontrado")
    return _file(doc, fmt, _name(doc or {}, "complemento-de-pago"))


@router.post("/public/pay/{token}/qr")
def public_qr(token: str):
    """The payment page asks for a fresh QR when the last one expired. No sign-in: the token is the secret."""
    try:
        target = store.pay_link(token)
        charges.ensure_qr(target["bid"], target["invoiceId"], demo=target["bid"] == DEMO, public=True)
    except store.NotFound:
        raise HTTPException(404, "Cobro no encontrado")
    except store.Conflict as e:
        raise HTTPException(409, str(e))
    except store.QuotaExceeded:
        raise HTTPException(429, "Se generaron demasiados códigos hoy. Pide ayuda a quien te cobra.")
    except pey.PeyError as e:
        raise _pey_failure(e)
    return store.public_invoice(token)


@router.get("/public/pay/{token}")
def public_pay(token: str):
    try:
        return store.public_invoice(token)
    except store.NotFound:
        raise HTTPException(404, "Cobro no encontrado")
