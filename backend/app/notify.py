"""Emails to the business's customers: the invoice with its CoDi payment link, and a receipt per payment.

Sending never blocks or undoes the operation that triggered it: the outcome is stored on the invoice or
payment, and the dashboard can send it again.
"""
import logging
import os
from datetime import date, timedelta, timezone
from html import escape

from . import facturapi, mailer, store
from .access import is_sandbox

log = logging.getLogger(__name__)
MEXICO = timezone(timedelta(hours=-6))
MAX_SENDS = 5  # per invoice, counting resends


class NotAllowed(Exception):
    pass


def check_recipient(role: str, own_email: str | None, email: str | None) -> None:
    """Only the owner writes to third parties. Sandboxes and the demo can only email themselves,
    so a public sign-up cannot turn our domain into a spam relay."""
    if not email or role == "owner":
        return
    if not own_email or email.lower() != own_email.lower():
        raise NotAllowed("En esta cuenta solo puedes enviar correos a tu propio correo verificado.")


def _money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def _name(doc: dict) -> str:
    return f"{doc['series']}-{doc['folio']}" if doc.get("series") and doc.get("folio") else ""


MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
          "noviembre", "diciembre")


def _day(iso: str) -> str:
    year, month, day = (int(part) for part in iso.split("-"))
    return f"{day} de {MONTHS[month - 1]} de {year}"


def _privacy_url() -> str:
    return f"{os.getenv('APP_URL', 'https://app.clavis.mx')}/privacidad"


def _pay_url(invoice: dict) -> str:
    return f"{os.getenv('APP_URL', 'https://app.clavis.mx')}/pagar/{invoice['payToken']}"


FOOTER = {True: "Los comprobantes van adjuntos en PDF y XML. Se timbraron en el modo de pruebas del PAC y no tienen "
                "validez fiscal.",
          False: "Las facturas de Clavis se timbran en el modo de pruebas del PAC y no tienen validez fiscal."}


def _layout(title: str, rows: list[tuple[str, str]], paragraphs: list[str], button: tuple[str, str] | None,
            sandbox: bool, attached: bool = True) -> str:
    """Plain table layout with inline styles, which is what email clients render reliably. All input escaped."""
    cells = "".join(
        f'<tr><td style="padding:6px 0;color:#475569">{escape(k)}</td>'
        f'<td style="padding:6px 0;text-align:right;font-weight:600">{escape(v)}</td></tr>' for k, v in rows)
    text = "".join(f'<p style="margin:0 0 14px">{escape(p)}</p>' for p in paragraphs)
    cta = (f'<p style="margin:22px 0"><a href="{escape(button[1])}" style="display:inline-block;padding:12px 20px;'
           f'background:#1e3a5f;color:#ffffff;text-decoration:none;border-radius:4px;font-weight:600">'
           f'{escape(button[0])}</a></p>') if button else ""
    note = ('<p style="margin:0 0 8px;padding:8px 12px;background:#fdf0cc;color:#854d0e">Espacio de prueba: '
            'el cobro es simulado y no mueve dinero.</p>') if sandbox else ""
    return (
        '<div style="background:#f4f7fa;padding:24px 12px;font-family:Arial,Helvetica,sans-serif;color:#0f172a">'
        '<div style="max-width:520px;margin:0 auto;background:#ffffff;border:1px solid #d5dde6;padding:24px">'
        f'<p style="margin:0 0 18px;font-weight:700;color:#1e3a5f">Clavis</p>{note}'
        f'<h1 style="margin:0 0 16px;font-size:20px">{escape(title)}</h1>{text}'
        f'<table style="width:100%;border-collapse:collapse;margin:8px 0">{cells}</table>{cta}'
        f'<p style="margin:18px 0 0;font-size:12px;color:#475569">{FOOTER[attached]} '
        f'<a href="{escape(_privacy_url())}" style="color:#475569">Aviso de privacidad</a></p></div></div>')


def _text(title: str, rows: list[tuple[str, str]], paragraphs: list[str], button: tuple[str, str] | None,
          sandbox: bool, attached: bool = True) -> str:
    lines = (["Espacio de prueba: el cobro es simulado y no mueve dinero.", ""] if sandbox else []) + [title, ""]
    lines += paragraphs + [""] + [f"{k}: {v}" for k, v in rows]
    if button:
        lines += ["", f"{button[0]}: {button[1]}"]
    lines += ["", FOOTER[attached], f"Aviso de privacidad: {_privacy_url()}"]
    return "\n".join(lines)


