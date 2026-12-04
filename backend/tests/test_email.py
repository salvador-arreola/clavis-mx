from uuid import uuid4

from app import store
from app.mailer import MailError
from test_cfdi import payments
from test_qr import CUSTOMER, api, body, event, inv, project, pytestmark, qr, send  # noqa: F401

WITH_EMAIL = {**CUSTOMER, "email": "cliente@example.com"}


def create(api, cents=11600, customer=WITH_EMAIL):
    res = api.post("/api/invoices", json=body(totalCents=cents, customer=customer))
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_invoice_email_carries_the_payment_link_and_files(api, outbox):
    iid = create(api)
    [mail] = outbox.sent
    invoice = inv(api, iid)
    assert mail.to == "cliente@example.com" and mail.subject == "Factura F-1 por $116.00"
    assert f"/pagar/{invoice['payToken']}" in mail.html and f"/pagar/{invoice['payToken']}" in mail.text
    assert "Pagar $116.00 con CoDi" in mail.html and invoice["cfdi"]["uuid"] in mail.html
    assert mail.files == ["F-1.pdf", "F-1.xml"] and mail.key == f"invoice/{api.bid}/{iid}/1"
    assert "modo de pruebas" in mail.text
    assert invoice["mail"]["status"] == "sent" and invoice["mail"]["to"] == "cliente@example.com"


def test_no_email_no_message(api, outbox):
    iid = create(api, customer=CUSTOMER)
    assert outbox.sent == [] and "mail" not in inv(api, iid)


def test_customer_text_is_escaped(api, outbox):
    create(api, customer={**WITH_EMAIL, "legalName": "<script>x</script> & CIA"})
    assert "<script>" not in outbox.sent[0].html and "&lt;script&gt;" in outbox.sent[0].html


def test_sandboxes_only_email_themselves(api, outbox):
    api.bid = "sandbox-" + uuid4().hex
    api.as_role("sandbox", api.bid, "yo@example.com")
    res = api.post("/api/invoices", json=body(totalCents=100, customer=WITH_EMAIL))
    assert res.status_code == 422 and "tu propio correo" in res.json()["detail"]
    create(api, 100, {**CUSTOMER, "email": "YO@example.com"})
    assert [m.to for m in outbox.sent] == ["YO@example.com"]
    api.as_role("sandbox", api.bid, None)  # unverified: nobody to write to
    assert api.post("/api/invoices", json=body(totalCents=100, customer=WITH_EMAIL)).status_code == 422


def test_the_demo_emails_anyone_a_few_times_a_day(api, outbox, monkeypatch):
    monkeypatch.setattr(store, "DEMO_DAILY_MAILS", 2)
    api.bid = "b" + uuid4().hex
    api.as_role("demo", api.bid, "jurado@example.com")
    iid = create(api, 100)
    create(api, 100, {**CUSTOMER, "email": "JURADO@example.com"})  # its own address does not count
    assert api.post(f"/api/invoices/{iid}/email", json={}).status_code == 200
    res = api.post("/api/invoices", json=body(totalCents=100, customer=WITH_EMAIL))
    assert res.status_code == 429 and "correos hoy" in res.json()["detail"]
    assert api.post(f"/api/invoices/{iid}/email", json={}).status_code == 429
    assert [m.to for m in outbox.sent] == ["cliente@example.com", "JURADO@example.com", "cliente@example.com"]


def test_sandbox_email_says_it_is_simulated(api, outbox):
    api.bid = "sandbox-" + uuid4().hex
    api.as_role("sandbox", api.bid, "yo@example.com")
    create(api, customer={**CUSTOMER, "email": "yo@example.com"})
    assert "cobro es simulado" in outbox.sent[0].html


def test_receipt_per_payment_with_balance(api, outbox):
    iid = create(api)
    send(api, event(qr(api, iid), 50))
    receipt = outbox.sent[1]
    assert receipt.subject == "Recibimos tu pago de $50.00" and receipt.files == ["P-1.pdf", "P-1.xml"]
    assert "Pagar el saldo de $66.00" in receipt.html and receipt.key.startswith("receipt/")
    e = event(qr(api, iid), 66)
    send(api, e)
    send(api, e)  # pey delivers the event again
    assert len(outbox.sent) == 3
    assert "pagada por completo" in outbox.sent[2].html and "Pagar el saldo" not in outbox.sent[2].html
    assert all(p["mail"]["status"] == "sent" for p in payments(api, iid))


def test_failed_email_does_not_block_the_invoice_and_can_be_resent(api, outbox):
    outbox.fail = MailError(503)
    res = api.post("/api/invoices", json=body(customer=WITH_EMAIL))
    assert res.status_code == 201 and res.json()["mail"] == "failed"
    iid = res.json()["id"]
    assert inv(api, iid)["mail"]["status"] == "failed" and outbox.sent == []
    res = api.post(f"/api/invoices/{iid}/email", json={})
    assert res.status_code == 200 and outbox.sent[0].key == f"invoice/{api.bid}/{iid}/2"
    assert inv(api, iid)["mail"]["status"] == "sent"


