from uuid import uuid4

import pytest

from app import store
from test_cfdi import payments
from test_qr import api, event, inv, new, project, pytestmark, qr, send  # noqa: F401


def pid(api, iid, index=0):
    query = store._business(api.bid).collection("payments").where(
        filter=store.firestore.FieldFilter("invoiceId", "==", iid))
    docs = sorted(query.get(), key=lambda d: (d.to_dict()["paidAt"], d.to_dict()["recordedAt"]))
    return docs[index].id


def refund(api, payment_id, key="BNET01002512020012345678"):
    return api.post(f"/api/payments/{payment_id}/refund", json={"trackingKey": key})


def late_payment(api):
    iid = new(api)
    q = qr(api, iid)
    api.post(f"/api/invoices/{iid}/cancel", json={"motive": "03"})
    send(api, event(q, 150))
    return iid


def test_refund_of_a_late_payment(api):
    iid = late_payment(api)
    res = refund(api, pid(api, iid), "bnet01002512020012345678")
    assert res.status_code == 200
    done = payments(api, iid)[0]["refund"]
    assert done["status"] == "sent" and done["trackingKey"] == "BNET01002512020012345678" and done["amountCents"] == 15000
    invoice = inv(api, iid)
    assert invoice["refundDueCents"] == 0 and invoice["refundedCents"] == 15000
    assert invoice["paidCents"] == 0 and invoice["status"] == "canceled"


def test_overpayment_excess_is_due_and_refunding_it_settles_the_invoice(api):
    iid = new(api, 10000)
    q = qr(api, iid)
    send(api, event(q, 100))
    send(api, event(q, 100))  # the same QR paid twice
    first, second = payments(api, iid)
    assert "refund" not in first and second["refund"] == {"status": "due", "amountCents": 10000, "reason": "overpaid"}
    assert inv(api, iid)["refundDueCents"] == 10000 and inv(api, iid)["status"] == "overpaid"
    refund(api, pid(api, iid, 1))
    invoice = inv(api, iid)
    assert invoice["status"] == "paid" and invoice["paidCents"] == 10000
    assert invoice["refundDueCents"] == 0 and invoice["refundedCents"] == 10000


def test_partial_excess_only_returns_the_excess(api):
    iid = new(api, 10000)
    send(api, event(qr(api, iid), 60))
    send(api, event(qr(api, iid), 60))  # 20 over the balance
    assert payments(api, iid)[1]["refund"]["amountCents"] == 2000
    refund(api, pid(api, iid, 1))
    assert inv(api, iid)["paidCents"] == 10000 and inv(api, iid)["status"] == "paid"


def test_refund_is_registered_once(api):
    iid = late_payment(api)
    payment_id = pid(api, iid)
    assert refund(api, payment_id).status_code == 200
    assert refund(api, payment_id, "OTRA").status_code == 409
    assert payments(api, iid)[0]["refund"]["trackingKey"] == "BNET01002512020012345678"
    assert inv(api, iid)["refundedCents"] == 15000


def test_only_payments_with_a_pending_refund(api):
    iid = new(api)
    send(api, event(qr(api, iid), 150))
    res = refund(api, pid(api, iid))
    assert res.status_code == 409 and "devolución pendiente" in res.json()["detail"]
    assert refund(api, "missing").status_code == 404


@pytest.mark.parametrize("key", ["", "con espacio", "x" * 31, "guión-medio"])
def test_tracking_key_format(api, key):
    iid = late_payment(api)
    assert refund(api, pid(api, iid), key).status_code == 422


def test_other_business_cannot_register(api):
    iid = late_payment(api)
    payment_id = pid(api, iid)
    api.as_role("owner", "b" + uuid4().hex)
    assert refund(api, payment_id).status_code == 404
