from uuid import uuid4

import pytest

from app import facturapi, store
from app.facturapi import FacturapiError
from test_qr import api, body, event, inv, new, project, pytestmark, qr, send  # noqa: F401


def payments(api, iid):
    query = store._business(api.bid).collection("payments").where(filter=store.firestore.FieldFilter("invoiceId", "==", iid))
    return sorted((d.to_dict() for d in query.stream()), key=lambda p: (p["paidAt"], p["recordedAt"]))


def invoice_count(api):
    return len(list(store._business(api.bid).collection("invoices").stream()))


def test_invoice_is_stamped_before_it_is_saved(api, fapi):
    iid = new(api)
    cfdi = inv(api, iid)["cfdi"]
    doc = fapi.docs[cfdi["id"]]
    assert cfdi["status"] == "valid" and cfdi["uuid"] == doc["uuid"] and cfdi["series"] == "F"
    assert doc["total"] == 15000 and doc["use"] == "G03"
    assert doc["customer"] == {"legal_name": "ESCUELA KEMPER URGATE", "tax_id": "EKU9003173C9",
                               "tax_system": "601", "address": {"zip": "42501"}}
    assert fapi.keys[f"{api.bid}:{iid}:I"] == cfdi["id"]
    assert inv(api, iid)["customer"]["taxId"] == "EKU9003173C9"


def test_rejected_invoice_is_not_saved(api, fapi):
    fapi.fail = ("create_invoice", FacturapiError(400, "invalid_request", "El RFC no está registrado"))
    res = api.post("/api/invoices", json=body())
    assert res.status_code == 422 and "El RFC no está registrado" in res.json()["detail"]
    assert invoice_count(api) == 0


def test_pac_outage_is_not_blamed_on_the_data(api, fapi):
    fapi.fail = ("create_invoice", FacturapiError(None))
    assert api.post("/api/invoices", json=body()).status_code == 503
    assert invoice_count(api) == 0


def test_refused_pac_key_says_it_is_configuration(api, fapi):
    fapi.fail = ("create_invoice", FacturapiError(401, "unauthorized", "Llave inválida"))
    res = api.post("/api/invoices", json=body())
    assert res.status_code == 503 and "no está configurada" in res.json()["detail"]


@pytest.mark.parametrize("value", ["", "sk_live_x"])
def test_missing_or_live_pac_key_is_configuration(monkeypatch, value):
    monkeypatch.setenv("FACTURAPI_KEY", value)
    with pytest.raises(FacturapiError) as e:
        facturapi._key()
    assert e.value.status == 401


def test_lost_response_is_found_by_its_key(api, fapi, monkeypatch):
    real = facturapi.create_invoice

    def stamped_then_lost(**kw):
        real(**kw)
        raise FacturapiError(409, "idempotency_key_in_use")

    monkeypatch.setattr(facturapi, "create_invoice", stamped_then_lost)
    iid = new(api)
    assert inv(api, iid)["cfdi"]["status"] == "valid"
    assert len(fapi.docs) == 1


def test_pending_stamp_blocks_charges_until_refreshed(api, fapi):
    fapi.stamp_status = "pending"
    iid = new(api)
    res = api.post(f"/api/invoices/{iid}/qr")
    assert res.status_code == 409 and "timbrando" in res.json()["detail"]
    fapi.docs[inv(api, iid)["cfdi"]["id"]]["status"] = "valid"
    assert api.post(f"/api/invoices/{iid}/cfdi/refresh").status_code == 200
    assert inv(api, iid)["cfdi"]["status"] == "valid"
    qr(api, iid)


def test_each_payment_gets_its_complement_in_order(api, fapi):
    iid = new(api, 11600)
    send(api, event(qr(api, iid), 50))
    send(api, event(qr(api, iid), 66))
    first, second = payments(api, iid)
    reps = [fapi.docs[p["rep"]["id"]] for p in (first, second)]
    assert [(r["installment"], r["last_balance"], r["amount"]) for r in reps] == [(1, 11600, 5000), (2, 6600, 6600)]
    assert first["rep"]["status"] == second["rep"]["status"] == "valid"
    assert reps[0]["paid_at"].utcoffset().total_seconds() == -6 * 3600
    assert fapi.docs[inv(api, iid)["cfdi"]["id"]]["due"] == 0