def _attachments(doc: dict) -> list[tuple[str, bytes]]:
    name = _name(doc) or "comprobante"
    return [(f"{name}.{fmt}", facturapi.download(doc["id"], fmt)) for fmt in ("pdf", "xml")]


def _cancellation_attachments(doc: dict) -> list[tuple[str, bytes]]:
    name = f"acuse-cancelacion-{_name(doc) or 'factura'}"
    return [(f"{name}.{fmt}", facturapi.download_cancellation(doc["id"], fmt)) for fmt in ("pdf", "xml")]


def _deliver(to: str, title: str, subject: str, rows, paragraphs, button, sandbox, doc, key, files=_attachments) -> dict:
    try:
        attachments = files(doc)
        attached = bool(attachments)
        message_id = mailer.send(
            to=to, subject=subject, key=key, attachments=attachments,
            html=_layout(title, rows, paragraphs, button, sandbox, attached),
            text=_text(title, rows, paragraphs, button, sandbox, attached))
    except mailer.MailError as e:
        error = ("El envío de correos no está configurado" if e.status in (401, 403)
                 else "Se alcanzó el límite de envíos, intenta más tarde" if e.status == 429
                 else "El servicio de correo no respondió")
        return {"status": "failed", "to": to, "error": error, "at": store.now()}
    except facturapi.FacturapiError:
        return {"status": "failed", "to": to, "error": "No pudimos obtener los comprobantes", "at": store.now()}
    return {"status": "sent", "to": to, "id": message_id, "at": store.now()}


def invoice(bid: str, invoice_id: str) -> dict | None:
    """Email the invoice with its payment link. Returns the outcome, or None when there is nothing to send."""
    try:
        inv = store.get_invoice(bid, invoice_id)
        to, cfdi = (inv.get("customer") or {}).get("email"), inv.get("cfdi") or {}
        if not to or cfdi.get("status") != "valid" or inv.get("cancel"):
            return None
        attempt = store.count_mail(bid, invoice_id, MAX_SENDS)
        remaining = max(0, inv["totalCents"] - inv["paidCents"])
        name = _name(cfdi)
        rows = [("Concepto", inv["concept"]), ("Total", _money(inv["totalCents"]))]
        if inv.get("dueDate") and remaining:
            rows.append(("Fecha límite de pago", _day(inv["dueDate"])))
        if inv["paidCents"]:
            rows.append(("Saldo pendiente", _money(remaining)))
        rows.append(("Folio fiscal (UUID)", cfdi.get("uuid") or ""))
        paragraphs = [f"Hola, {inv['customer']['legalName']}:",
                      f"Te enviamos la factura {name}. Puedes pagarla con CoDi desde la app de tu banco: abre el "
                      "enlace, escanea el código y el pago se refleja al instante.",
                      "Usa siempre el enlace: el código caduca y se renueva solo cada vez que lo abres."]
        button = (f"Pagar {_money(remaining)} con CoDi", _pay_url(inv)) if remaining else None
        outcome = _deliver(to, f"Factura {name}", f"Factura {name} por {_money(inv['totalCents'])}",
                           rows, paragraphs, button, is_sandbox(bid), cfdi, f"invoice/{bid}/{invoice_id}/{attempt}")
        store.set_mail(bid, invoice_id, outcome)
        return outcome
    except store.QuotaExceeded:
        raise
    except Exception:
        log.exception("Invoice email for %s failed", invoice_id)
        return None


