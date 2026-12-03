from uuid import uuid4

import pytest

from app import pey, store
from test_cfdi import payments
from test_qr import CUSTOMER, api, body, event, inv, new, project, pytestmark, qr, send  # noqa: F401

PHONE = "5512345678"


@pytest.fixture
def phone(api, monkeypatch):
    """Fake pey push requests; `api.pushes` holds what was sent, `api.paid` what pey reports as paid."""
    api.pushes, api.paid = [], {}

    def create_push(**kw):
        api.pushes.append(kw)
        return "PN" + uuid4().hex[:20].upper()

    def transaction(tx_id):
        if tx_id not in api.paid:
            raise pey.PeyError(404)
        return api.paid[tx_id]

    monkeypatch.setattr(pey, "create_push", create_push)
    monkeypatch.setattr(pey, "transaction", transaction)
    return api


def push(api, iid, number=PHONE):
    return api.post(f"/api/invoices/{iid}/push", json={"phone": number, "consent": True} if number else {})


def pn_event(tx, amount, **extra):
    return {"type": "codi.pn.payment_received", "transactionId": tx, "amount": amount, "datePaid": 1796000000,
            "metadata": {"trackingKey": "k", "clabe": "012180001234567897"}, **extra}


def test_push_asks_for_the_remaining_balance(phone):
    iid = new(phone, 11600)
    send(phone, event(qr(phone, iid), 16))
    res = push(phone, iid)
    assert res.status_code == 200 and res.json()["amountCents"] == 10000
    [sent] = phone.pushes
    assert sent["phone"] == PHONE and sent["amount_cents"] == 10000 and sent["expiration"] == 900
    assert sent["num_ref"] == str(inv(phone, iid)["folio"])
    assert sent["metadata"] == {"bid": phone.bid, "invoiceId": iid}
    invoice = inv(phone, iid)
    assert invoice["lastPush"]["status"] == "pending" and invoice["customer"]["phone"] == PHONE


def test_phone_comes_from_the_invoice_or_the_request(phone):
    iid = new(phone)
    assert push(phone, iid, None).status_code == 422
    assert push(phone, iid, "55123").status_code == 422
    with_phone = phone.post("/api/invoices", json=body(customer={**CUSTOMER, "phone": PHONE})).json()["id"]
    assert push(phone, with_phone, None).status_code == 200 and phone.pushes[0]["phone"] == PHONE


def test_one_request_waits_at_a_time(phone):
    iid = new(phone)
    push(phone, iid)
    res = push(phone, iid)
    assert res.status_code == 409 and "esperando respuesta" in res.json()["detail"]
    store._invoice(phone.bid, iid).update({"lastPush.expiresAt": store.now()})
    assert push(phone, iid).status_code == 200 and len(phone.pushes) == 2


def test_payment_by_push_is_reconciled_with_its_complement(phone):
    iid = new(phone)
    push(phone, iid)
    tx = inv(phone, iid)["lastPush"]["id"]
    assert send(phone, pn_event(tx, 150)).json() == {"result": "recorded"}
    assert send(phone, pn_event(tx, 150)).json() == {"result": "duplicate"}
    invoice = inv(phone, iid)
    assert invoice["status"] == "paid" and invoice["lastPush"]["status"] == "paid"
    [payment] = payments(phone, iid)
    assert payment["chargeId"] == tx and payment["rep"]["status"] == "valid"
    assert payment["payer"] == {"clabe": "012180001234567897"}


def test_unknown_push_payment_is_set_aside(phone):
    assert send(phone, pn_event("PNUNKNOWN", 10)).json() == {"result": "unmatched"}


def test_push_with_our_metadata_survives_a_lost_index(phone):
    iid = new(phone)
    e = pn_event("PNLOST1", 150)
    e["metadata"]["externalMetadata"] = {"bid": phone.bid, "invoiceId": iid}
    assert send(phone, e).json() == {"result": "recorded"}
    assert inv(phone, iid)["status"] == "paid"


