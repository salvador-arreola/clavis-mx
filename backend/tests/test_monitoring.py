import json

import httpx
import pytest
import sentry_sdk
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sentry_sdk.transport import Transport

from app import monitoring

# Defined up here so they never show up in the source lines Sentry attaches around a failing frame.
PRIVATE = {"rfc": "XAXX010101000", "email": "cliente@example.com"}
TOKEN = "secret-token"


class Capture(Transport):
    def __init__(self, options=None):
        super().__init__(options)
        self.sent = []

    def capture_envelope(self, envelope):
        self.sent += [item.payload.json for item in envelope.items if item.payload.json]


@pytest.fixture
def sentry(monkeypatch):
    monkeypatch.setenv("SENTRY_DSN", "https://key@o0.ingest.sentry.io/0")
    monkeypatch.setenv("K_REVISION", "clavis-api-00099-abc")
    transport = Capture()
    real_init = sentry_sdk.init
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: real_init(transport=transport, **kw))
    monitoring.setup()
    yield transport
    monkeypatch.delenv("SENTRY_DSN")  # the SDK reads it on its own
    real_init()  # back to a client that sends nothing


def test_off_without_a_dsn(monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monitoring.setup()
    assert not sentry_sdk.get_client().is_active()


def test_errors_reach_sentry_without_customer_data(sentry):
    app = FastAPI()

    @app.post("/boom")
    async def boom(body: dict):
        email = body["email"]  # noqa: F841 - a local variable that must not be reported
        provider = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json=PRIVATE)))
        provider.post("https://api.facturapi.io/v2/invoices", json=body)  # an outgoing call carrying the same data
        raise RuntimeError("Facturapi exploded")

    client = TestClient(app, raise_server_exceptions=False)
    res = client.post("/boom", json=PRIVATE, headers={"Authorization": f"Bearer {TOKEN}"})
    assert res.status_code == 500
    sentry_sdk.flush()
    errors = [e for e in sentry.sent if e.get("exception")]
    assert len(errors) == 1 and errors[0]["release"] == "clavis-api-00099-abc"
    assert "Facturapi exploded" in json.dumps(errors[0])
    sent = json.dumps(sentry.sent)
    for private in (*PRIVATE.values(), TOKEN):
        assert private not in sent


def test_health_checks_are_not_traced():
    assert monitoring._sample({"asgi_scope": {"path": "/api/health"}}) == 0
    assert monitoring._sample({"asgi_scope": {"path": "/api/invoices"}}) == 0.1