def reminder(bid: str, invoice_id: str, name: str) -> dict | None:
    """Payment reminder with the pay button. Wording depends on whether the invoice is already overdue."""
    try:
        inv = store.get_invoice(bid, invoice_id)
        to, cfdi = (inv.get("customer") or {}).get("email"), inv.get("cfdi") or {}
        remaining = max(0, inv["totalCents"] - inv["paidCents"])
        if not to or not remaining or inv.get("cancel"):
            return None
        invoice_name, due = _name(cfdi), inv.get("dueDate")
        today = store.today().isoformat()
        if due and due < today:
            title = f"Tu factura {invoice_name} venció el {_day(due)}"
            intro = "Te recordamos que esta factura tiene un saldo pendiente. Aún puedes pagarla con CoDi:"
        else:
            when = "hoy" if due == today else "mañana" if due and _next_day(today) == due else (
                f"el {_day(due)}" if due else "pronto")
            title = f"Tu factura {invoice_name} vence {when}"
            intro = "Te recordamos la fecha límite de pago. Puedes pagarla con CoDi desde la app de tu banco:"
        rows = [("Concepto", inv["concept"]), ("Saldo pendiente", _money(remaining))]
        if due:
            rows.append(("Fecha límite de pago", _day(due)))
        paragraphs = [f"Hola, {inv['customer']['legalName']}:", intro,
                      "Usa siempre el enlace: el código caduca y se renueva solo cada vez que lo abres."]
        return _deliver(to, title, title, rows, paragraphs, (f"Pagar {_money(remaining)} con CoDi", _pay_url(inv)),
                        is_sandbox(bid), cfdi, f"reminder/{bid}/{invoice_id}/{name}", lambda doc: [])
    except Exception:
        log.exception("Reminder email for %s failed", invoice_id)
        return {"status": "failed", "error": "Error inesperado", "at": store.now()}


def _next_day(iso: str) -> str:
    year, month, day = (int(part) for part in iso.split("-"))
    return (date(year, month, day) + timedelta(days=1)).isoformat()


MOTIVES = {"02": "se emitió con errores", "03": "la venta no se realizó"}


def cancellation(bid: str, invoice_id: str) -> None:
    """Tell the customer the invoice no longer counts, once the SAT accepted the cancellation.
    Its QR and push requests cannot be withdrawn, so ask them not to pay."""
    try:
        inv = store.get_invoice(bid, invoice_id)
        to, cfdi, cancel = (inv.get("customer") or {}).get("email"), inv.get("cfdi") or {}, inv.get("cancel") or {}
        if not to or cancel.get("status") != "accepted" or (inv.get("cancelMail") or {}).get("status") == "sent":
            return
        name = _name(cfdi)
        rows = [("Concepto", inv["concept"]), ("Total", _money(inv["totalCents"])),
                ("Folio fiscal (UUID)", cfdi.get("uuid") or "")]
        motive = MOTIVES.get(cancel.get("motive", ""))
        paragraphs = [f"Hola, {inv['customer']['legalName']}:",
                      f"La factura {name} quedó cancelada ante el SAT" + (f" porque {motive}." if motive else "."),
                      "Por favor no pagues el código QR ni las solicitudes de pago que recibiste para esta factura. "
                      "Si ya pagaste, te devolveremos el dinero a la cuenta de la que salió."]
        outcome = _deliver(to, f"Factura {name} cancelada", f"Factura {name} cancelada", rows, paragraphs, None,
                           is_sandbox(bid), cfdi, f"cancel/{bid}/{invoice_id}", _cancellation_attachments)
        store.set_cancel_mail(bid, invoice_id, outcome)
    except Exception:
        log.exception("Cancellation email for %s failed", invoice_id)


def receipt(bid: str, invoice_id: str, payment_id: str) -> None:
    """Email the payment complement once it is stamped."""
    try:
        inv = store.get_invoice(bid, invoice_id)
        payment = store.get_payment(bid, payment_id)
        to, rep = (inv.get("customer") or {}).get("email"), payment.get("rep") or {}
        if not to or rep.get("status") != "valid" or (payment.get("mail") or {}).get("status") == "sent":
            return
        remaining = max(0, inv["totalCents"] - inv["paidCents"])
        invoice_name = _name(inv.get("cfdi") or {})
        rows = [("Pago", _money(payment["appliedCents"])),
                ("Fecha", payment["paidAt"].astimezone(MEXICO).strftime("%d/%m/%Y %H:%M")),
                ("Saldo pendiente", _money(remaining)), ("Complemento de pago", _name(rep))]
        paragraphs = [f"Hola, {inv['customer']['legalName']}:",
                      f"Recibimos tu pago de la factura {invoice_name}. Te adjuntamos su complemento de pago."
                      + ("" if remaining else " La factura quedó pagada por completo.")]
        button = (f"Pagar el saldo de {_money(remaining)}", _pay_url(inv)) if remaining else None
        outcome = _deliver(to, "Recibimos tu pago", f"Recibimos tu pago de {_money(payment['appliedCents'])}",
                           rows, paragraphs, button, is_sandbox(bid), rep, f"receipt/{bid}/{payment_id}")
        store.set_payment_mail(bid, payment_id, outcome)
    except Exception:
        log.exception("Receipt email for %s failed", payment_id)
