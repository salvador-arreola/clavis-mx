"""pey API client. Never logs the API key or response bodies."""
import logging
import os

import httpx

from .access import is_sandbox

log = logging.getLogger(__name__)


class PeyError(Exception):
    def __init__(self, status: int | None):
        super().__init__(f"pey error: {status}")
        self.status = status


def _request(method: str, path: str, **kwargs) -> dict:
    key = os.getenv("PEY_API_KEY")
    if not key:
        log.error("PEY_API_KEY is not set")
        raise PeyError(401)
    base = os.getenv("PEY_BASE_URL", "https://api.pey.mx")
    try:
        res = httpx.request(
            method, base + path, headers={"Authorization": f"Bearer {key}"}, timeout=15, **kwargs
        )
    except httpx.HTTPError as e:
        log.warning("pey %s failed: %s", path, type(e).__name__)
        raise PeyError(None) from e
    if res.is_error:
        log.warning("pey %s returned %s", path, res.status_code)
        raise PeyError(res.status_code)
    try:
        return res.json()
    except ValueError as e:
        raise PeyError(res.status_code) from e


def create_qr(*, amount_cents: int, concept: str, expiration: int, num_ref: str, metadata: dict) -> dict:
    # Last line of defense: a sandbox must never reach the real API.
    if is_sandbox(metadata["bid"]):
        raise RuntimeError("Sandbox charges cannot use pey")
    body = {
        "amount": amount_cents / 100,
        "concept": concept[:40],
        "expiration": expiration,
        "numRef": num_ref,
        "metadata": metadata,
    }
    if account := os.getenv("PEY_BANK_ACCOUNT_ID"):
        body["bankAccountId"] = account
    data = _request("POST", "/codi/qr", json=body)
    if not data.get("id") or not data.get("qrString"):
        raise PeyError(None)
    return data


def create_push(*, amount_cents: int, phone: str, concept: str, expiration: int, num_ref: str,
                metadata: dict) -> str:
    """Ask the payer's bank app for a payment. Returns the transaction id the payment will carry."""
    if is_sandbox(metadata["bid"]):
        raise RuntimeError("Sandbox charges cannot use pey")
    body = {
        "amount": amount_cents / 100, "phoneNumber": phone, "concept": concept[:40],
        "expiration": expiration, "numRef": num_ref, "metadata": metadata,
    }
    if account := os.getenv("PEY_BANK_ACCOUNT_ID"):
        body["bankAccountId"] = account
    data = _request("POST", "/codi/pn", json=body)
    if not data.get("transactionId"):
        raise PeyError(None)
    return data["transactionId"]


def transaction(transaction_id: str) -> dict:
    return _request("GET", f"/transaction/{transaction_id}")


def base_amount(tx: dict):
    """What the charge asked for: `amount` can include a fee paid by the payer."""
    return (tx.get("amountBreakdown") or {}).get("base", tx["amount"])


def qr_transactions(qr_id: str) -> list[dict]:
    items, token = [], None
    for _ in range(10):
        data = _request("GET", f"/transaction/codi/qr/{qr_id}", params={"nextToken": token} if token else None)
        items += data.get("items") or []
        token = data.get("nextToken")
        if not token:
            break
    return items
