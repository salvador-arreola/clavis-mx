"""Local stand-in for the parts of the pey API we use. No real money, no network."""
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