def test_overpayment_only_reports_what_settled_the_balance(api, fapi):
    iid = new(api, 10000)
    q = qr(api, iid)
    send(api, event(q, 150))
    send(api, event(q, 100))  # the same QR paid twice
    first, second = payments(api, iid)
    assert first["appliedCents"] == 10000 and fapi.docs[first["rep"]["id"]]["amount"] == 10000
    assert second["appliedCents"] == 0 and second["rep"] is None
    assert inv(api, iid)["status"] == "overpaid"


def test_failed_complement_keeps_the_payment_and_can_be_retried(api, fapi):
    iid = new(api)
    fapi.fail = ("create_payment_complement", FacturapiError(None))
    assert send(api, event(qr(api, iid), 150)).json() == {"result": "recorded"}
    [payment] = payments(api, iid)
    assert inv(api, iid)["status"] == "paid" and payment["rep"]["status"] == "failed"
    assert api.post(f"/api/invoices/{iid}/cfdi/refresh").status_code == 200
    assert payments(api, iid)[0]["rep"]["status"] == "valid"


def test_a_failed_installment_holds_back_the_next(api, fapi):
    iid = new(api, 10000)
    fapi.fail = ("create_payment_complement", FacturapiError(None))
    send(api, event(qr(api, iid), 40))
    send(api, event(qr(api, iid), 60))
    assert [p["rep"]["status"] for p in payments(api, iid)] == ["valid", "valid"]
    reps = [fapi.docs[p["rep"]["id"]]["installment"] for p in payments(api, iid)]
    assert reps == [1, 2]


def test_busy_lease_defers_to_the_holder(api, fapi):
    iid = new(api)
    store._invoice(api.bid, iid).update({"repLease": store.now()})
    send(api, event(qr(api, iid), 150))
    assert payments(api, iid)[0]["rep"] == {"status": "queued"}
    store.release_rep_lease(api.bid, iid)
    api.post(f"/api/invoices/{iid}/cfdi/refresh")
    assert payments(api, iid)[0]["rep"]["status"] == "valid"


def test_payer_account_is_kept_for_refunds(api):
    iid = new(api)
    e = event(qr(api, iid), 150)
    e["metadata"] |= {"clabe": "012180001234567891", "bankCode": 40012, "accountType": 40, "other": "x"}
    send(api, e)
    assert payments(api, iid)[0]["payer"] == {"clabe": "012180001234567891", "bankCode": 40012, "accountType": 40}


def test_cancel_unpaid_invoice(api, fapi):
    iid = new(api)
    qr(api, iid)
    res = api.post(f"/api/invoices/{iid}/cancel", json={"motive": "03"})
    assert res.status_code == 200 and res.json()["cancel"]["status"] == "accepted"
    invoice = inv(api, iid)
    assert invoice["status"] == "canceled" and invoice["activeCharge"] is None
    assert fapi.docs[invoice["cfdi"]["id"]]["status"] == "canceled"
    assert api.post(f"/api/invoices/{iid}/qr").status_code == 409
    assert api.post(f"/api/invoices/{iid}/cancel", json={"motive": "03"}).status_code == 409


def test_late_payment_on_a_canceled_invoice_is_set_aside_for_refund(api, fapi):
    iid = new(api)
    q = qr(api, iid)
    api.post(f"/api/invoices/{iid}/cancel", json={"motive": "02"})
    assert send(api, event(q, 150)).json() == {"result": "recorded"}
    [payment] = payments(api, iid)
    assert payment["refund"] == {"status": "due", "amountCents": 15000, "reason": "canceled"} and payment["rep"] is None
    invoice = inv(api, iid)
    assert invoice["paidCents"] == 0 and invoice["refundDueCents"] == 15000 and invoice["status"] == "canceled"
    assert "create_payment_complement" not in fapi.calls


