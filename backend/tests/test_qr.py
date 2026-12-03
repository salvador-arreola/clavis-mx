import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from standardwebhooks.webhooks import Webhook

from app import access, pey, store
from app.auth import current_access
from app.main import app

pytestmark = pytest.mark.skipif(not os.getenv("FIRESTORE_EMULATOR_HOST"), reason="needs the Firestore emulator")
SECRET = "whsec_dGVzdC1zZWNyZXQtdGVzdC1zZWNyZXQ="


@pytest.fixture(scope="module", autouse=True)
def project():
    patch = pytest.MonkeyPatch()
    patch.setenv("GOOGLE_CLOUD_PROJECT", "demo-clavis-tests")
    store.db.cache_clear()
    yield
    store.db.cache_clear()
    patch.undo()


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("PEY_WEBHOOK_SECRET", SECRET)
    c = TestClient(app, raise_server_exceptions=False)
    c.bid = "b" + uuid4().hex
    c.calls = []

    def as_role(role, bid=None, email=None):
        app.dependency_overrides[current_access] = lambda: access.Access(bid or c.bid, role, email)

    def fake_qr(**kw):
        c.calls.append(kw)
        qr_id = uuid4().hex[:10]
        return {"id": qr_id, "qrString": "qr-" + qr_id}

    monkeypatch.setattr(pey, "create_qr", fake_qr)
    c.as_role = as_role
    as_role("owner")
    yield c
    app.dependency_overrides.clear()


CUSTOMER = {"legalName": "ESCUELA KEMPER URGATE", "taxId": "EKU9003173C9", "taxSystem": "601", "zip": "42501",
            "use": "G03"}


def body(**change):
    return {"customer": CUSTOMER, "concept": "Servicio", "totalCents": 15000, "contactConsent": True, **change}


def new(api, cents=15000):
    res = api.post("/api/invoices", json=body(totalCents=cents))
    assert res.status_code == 201, res.text
    return res.json()["id"]


def qr(api, iid):
    res = api.post(f"/api/invoices/{iid}/qr")
    assert res.status_code == 200, res.text
    return res.json()["qrString"].removeprefix("qr-")


def event(qr_id, amount, tx=None, **extra):
    return {"type": "codi.qr.payment_received", "transactionId": tx or uuid4().hex, "codiQrId": qr_id,
            "amount": amount, "datePaid": 1796000000, "metadata": {"trackingKey": "k"}, **extra}


def send(api, body, secret=SECRET, when=None, tamper=False):
    raw = json.dumps(body)
    when = when or datetime.now(timezone.utc)
    sig = Webhook(secret).sign("msg_1", when, raw)
    return api.post("/api/webhooks/pey", content=raw + (" " if tamper else ""), headers={
        "webhook-id": "msg_1", "webhook-timestamp": str(int(when.timestamp())), "webhook-signature": sig})


def inv(api, iid):
    return store.get_invoice(api.bid, iid)


def test_qr_request(api):
    iid = new(api)
    qr(api, iid)
    call = api.calls[0]
    assert call["amount_cents"] == 15000 and call["num_ref"] == "1"
    assert call["metadata"] == {"bid": api.bid, "invoiceId": iid} and call["expiration"] >= 360


def test_folios_increase(api):
    assert [inv(api, new(api))["folio"] for _ in range(3)] == [1, 2, 3]


def test_qr_is_reused(api):
    iid = new(api)
    assert qr(api, iid) == qr(api, iid)
    assert len(api.calls) == 1


def test_concurrent_requests_create_one_qr(api, monkeypatch):
    iid, gate, original = new(api), threading.Event(), pey.create_qr

    def slow(**kw):
        gate.wait(5)
        return original(**kw)

    monkeypatch.setattr(pey, "create_qr", slow)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(api.post, f"/api/invoices/{iid}/qr")
        while not inv(api, iid).get("chargeLock"):
            pass
        second = api.post(f"/api/invoices/{iid}/qr")
        gate.set()
        assert first.result().status_code == 200
    assert second.status_code == 409 and len(api.calls) == 1


