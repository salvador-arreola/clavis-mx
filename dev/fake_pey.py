"""Local stand-in for the parts of the pey API we use, plus Resend's send endpoint. No real money or email."""
import json
import os
import secrets
import time
from datetime import datetime, timezone

import httpx
from fastapi import Body, FastAPI, HTTPException
from standardwebhooks.webhooks import Webhook

app = FastAPI()
qrs: dict[str, dict] = {}
emails: list[dict] = []


@app.post("/codi/qr", status_code=201)
def create(body: dict = Body()):
    if 0 < body.get("expiration", 0) < 360 or len(body.get("concept", "")) > 40:
        raise HTTPException(400)
    qr_id = secrets.token_hex(5)
    qrs[qr_id] = {**body, "transactions": []}
    return {"id": qr_id, "qrString": json.dumps({"TYP": 1, "v": "01", "ic": 0, "IDC": qr_id})}


@app.get("/transaction/codi/qr/{qr_id}")
def transactions(qr_id: str):
    if qr_id not in qrs:
        raise HTTPException(404)
    return {"items": qrs[qr_id]["transactions"], "nextToken": None}


@app.post("/simulate/{qr_id}")
def simulate(qr_id: str, amount: float | None = None, webhook: bool = True):
    if qr_id not in qrs:
        raise HTTPException(404)
    qr = qrs[qr_id]
    paid = amount if amount is not None else qr["amount"]
    tx = "TX" + secrets.token_hex(12).upper()
    when = int(time.time())
    # Like pey, the payer's account comes in the metadata.
    meta = {"trackingKey": secrets.token_hex(5), "clabe": "012180001234567897", "bankCode": 40012, "accountType": 40,
            "externalMetadata": qr.get("metadata", {})}
    qr["transactions"].insert(0, {
        "id": tx, "status": "PAID", "amount": paid, "paymentMethod": "CODI", "datePaid": when, "metadata": meta})
    if not webhook:
        return {"transactionId": tx}
    payload = json.dumps({
        "type": "codi.qr.payment_received", "transactionId": tx, "codiQrId": qr_id, "amount": paid,
        "concept": qr.get("concept"), "numRef": qr.get("numRef"), "datePaid": when, "metadata": meta})
    msg, sent = "msg_" + secrets.token_hex(8), datetime.now(timezone.utc)
    headers = {
        "content-type": "application/json", "webhook-id": msg, "webhook-timestamp": str(int(sent.timestamp())),
        "webhook-signature": Webhook(os.environ["PEY_WEBHOOK_SECRET"]).sign(msg, sent, payload)}
    res = httpx.post(os.environ["WEBHOOK_URL"], content=payload, headers=headers, timeout=30)
    return {"transactionId": tx, "webhook": res.status_code, "body": res.text}


pushes: dict[str, dict] = {}


@app.post("/codi/pn")
def create_push(body: dict = Body()):
    if body.get("expiration", 360) < 360 or len(str(body.get("phoneNumber", ""))) != 10:
        raise HTTPException(400)
    tx = "PN" + secrets.token_hex(12).upper()
    pushes[tx] = {**body, "status": "PENDING"}
    return {"transactionId": tx, "codiId": secrets.token_hex(10)}


@app.get("/transaction/{tx}")
def get_transaction(tx: str):
    push = pushes.get(tx)
    if not push or push["status"] != "PAID":
        raise HTTPException(404)
    return push["transaction"]


@app.post("/simulate-push/{tx}")
def simulate_push(tx: str, webhook: bool = True):
    """The payer accepts the request in their bank app."""
    if tx not in pushes:
        raise HTTPException(404)
    push, when = pushes[tx], int(time.time())
    meta = {"trackingKey": secrets.token_hex(5), "clabe": "012180001234567897", "bankCode": 40012, "accountType": 40,
            "externalMetadata": push.get("metadata", {})}
    push.update(status="PAID", transaction={
        "id": tx, "status": "PAID", "amount": push["amount"] + 2.5,
        "amountBreakdown": {"base": push["amount"], "tip": 0, "fee": 2.5}, "paymentMethod": "CODI",
        "payableType": "API_CODI_PN", "datePaid": when, "metadata": meta})
    if not webhook:
        return {"transactionId": tx}
    payload = json.dumps({"type": "codi.pn.payment_received", "transactionId": tx, "amount": push["amount"],
                          "concept": push.get("concept"), "numRef": push.get("numRef"), "datePaid": when,
                          "metadata": meta})
    msg, sent = "msg_" + secrets.token_hex(8), datetime.now(timezone.utc)
    headers = {
        "content-type": "application/json", "webhook-id": msg, "webhook-timestamp": str(int(sent.timestamp())),
        "webhook-signature": Webhook(os.environ["PEY_WEBHOOK_SECRET"]).sign(msg, sent, payload)}
    res = httpx.post(os.environ["WEBHOOK_URL"], content=payload, headers=headers, timeout=30)
    return {"transactionId": tx, "webhook": res.status_code, "body": res.text}


@app.post("/emails")
def send_email(body: dict = Body()):
    """Resend stand-in: keeps messages in memory. GET /emails lists them, newest first."""
    message = {"id": "msg_" + secrets.token_hex(6), "to": body.get("to"), "subject": body.get("subject"),
               "html": body.get("html"), "attachments": [a.get("filename") for a in body.get("attachments") or []]}
    emails.insert(0, message)
    return {"id": message["id"]}


@app.get("/emails")
def list_emails():
    return emails
