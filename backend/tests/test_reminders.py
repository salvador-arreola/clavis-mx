from datetime import date, timedelta
from uuid import uuid4

import pytest

from app import jobs, store
from app.main import app
from test_email import WITH_EMAIL
from test_push import PHONE, phone  # noqa: F401
from test_qr import CUSTOMER, api, body, event, inv, project, pytestmark, qr, send  # noqa: F401

DUE = date(2026, 12, 9)  # a Wednesday


def invoice(**change):
    return {"totalCents": 100, "paidCents": 0, "dueDate": DUE.isoformat(), "cfdi": {"status": "valid"}, **change}


@pytest.mark.parametrize("offset,sent,expected", [
    (-2, [], None),
    (-1, [], "before"),
    (0, [], "before"),             # Tuesday's reminder fell on a day without a run
    (0, ["before"], None),
    (1, ["before"], "d1"),
    (1, [], "d1"),                 # once overdue, "vence mañana" is skipped
    (2, ["d1"], None),
    (3, ["d1"], "d3"),
    (5, [], "d3"),                 # missed runs: only the latest step
    (7, ["d1", "d3"], "d7"),
    (20, ["d7"], None),            # no more automatic reminders
])
def test_reminder_schedule(offset, sent, expected):
    day = DUE + timedelta(days=offset)
    assert store.reminder_due(invoice(reminders={"steps": {s: {} for s in sent}}), day) == expected


@pytest.mark.parametrize("change", [
    {"reminders": {"enabled": False}}, {"paidCents": 100}, {"cancel": {"status": "accepted"}},
    {"dueDate": None}, {"cfdi": {"status": "pending"}}])
def test_no_reminder_for(change):
    assert store.reminder_due(invoice(**change), DUE + timedelta(days=1)) is None


@pytest.fixture
def clock(monkeypatch):
    """Move Clavis's "today" (Mexico City) without touching real timestamps."""
    def at(day):
        monkeypatch.setattr(store, "today", lambda: day)
    return at


@pytest.fixture
def job(api, monkeypatch):
    monkeypatch.setenv("JOB_AUDIENCE", "https://api.example/jobs")
    monkeypatch.setenv("JOB_SERVICE_ACCOUNT", "scheduler@example.iam.gserviceaccount.com")
    claims = {"email": "scheduler@example.iam.gserviceaccount.com", "email_verified": True}
    monkeypatch.setattr(jobs.id_token, "verify_oauth2_token", lambda token, request, audience: (
        claims if token == "good" and audience == "https://api.example/jobs" else (_ for _ in ()).throw(ValueError())))
    return lambda token="good": api.post("/api/jobs/reminders", headers={"Authorization": f"Bearer {token}"})


def create(api, due, customer=None):
    res = api.post("/api/invoices", json=body(customer=customer or {**WITH_EMAIL, "phone": PHONE},
                                               dueDate=due.isoformat()))
    assert res.status_code == 201, res.text
    return res.json()["id"]


def steps(api, iid):
    return (inv(api, iid).get("reminders") or {}).get("steps") or {}


def test_overdue_invoice_gets_email_and_push_once(api, phone, outbox, job, clock):
    today = store.today()
    iid = create(api, today - timedelta(days=1))
    outbox.sent.clear()
    assert job().status_code == 200
    step = steps(api, iid)["d1"]
    assert step["status"] == "sent" and step["email"]["status"] == "sent" and step["push"] == {"status": "sent"}
    [mail] = [m for m in outbox.sent if m.key == f"reminder/{api.bid}/{iid}/d1"]
    assert "venció" in mail.subject and "Pagar $150.00 con CoDi" in mail.html and mail.files == []
    assert "van adjuntos" not in mail.html
    pushes = [p for p in phone.pushes if p["metadata"]["invoiceId"] == iid]
    assert len(pushes) == 1
    job()
    assert len([m for m in outbox.sent if iid in m.key]) == 1
    clock(today + timedelta(days=2))  # three days overdue
    job()
    assert steps(api, iid)["d3"]["email"]["status"] == "sent"


def test_day_before_is_email_only(api, phone, outbox, job, clock):
    iid = create(api, store.today() + timedelta(days=1))
    job()
    step = steps(api, iid)["before"]
    assert step["push"] is None and step["email"]["status"] == "sent"
    assert [m.subject for m in outbox.sent if m.key.startswith("reminder/")][-1].endswith("vence mañana")
    assert not [p for p in phone.pushes if p["metadata"]["invoiceId"] == iid]


def test_waiting_push_is_not_repeated(api, phone, outbox, job):
    iid = create(api, store.today() - timedelta(days=1))
    api.post(f"/api/invoices/{iid}/push", json={})
    job()
    step = steps(api, iid)["d1"]
    assert step["push"]["status"] == "skipped" and step["email"]["status"] == "sent" and step["status"] == "sent"


def test_paid_canceled_and_disabled_invoices_are_left_alone(api, phone, outbox, job):
    yesterday = store.today() - timedelta(days=1)
    paid = create(api, yesterday)
    send(api, event(qr(api, paid), 150))
    canceled = create(api, yesterday)
    api.post(f"/api/invoices/{canceled}/cancel", json={"motive": "03"})
    disabled = create(api, yesterday)
    assert api.post(f"/api/invoices/{disabled}/reminders", json={"enabled": False}).json() == {"enabled": False}
    job()
    assert steps(api, paid) == steps(api, canceled) == steps(api, disabled) == {}


def test_sandbox_reminders_stay_simulated(api, phone, outbox, job, monkeypatch):
    from app import pey

    def forbidden(**kw):
        raise AssertionError("pey must not be called from a sandbox")

    monkeypatch.setattr(pey, "create_push", forbidden)
    api.bid = "sandbox-" + uuid4().hex
    api.as_role("sandbox", api.bid, "yo@example.com")
    iid = create(api, store.today() - timedelta(days=1), {**CUSTOMER, "email": "yo@example.com", "phone": PHONE})
    job()
    assert steps(api, iid)["d1"]["push"] == {"status": "sent"}
    assert inv(api, iid)["lastPush"]["id"].startswith("SIMPN-")


def test_job_requires_the_scheduler(api, job, monkeypatch):
    assert job("bad").status_code == 401
    assert api.post("/api/jobs/reminders").status_code == 401
    monkeypatch.setenv("JOB_SERVICE_ACCOUNT", "someone-else@example.iam.gserviceaccount.com")
    assert job().status_code == 403
    monkeypatch.delenv("JOB_AUDIENCE")
    assert job().status_code == 503


def test_manual_reminder(api, phone, outbox, monkeypatch):
    iid = create(api, store.today() + timedelta(days=5))
    res = api.post(f"/api/invoices/{iid}/remind")
    assert res.status_code == 200 and res.json()["reminder"]["name"] == "manual-1"
    assert outbox.sent[-1].subject.startswith("Tu factura F-1 vence el")
    assert steps(api, iid)["manual-1"]["push"] == {"status": "sent"}
    monkeypatch.setattr(store, "MAX_MANUAL_REMINDERS", 1)
    assert api.post(f"/api/invoices/{iid}/remind").status_code == 429


def test_manual_reminder_rules(api, phone, outbox):
    quiet = create(api, store.today(), CUSTOMER)
    assert api.post(f"/api/invoices/{quiet}/remind").status_code == 422
    paid = create(api, store.today())
    send(api, event(qr(api, paid), 150))
    assert api.post(f"/api/invoices/{paid}/remind").status_code == 409
    assert api.post("/api/invoices/missing/remind").status_code == 404
    assert api.post("/api/invoices/missing/reminders", json={"enabled": False}).status_code == 404
