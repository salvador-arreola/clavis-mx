"""Facturapi client for CFDI 4.0: income invoices, payment complements and cancellations.

Never logs the API key or response bodies. Only test keys are accepted until real stamping is in scope.
"""
import logging
import os
from datetime import datetime

import httpx

log = logging.getLogger(__name__)
BASE = "https://www.facturapi.io/v2"
PRODUCT_KEY = "01010101"  # SAT catalog: "No existe en el catálogo"
UNIT_KEY = "E48"  # SAT catalog: unidad de servicio


class FacturapiError(Exception):
    def __init__(self, status: int | None, code: str | None = None, message: str | None = None):
        super().__init__(f"facturapi error: {status} {code}")
        self.status, self.code, self.message = status, code, message

    @property
    def rejected(self) -> bool:
        """The request itself was wrong (bad RFC, tax system, ...): retrying will not help."""
        return self.status in (400, 422)


def _key() -> str:
    key = os.getenv("FACTURAPI_KEY", "")
    if not key:
        log.error("FACTURAPI_KEY is not set")
        raise FacturapiError(401)
    if not key.startswith("sk_test_"):
        log.error("FACTURAPI_KEY is not a test key")
        raise FacturapiError(401)
    return key


def _request(method: str, path: str, *, raw: bool = False, **kwargs):
    try:
        res = httpx.request(
            method, os.getenv("FACTURAPI_BASE_URL", BASE) + path, timeout=30,
            headers={"Authorization": f"Bearer {_key()}", "Accept-Language": "es"}, **kwargs,
        )
    except httpx.HTTPError as e:
        log.warning("facturapi %s %s failed: %s", method, path, type(e).__name__)
        raise FacturapiError(None) from e
    if res.is_error:
        try:
            body = res.json()
        except ValueError:
            body = {}
        log.warning("facturapi %s %s returned %s %s log=%s", method, path, res.status_code,
                    body.get("code"), res.headers.get("X-Facturapi-Log-Id"))
        raise FacturapiError(res.status_code, body.get("code"), body.get("message"))
    if raw:
        return res
    try:
        return res.json()
    except ValueError as e:
        raise FacturapiError(res.status_code) from e


def _summary(doc: dict) -> dict:
    """The fields Clavis keeps from a Facturapi invoice."""
    return {
        "id": doc["id"], "status": doc.get("status"), "uuid": doc.get("uuid"),
        "series": doc.get("series"), "folio": doc.get("folio_number"),
        "customerId": (doc.get("customer") or {}).get("id"),
        "cancellationStatus": doc.get("cancellation_status"),
    }


def create_invoice(*, customer: dict, use: str, concept: str, total_cents: int, key: str,
                   conditions: str | None = None) -> dict:
    """Income invoice, PPD with payment form 99: it is charged after it is issued. Total includes 16% IVA.

    `key` is both the idempotency key and the external id, so a lost response can be found again.
    """
    doc = _request("POST", "/invoices", json={
        "customer": customer, "use": use,
        "payment_form": "99", "payment_method": "PPD",
        "items": [{"quantity": 1, "product": {
            "description": concept, "product_key": PRODUCT_KEY, "unit_key": UNIT_KEY,
            "price": total_cents / 100, "tax_included": True,
        }}],
        "external_id": key, "idempotency_key": key,
        **({"conditions": conditions} if conditions else {}),  # printed on the CFDI
    })
    return _summary(doc)


def create_payment_complement(*, invoice_id: str, customer_id: str, amount_cents: int, paid_at: datetime,
                              key: str) -> dict:
    # Facturapi works out the installment, previous balance and tax base.
    related = _request("GET", f"/invoices/{invoice_id}/payment-summary", params={"amount": amount_cents / 100})
    related.pop("total", None)  # returned here but rejected inside related_documents
    doc = _request("POST", "/invoices", json={
        "type": "P", "customer": customer_id, "external_id": key, "idempotency_key": key,
        "complements": [{"type": "pago", "data": {
            "payment_form": "03",  # CoDi settles over SPEI
            "date": paid_at.isoformat(),
            "related_documents": [related],
        }}],
    })
    return _summary(doc)


def find(key: str) -> dict | None:
    """After a 409 idempotency_key_in_use, the document that already holds the key."""
    data = _request("GET", "/invoices", params={"external_id": key, "limit": 5})
    docs = [d for d in data.get("data") or [] if d.get("external_id") == key]
    return _summary(docs[0]) if docs else None


def get_invoice(invoice_id: str) -> dict:
    return _summary(_request("GET", f"/invoices/{invoice_id}"))


def cancel_invoice(invoice_id: str, motive: str) -> dict:
    return _summary(_request("DELETE", f"/invoices/{invoice_id}", params={"motive": motive}))


def download(invoice_id: str, fmt: str) -> bytes:
    return _request("GET", f"/invoices/{invoice_id}/{fmt}", raw=True).content


def download_cancellation(invoice_id: str, fmt: str) -> bytes:
    """The SAT's acknowledgment that the invoice was canceled."""
    return _request("GET", f"/invoices/{invoice_id}/cancellation_receipt/{fmt}", raw=True).content