def test_unconfigured_mail_is_reported(api, outbox):
    iid = create(api, customer=CUSTOMER)
    outbox.fail = MailError(401, "not_configured")
    res = api.post(f"/api/invoices/{iid}/email", json={"email": "nuevo@example.com", "consent": True})
    assert res.status_code == 503 and "no está configurado" in res.json()["detail"]


def test_resend_to_a_new_address(api, outbox):
    iid = create(api, customer=CUSTOMER)
    assert api.post(f"/api/invoices/{iid}/email", json={}).status_code == 422
    assert api.post(f"/api/invoices/{iid}/email", json={"email": "no-at"}).status_code == 422
    assert api.post(f"/api/invoices/{iid}/email", json={"email": "nuevo@example.com", "consent": True}).status_code == 200
    assert outbox.sent[0].to == "nuevo@example.com" and inv(api, iid)["customer"]["email"] == "nuevo@example.com"


def test_resend_limit(api, outbox, monkeypatch):
    iid = create(api)
    for _ in range(4):
        assert api.post(f"/api/invoices/{iid}/email", json={}).status_code == 200
    res = api.post(f"/api/invoices/{iid}/email", json={})
    assert res.status_code == 429 and len(outbox.sent) == 5


def test_resend_rules(api, outbox):
    iid = create(api)
    api.post(f"/api/invoices/{iid}/cancel", json={"motive": "03"})
    assert api.post(f"/api/invoices/{iid}/email", json={}).status_code == 409
    assert api.post("/api/invoices/missing/email", json={}).status_code == 404
    other = create(api)
    api.as_role("sandbox", "sandbox-" + uuid4().hex, "yo@example.com")
    assert api.post(f"/api/invoices/{other}/email", json={"email": "yo@example.com"}).status_code == 404


def test_paid_invoice_email_has_no_pay_button(api, outbox):
    iid = create(api, customer=CUSTOMER)
    send(api, event(qr(api, iid), 116))
    api.post(f"/api/invoices/{iid}/email", json={"email": "cliente@example.com", "consent": True})
    assert "Pagar" not in outbox.sent[0].html and "Saldo pendiente" in outbox.sent[0].html
    assert store.get_invoice(api.bid, iid)["mailCount"] == 1


def test_cancellation_email_with_the_sat_acknowledgment(api, outbox):
    iid = create(api)
    api.post(f"/api/invoices/{iid}/cancel", json={"motive": "03"})
    mail = outbox.sent[1]
    assert mail.subject == "Factura F-1 cancelada" and mail.to == "cliente@example.com"
    assert mail.files == ["acuse-cancelacion-F-1.pdf", "acuse-cancelacion-F-1.xml"]
    assert "la venta no se realizó" in mail.html and "no pagues" in mail.html and "Pagar" not in mail.html
    assert mail.key == f"cancel/{api.bid}/{iid}" and inv(api, iid)["cancelMail"]["status"] == "sent"


def test_cancellation_email_waits_for_the_customer_to_accept(api, outbox, fapi):
    fapi.cancel_mode = "pending"
    iid = create(api)
    api.post(f"/api/invoices/{iid}/cancel", json={"motive": "02"})
    assert len(outbox.sent) == 1 and "cancelMail" not in inv(api, iid)
    fapi.docs[inv(api, iid)["cfdi"]["id"]].update(status="canceled", cancellationStatus="accepted")
    api.post(f"/api/invoices/{iid}/cfdi/refresh")
    assert outbox.sent[1].subject == "Factura F-1 cancelada" and "se emitió con errores" in outbox.sent[1].html
    api.post(f"/api/invoices/{iid}/cfdi/refresh")
    assert len(outbox.sent) == 2


def test_cancellation_without_email_or_with_a_failure(api, outbox):
    quiet = create(api, customer=CUSTOMER)
    api.post(f"/api/invoices/{quiet}/cancel", json={"motive": "03"})
    assert outbox.sent == []
    iid = create(api)
    outbox.fail = MailError(503)
    assert api.post(f"/api/invoices/{iid}/cancel", json={"motive": "03"}).status_code == 200
    assert inv(api, iid)["status"] == "canceled" and inv(api, iid)["cancelMail"]["status"] == "failed"
    api.post(f"/api/invoices/{iid}/cfdi/refresh")
    assert inv(api, iid)["cancelMail"]["status"] == "sent" and outbox.sent[-1].subject.endswith("cancelada")


def test_emails_link_the_privacy_notice(api, outbox):
    create(api)
    assert "/privacidad" in outbox.sent[0].html and "Aviso de privacidad:" in outbox.sent[0].text
