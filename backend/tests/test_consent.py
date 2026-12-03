from test_email import WITH_EMAIL
from test_push import PHONE, phone  # noqa: F401
from test_qr import CUSTOMER, api, body, inv, project, pytestmark  # noqa: F401


def test_contacts_need_the_customers_consent(api, outbox):
    for customer in ({**CUSTOMER, "email": "yo@example.com"}, {**CUSTOMER, "phone": PHONE}):
        res = api.post("/api/invoices", json=body(customer=customer, contactConsent=False))
        assert res.status_code == 422 and "aceptó" in res.json()["detail"]
    assert outbox.sent == []


def test_no_contacts_no_consent_needed(api):
    assert api.post("/api/invoices", json=body(contactConsent=False)).status_code == 201


def test_consent_is_recorded_with_who_and_when(api, outbox):
    api.as_role("sandbox", api.bid, email="yo@example.com")
    iid = api.post("/api/invoices", json=body(customer={**CUSTOMER, "email": "yo@example.com", "phone": PHONE})).json()["id"]
    [record] = inv(api, iid)["contactConsents"]
    assert record["email"] == "yo@example.com" and record["phone"] == PHONE
    assert record["by"] == "yo@example.com" and record["role"] == "sandbox" and record["at"]


def test_a_new_phone_needs_consent(phone):
    iid = phone.post("/api/invoices", json=body()).json()["id"]
    res = phone.post(f"/api/invoices/{iid}/push", json={"phone": PHONE})
    assert res.status_code == 422 and phone.pushes == []
    assert phone.post(f"/api/invoices/{iid}/push", json={"phone": PHONE, "consent": True}).status_code == 200
    assert inv(phone, iid)["contactConsents"][-1]["phone"] == PHONE


def test_the_phone_on_file_needs_no_new_consent(phone):
    iid = phone.post("/api/invoices", json=body(customer={**CUSTOMER, "phone": PHONE})).json()["id"]
    assert phone.post(f"/api/invoices/{iid}/push", json={}).status_code == 200
    assert phone.post(f"/api/invoices/{iid}/push", json={"phone": PHONE}).status_code in (200, 409)  # same number
    assert len(inv(phone, iid)["contactConsents"]) == 1


def test_a_new_email_needs_consent(api, outbox):
    iid = api.post("/api/invoices", json=body(customer=WITH_EMAIL)).json()["id"]
    res = api.post(f"/api/invoices/{iid}/email", json={"email": "nuevo@example.com"})
    assert res.status_code == 422 and len(outbox.sent) == 1  # only the invoice email
    assert api.post(f"/api/invoices/{iid}/email", json={"email": "nuevo@example.com", "consent": True}).status_code == 200
    assert inv(api, iid)["contactConsents"][-1]["email"] == "nuevo@example.com"