def test_paid_invoices_cannot_be_canceled(api, fapi):
    iid = new(api)
    send(api, event(qr(api, iid), 50))
    res = api.post(f"/api/invoices/{iid}/cancel", json={"motive": "02"})
    assert res.status_code == 409 and "pagos" in res.json()["detail"]
    assert "cancel_invoice" not in fapi.calls


def test_cancellation_waiting_for_the_customer(api, fapi):
    fapi.cancel_mode = "pending"
    iid = new(api)
    assert api.post(f"/api/invoices/{iid}/cancel", json={"motive": "02"}).json()["cancel"]["status"] == "pending"
    assert inv(api, iid)["status"] == "pending" and api.post(f"/api/invoices/{iid}/qr").status_code == 409
    fapi.docs[inv(api, iid)["cfdi"]["id"]].update(status="canceled", cancellationStatus="accepted")
    api.post(f"/api/invoices/{iid}/cfdi/refresh")
    assert inv(api, iid)["status"] == "canceled" and inv(api, iid)["cancel"]["status"] == "accepted"


def test_rejected_cancellation_reopens_the_invoice(api, fapi):
    fapi.cancel_mode = "pending"
    iid = new(api)
    api.post(f"/api/invoices/{iid}/cancel", json={"motive": "02"})
    fapi.docs[inv(api, iid)["cfdi"]["id"]]["cancellationStatus"] = "rejected"
    api.post(f"/api/invoices/{iid}/cfdi/refresh")
    assert inv(api, iid)["cancel"] is None
    qr(api, iid)


def test_failed_cancellation_is_undone(api, fapi):
    iid = new(api)
    fapi.fail = ("cancel_invoice", FacturapiError(None))
    assert api.post(f"/api/invoices/{iid}/cancel", json={"motive": "02"}).status_code == 503
    assert inv(api, iid)["cancel"] is None
    qr(api, iid)


def test_cancel_motive_is_limited(api):
    iid = new(api)
    assert api.post(f"/api/invoices/{iid}/cancel", json={"motive": "01"}).status_code == 422


def test_downloads(api, fapi):
    iid = new(api)
    send(api, event(qr(api, iid), 150))
    res = api.get(f"/api/invoices/{iid}/cfdi.pdf")
    assert res.status_code == 200 and res.content.startswith(b"%PDF")
    assert res.headers["content-disposition"] == 'attachment; filename="F-1.pdf"'
    assert res.headers["cache-control"] == "private, no-store"
    pid = store._business(api.bid).collection("payments").where(filter=store.firestore.FieldFilter("invoiceId", "==", iid)).get()[0].id
    res = api.get(f"/api/payments/{pid}/rep.xml")
    assert res.status_code == 200 and res.headers["content-type"] == "application/xml"
    assert 'filename="P-1.xml"' in res.headers["content-disposition"]
    assert api.get(f"/api/invoices/{iid}/cfdi.zip").status_code == 422
    api.as_role("owner", "b" + uuid4().hex)
    assert api.get(f"/api/invoices/{iid}/cfdi.pdf").status_code == 404
    assert api.get(f"/api/payments/{pid}/rep.pdf").status_code == 404


def test_unstamped_document_cannot_be_downloaded(api, fapi):
    fapi.stamp_status = "pending"
    iid = new(api)
    assert api.get(f"/api/invoices/{iid}/cfdi.pdf").status_code == 404
    assert "download" not in fapi.calls


def test_sandbox_gets_complements_and_late_payments(api, fapi):
    api.bid = "sandbox-" + uuid4().hex
    api.as_role("sandbox", api.bid)
    iid = new(api)
    api.post(f"/api/invoices/{iid}/qr")
    api.post(f"/api/invoices/{iid}/simulate-payment", json={"kind": "partial"})
    assert payments(api, iid)[0]["rep"]["status"] == "valid"

    other = new(api)
    api.post(f"/api/invoices/{other}/qr")
    assert api.post(f"/api/invoices/{other}/simulate-payment", json={"kind": "late"}).status_code == 409
    api.post(f"/api/invoices/{other}/cancel", json={"motive": "03"})
    assert api.post(f"/api/invoices/{other}/simulate-payment", json={"kind": "late"}).json() == {"result": "recorded"}
    assert inv(api, other)["refundDueCents"] == 15000