@pytest.mark.parametrize("status,expected", [(429, "ocupado"), (503, "ocupado"), (400, "comunicarnos"),
                                             (None, "comunicarnos"), (401, "no está configurado"),
                                             (403, "no está configurado")])
def test_pey_failure_releases_the_lock(api, monkeypatch, status, expected):
    iid, original = new(api), pey.create_qr

    def fail(**kw):
        raise pey.PeyError(status)

    monkeypatch.setattr(pey, "create_qr", fail)
    res = api.post(f"/api/invoices/{iid}/qr")
    assert res.status_code == 503 and expected in res.json()["detail"]
    monkeypatch.setattr(pey, "create_qr", original)
    qr(api, iid)


def test_exact_payment(api):
    iid = new(api)
    assert send(api, event(qr(api, iid), 150)).json() == {"result": "recorded"}
    got = inv(api, iid)
    assert got["status"] == "paid" and got["paidCents"] == 15000 and got["activeCharge"] is None
    assert api.post(f"/api/invoices/{iid}/qr").status_code == 409


def test_repeated_webhook_counts_once(api):
    iid = new(api)
    e = event(qr(api, iid), 150)
    assert [send(api, e).json()["result"] for _ in range(3)] == ["recorded", "duplicate", "duplicate"]
    assert inv(api, iid)["paidCents"] == 15000


def test_concurrent_webhooks_count_once(api):
    iid = new(api)
    e = event(qr(api, iid), 150)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: send(api, e), range(4)))
    # A contended transaction may answer 5xx; pey delivers again.
    assert send(api, e).status_code == 200
    assert inv(api, iid)["paidCents"] == 15000


def test_partial_then_rest(api):
    iid = new(api)
    send(api, event(qr(api, iid), 50.01))
    assert inv(api, iid)["status"] == "partial" and inv(api, iid)["paidCents"] == 5001
    second = qr(api, iid)
    assert api.calls[-1]["amount_cents"] == 9999
    send(api, event(second, 99.99))
    assert inv(api, iid)["status"] == "paid"


def test_paying_twice_is_overpaid(api):
    iid = new(api)
    q = qr(api, iid)
    send(api, event(q, 150))
    send(api, event(q, 150))
    assert inv(api, iid)["status"] == "overpaid" and inv(api, iid)["paidCents"] == 30000


@pytest.mark.parametrize("kw", [
    {"secret": "whsec_b3RoZXItc2VjcmV0LW90aGVyLXNlY3JldA=="}, {"tamper": True},
    {"when": datetime.now(timezone.utc) - timedelta(hours=1)},
])
def test_bad_signature_changes_nothing(api, kw):
    iid = new(api)
    assert send(api, event(qr(api, iid), 150), **kw).status_code == 400
    assert inv(api, iid)["paidCents"] == 0


def test_unsigned_webhook(api):
    assert api.post("/api/webhooks/pey", json={}).status_code == 400


def test_missing_secret_rejects(api, monkeypatch):
    monkeypatch.delenv("PEY_WEBHOOK_SECRET")
    assert send(api, event("x", 1)).status_code == 503


@pytest.mark.parametrize("extra", [{"amount": -1}, {"amount": "NaN"}, {"transactionId": "a/b"}, {"codiQrId": ""}])
def test_malformed_signed_event(api, extra):
    assert send(api, {**event("x", 1), **extra}).status_code == 422


def test_other_events_are_ignored(api):
    assert send(api, {"type": "bank.account.updated"}).json() == {"result": "ignored"}


def test_unmatched_payment_is_kept(api):
    e = event("unknown", 10)
    assert send(api, e).json() == {"result": "unmatched"} == send(api, e).json()
    assert store.db().collection("unmatched_payments").document(e["transactionId"]).get().exists


