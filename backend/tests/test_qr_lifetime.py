from datetime import timedelta
from uuid import uuid4

import pytest

from app import store
from app.main import app
from test_qr import api, body, event, inv, new, project, pytestmark, qr, send  # noqa: F401


def token(api, iid):
    return inv(api, iid)["payToken"]


def public(api, iid):
    return api.get(f"/api/public/pay/{token(api, iid)}").json()


def renew(api, iid):
    return api.post(f"/api/public/pay/{token(api, iid)}/qr")


@pytest.mark.parametrize("due_in,expected", [
    (timedelta(days=7), 24 * 3600),             # far away: one day
    (timedelta(hours=5), 5 * 3600),             # sooner: until the due date
    (timedelta(minutes=2), store.QR_MIN_SECONDS),  # pey's minimum
    (timedelta(days=-2), 24 * 3600),            # overdue but still payable
])
def test_qr_lifetime(due_in, expected):
    seconds = store.qr_seconds({"dueAt": store.now() + due_in})
    assert abs(seconds - expected) <= 2


def test_qr_without_due_date_lasts_a_day():
    assert store.qr_seconds({}) == 24 * 3600


def test_pey_gets_the_short_lifetime(api):
    iid = new(api)
    qr(api, iid)
    assert api.calls[0]["expiration"] == 24 * 3600
    charge = inv(api, iid)["activeCharge"]
    assert timedelta(hours=23, minutes=59) < charge["expiresAt"] - store.now() <= timedelta(hours=24)


def test_payment_page_renews_an_expired_qr(api):
    iid = new(api)
    qr(api, iid)
    store._invoice(api.bid, iid).update({"activeCharge.expiresAt": store.now()})
    app.dependency_overrides.clear()  # the payment page has no session
    page = public(api, iid)
    assert page["qrString"] is None and page["payable"] is True
    res = renew(api, iid)
    assert res.status_code == 200 and res.json()["qrString"].startswith("qr-") and res.json()["payable"] is False
    assert len(api.calls) == 2


def test_live_qr_is_reused(api):
    iid = new(api)
    qr(api, iid)
    app.dependency_overrides.clear()
    assert renew(api, iid).status_code == 200 and len(api.calls) == 1


def test_payment_page_never_charges_closed_invoices(api):
    paid = new(api)
    send(api, event(qr(api, paid), 150))
    canceled = new(api)
    api.post(f"/api/invoices/{canceled}/cancel", json={"motive": "03"})
    app.dependency_overrides.clear()
    for iid in (paid, canceled):
        assert public(api, iid)["payable"] is False
        assert renew(api, iid).status_code == 409
    assert api.post("/api/public/pay/not-a-token/qr").status_code == 404
    assert len(api.calls) == 1


def test_payment_page_renewals_are_capped(api, monkeypatch):
    monkeypatch.setattr(store, "PUBLIC_DAILY_QRS", 2)
    iid = new(api)
    for _ in range(2):
        assert renew(api, iid).status_code == 200
        store._invoice(api.bid, iid).update({"activeCharge.expiresAt": store.now()})
    res = renew(api, iid)
    assert res.status_code == 429 and len(api.calls) == 2


def test_payment_page_in_a_sandbox_stays_simulated(api):
    api.bid = "sandbox-" + uuid4().hex
    api.as_role("sandbox", api.bid)
    iid = new(api)
    res = renew(api, iid)
    assert res.status_code == 200 and "NO ES UN COBRO" in res.json()["qrString"] and api.calls == []


def test_payment_page_keeps_demo_limits(api):
    api.bid = "demo"
    api.as_role("owner", "demo")
    iid = new(api, 101)  # over the demo cap, only possible here because the role is owner
    assert renew(api, iid).status_code == 429 and api.calls == []