def test_failed_request_releases_the_lock(phone, monkeypatch):
    iid = new(phone)

    def fail(**kw):
        raise pey.PeyError(400)

    monkeypatch.setattr(pey, "create_push", fail)
    assert push(phone, iid).status_code == 503
    assert inv(phone, iid).get("lastPush") is None and inv(phone, iid)["pushLock"] is None


def test_push_rules(phone):
    paid = new(phone)
    send(phone, event(qr(phone, paid), 150))
    assert push(phone, paid).status_code == 409
    canceled = new(phone)
    phone.post(f"/api/invoices/{canceled}/cancel", json={"motive": "03"})
    assert push(phone, canceled).status_code == 409
    assert push(phone, "missing").status_code == 404
    other = new(phone)
    phone.as_role("owner", "b" + uuid4().hex)
    assert push(phone, other).status_code == 404
    assert phone.pushes == []


def test_requests_per_invoice_are_capped(phone, monkeypatch):
    monkeypatch.setattr(store, "MAX_PUSHES", 2)
    iid = new(phone)
    for _ in range(2):
        assert push(phone, iid).status_code == 200
        store._invoice(phone.bid, iid).update({"lastPush.expiresAt": store.now()})
    res = push(phone, iid)
    assert res.status_code == 409 and "2 solicitudes" in res.json()["detail"]


def test_demo_limits_apply_to_pushes(phone, monkeypatch):
    big = new(phone)
    phone.as_role("demo")
    assert push(phone, big).status_code == 429
    monkeypatch.setattr(store, "DEMO_DAILY_CHARGES", 1)
    small = new(phone, 100)
    assert push(phone, small).status_code == 200
    assert phone.post(f"/api/invoices/{new(phone, 100)}/qr").status_code == 429  # shared with QR codes


def test_sync_finds_a_push_paid_without_webhook_and_ignores_the_fee(phone):
    iid = new(phone)
    push(phone, iid)
    tx = inv(phone, iid)["lastPush"]["id"]
    assert phone.post(f"/api/invoices/{iid}/sync").json() == {"recorded": 0}
    phone.paid[tx] = {"id": tx, "status": "PAID", "amount": 152.5, "datePaid": 1796000000,
                      "amountBreakdown": {"base": 150, "tip": 0, "fee": 2.5}, "metadata": {"trackingKey": "k"}}
    assert phone.post(f"/api/invoices/{iid}/sync").json() == {"recorded": 1}
    assert inv(phone, iid)["paidCents"] == 15000 and inv(phone, iid)["status"] == "paid"


def test_paying_both_qr_and_push_leaves_the_excess_for_refund(phone):
    iid = new(phone)
    q = qr(phone, iid)
    push(phone, iid)
    send(phone, event(q, 150))
    send(phone, pn_event(inv(phone, iid)["lastPush"]["id"], 150))
    invoice = inv(phone, iid)
    assert invoice["status"] == "overpaid" and invoice["refundDueCents"] == 15000


def test_sandbox_push_is_simulated(phone, monkeypatch):
    def forbidden(**kw):
        raise AssertionError("pey must not be called from a sandbox")

    monkeypatch.setattr(pey, "create_push", forbidden)
    phone.bid = "sandbox-" + uuid4().hex
    phone.as_role("sandbox", phone.bid)
    iid = new(phone)
    sim = phone.post(f"/api/invoices/{iid}/simulate-payment", json={"kind": "push"})
    assert sim.status_code == 409
    assert push(phone, iid).status_code == 200
    assert inv(phone, iid)["lastPush"]["id"].startswith("SIMPN-")
    assert phone.post(f"/api/invoices/{iid}/simulate-payment", json={"kind": "push"}).json() == {"result": "recorded"}
    assert phone.post(f"/api/invoices/{iid}/simulate-payment", json={"kind": "push"}).status_code == 409
    invoice = inv(phone, iid)
    assert invoice["status"] == "paid" and invoice["lastPush"]["status"] == "paid"
