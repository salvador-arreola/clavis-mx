from datetime import timedelta

import pytest

from app import notify, store
from test_email import WITH_EMAIL
from test_qr import api, body, inv, project, pytestmark  # noqa: F401


def create(api, **change):
    res = api.post("/api/invoices", json=body(**change))
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_due_date_defaults_to_a_week(api, fapi):
    iid = create(api)
    due = store.today() + timedelta(days=7)
    invoice = inv(api, iid)
    assert invoice["dueDate"] == due.isoformat()
    assert invoice["dueAt"] == store.due_at(due)
    assert fapi.docs[invoice["cfdi"]["id"]]["conditions"] == f"Fecha límite de pago: {due:%d/%m/%Y}"


def test_due_date_lasts_until_the_end_of_the_day_in_mexico(api):
    day = store.today() + timedelta(days=3)
    iid = create(api, dueDate=day.isoformat())
    due_at = inv(api, iid)["dueAt"].astimezone(store.MEXICO)
    assert (due_at.date(), due_at.hour, due_at.minute) == (day, 23, 59)


def test_a_past_due_date_is_allowed_within_a_month(api):
    iid = create(api, dueDate=(store.today() - timedelta(days=2)).isoformat())
    assert inv(api, iid)["dueAt"] < store.now()


@pytest.mark.parametrize("days", [-31, 366])
def test_due_date_range(api, fapi, days):
    res = api.post("/api/invoices", json=body(dueDate=(store.today() + timedelta(days=days)).isoformat()))
    assert res.status_code == 422 and fapi.calls == []


def test_invalid_due_date(api):
    assert api.post("/api/invoices", json=body(dueDate="2026-13-01")).status_code == 422


def test_email_shows_the_due_date(api, outbox):
    day = store.today() + timedelta(days=10)
    create(api, customer=WITH_EMAIL, dueDate=day.isoformat())
    assert notify._day(day.isoformat()) in outbox.sent[0].html
    assert notify._day("2026-12-24") == "24 de diciembre de 2026"