def test_metadata_covers_a_missing_index(api):
    iid = new(api)
    e = event("lost" + uuid4().hex[:6], 150, metadata={"externalMetadata": {"bid": api.bid, "invoiceId": iid}})
    assert send(api, e).json() == {"result": "recorded"}


def test_storage_failure_asks_for_retry(api, monkeypatch):
    def fail(**kw):
        raise RuntimeError
    monkeypatch.setattr(store, "record_payment", fail)
    assert send(api, event("x", 1)).status_code == 500


def test_sync_and_webhook_do_not_double_count(api, monkeypatch):
    iid = new(api)
    e = event(qr(api, iid), 150)
    monkeypatch.setattr(pey, "qr_transactions", lambda q: [
        {"id": e["transactionId"], "status": "PAID", "amount": 150, "datePaid": 1796000000},
        {"id": "pending", "status": "PENDING", "amount": 150}])
    assert api.post(f"/api/invoices/{iid}/sync").json() == {"recorded": 1}
    assert api.post(f"/api/invoices/{iid}/sync").json() == {"recorded": 0}
    assert send(api, e).json() == {"result": "duplicate"}
    assert inv(api, iid)["paidCents"] == 15000


def test_unknown_role_cannot_charge(api):
    iid = new(api)
    api.as_role("viewer")
    assert api.post("/api/invoices", json=body(totalCents=1)).status_code == 403
    assert api.post(f"/api/invoices/{iid}/qr").status_code == 403
    assert api.post(f"/api/invoices/{iid}/sync").status_code == 403


def test_other_business_is_not_found(api):
    iid = new(api)
    api.as_role("owner", "b" + uuid4().hex)
    assert api.post(f"/api/invoices/{iid}/qr").status_code == 404
    assert api.post(f"/api/invoices/{iid}/sync").status_code == 404


def test_demo_limits(api, monkeypatch):
    big = new(api)
    api.as_role("demo")
    assert api.post("/api/invoices", json=body(totalCents=101)).status_code == 422
    assert api.post(f"/api/invoices/{big}/qr").status_code == 429
    monkeypatch.setattr(store, "DEMO_DAILY_CHARGES", 1)
    qr(api, new(api, 100))
    assert api.post(f"/api/invoices/{new(api, 100)}/qr").status_code == 429


@pytest.mark.parametrize("change", [
    {"totalCents": 0}, {"totalCents": 1.5}, {"totalCents": "100"}, {"concept": "x" * 41},
    {"customer": {**CUSTOMER, "legalName": "  "}}, {"customer": {**CUSTOMER, "taxId": "EKU900317"}},
    {"customer": {**CUSTOMER, "taxSystem": "999"}}, {"customer": {**CUSTOMER, "zip": "4250"}},
    {"customer": {**CUSTOMER, "use": "P01"}}, {"customer": {**CUSTOMER, "email": "no-at"}}])
def test_invalid_invoice(api, change, fapi):
    assert api.post("/api/invoices", json=body(**change)).status_code == 422
    assert fapi.calls == []


def test_public_page_exposes_only_what_is_needed(api):
    iid = new(api)
    q = qr(api, iid)
    app.dependency_overrides.clear()
    url = f"/api/public/pay/{inv(api, iid)['payToken']}"
    assert api.get(url).json() == {
        "concept": "Servicio", "status": "pending", "remainingCents": 15000, "qrString": "qr-" + q,
        "simulated": False, "dueDate": (store.today() + timedelta(days=7)).isoformat(), "payable": False}
    send(api, event(q, 150))
    assert api.get(url).json()["qrString"] is None
    assert api.get(f"/api/public/pay/{iid}").status_code == 404


def test_expired_qr_is_replaced(api):
    iid = new(api)
    first = qr(api, iid)
    store._invoice(api.bid, iid).update({"activeCharge.expiresAt": store.now()})
    assert qr(api, iid) != first
