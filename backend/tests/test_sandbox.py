from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from app import pey, store
from test_qr import api, event, inv, new, project, pytestmark, send  # noqa: F401


@pytest.fixture
def box(api, monkeypatch):  # noqa: F811
    def forbidden(*a, **k):
        raise AssertionError("pey must not be called from a sandbox")

    monkeypatch.setattr(pey, "_request", forbidden)
    monkeypatch.setattr(pey, "create_qr", forbidden)
    api.bid = "sandbox-" + uuid4().hex
    api.as_role("sandbox", api.bid)
    return api


def make_qr(c, iid):
    return c.post(f"/api/invoices/{iid}/qr")


def pay(c, iid, kind="full"):
    return c.post(f"/api/invoices/{iid}/simulate-payment", json={"kind": kind})


def test_full_flow_without_pey(box):
    iid = new(box)
    assert "NO ES UN COBRO" in make_qr(box, iid).json()["qrString"]
    assert pay(box, iid).json() == {"result": "recorded"}
    assert inv(box, iid)["status"] == "paid"


def test_partial_then_rest(box):
    iid = new(box, 10001)
    make_qr(box, iid)
    pay(box, iid, "partial")
    assert inv(box, iid)["status"] == "partial" and inv(box, iid)["paidCents"] == 5000
    assert pay(box, iid).status_code == 409
    make_qr(box, iid)
    pay(box, iid)
    assert inv(box, iid)["paidCents"] == 10001


def test_pay_again_only_once(box):
    iid = new(box)
    make_qr(box, iid)
    assert pay(box, iid, "again").status_code == 409
    pay(box, iid)
    assert pay(box, iid, "again").status_code == 200
    assert inv(box, iid)["status"] == "overpaid" and inv(box, iid)["paidCents"] == 30000
    assert pay(box, iid, "again").status_code == 409


def test_concurrent_simulations_count_once(box):
    iid = new(box)
    make_qr(box, iid)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda kind: pay(box, iid, kind), ["full", "full", "partial", "partial"]))
    assert inv(box, iid)["paidCents"] in (15000, 7500)
    payments = store.db().collection("businesses").document(box.bid).collection("payments").get()
    assert len(payments) == 1 and payments[0].to_dict()["source"] == "simulated"


def test_needs_a_qr(box):
    assert pay(box, new(box)).status_code == 409


@pytest.mark.parametrize("body", [{"kind": "free"}, {"kind": 1}])
def test_bad_kind(box, body):
    assert box.post(f"/api/invoices/{new(box)}/simulate-payment", json=body).status_code == 422


def test_one_cent_has_no_partial(box):
    iid = new(box, 1)
    make_qr(box, iid)
    assert pay(box, iid, "partial").status_code == 409


@pytest.mark.parametrize("role", ["owner", "demo"])
def test_real_roles_cannot_simulate(box, role):
    iid = new(box)
    make_qr(box, iid)
    box.as_role(role, box.bid)
    assert pay(box, iid).status_code == 403
    assert inv(box, iid)["paidCents"] == 0


def test_sandbox_cannot_query_pey(box):
    assert box.post(f"/api/invoices/{new(box)}/sync").status_code == 403


def test_sandboxes_are_isolated(box):
    iid = new(box)
    make_qr(box, iid)
    box.as_role("sandbox", "sandbox-" + uuid4().hex)
    assert make_qr(box, iid).status_code == 404
    assert pay(box, iid).status_code == 404


def test_sandbox_cannot_reach_a_real_invoice(box):
    box.as_role("owner", "b" + uuid4().hex)
    iid = new(box)
    box.as_role("sandbox", box.bid)
    assert pay(box, iid).status_code == 404


def test_store_refuses_to_simulate_in_a_real_business(box):
    with pytest.raises(RuntimeError):
        store.simulate_payment("main", "x", "full")


def test_signed_webhook_cannot_pay_a_sandbox(box):
    iid = new(box)
    qr = make_qr(box, iid).json()["qrString"].split()[-1]
    assert send(box, event(qr, 150)).status_code == 500
    assert inv(box, iid)["paidCents"] == 0


def test_pey_client_refuses_sandboxes():
    with pytest.raises(RuntimeError):
        pey.create_qr(amount_cents=1, concept="x", expiration=360, num_ref="1", metadata={"bid": "sandbox-x"})


def test_invoice_limit(box, monkeypatch):
    monkeypatch.setattr(store, "SANDBOX_MAX_INVOICES", 1)
    new(box)
    body = {"customerName": "A", "concept": "B", "totalCents": 100}
    assert box.post("/api/invoices", json=body).status_code == 429


def test_public_page_says_it_is_simulated(box):
    iid = new(box)
    make_qr(box, iid)
    assert box.get(f"/api/public/pay/{inv(box, iid)['payToken']}").json()["simulated"] is True
