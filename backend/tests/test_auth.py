import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from firebase_admin import auth as fb

from app import auth as app_auth
from app.main import app


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("OWNER_EMAILS", "Owner@example.com")
    monkeypatch.setenv("DEMO_EMAIL", "jurado@example.com")
    monkeypatch.setattr(app_auth, "ensure_firebase", lambda: None)


@pytest.fixture
def login(monkeypatch):
    claims = []
    monkeypatch.setattr(fb, "set_custom_user_claims", lambda uid, c: claims.append((uid, c)))

    def _login(**token):
        monkeypatch.setattr(fb, "verify_id_token", lambda t, check_revoked: {"uid": "u1", **token})
        return claims

    return _login


H = {"Authorization": "Bearer x"}
client = TestClient(app)


def post():
    return client.post("/api/session", headers=H)


def test_requires_token():
    assert client.post("/api/session").status_code == 401


@pytest.mark.parametrize("error", [
    fb.InvalidIdTokenError("x"), fb.ExpiredIdTokenError("x", None),
    fb.RevokedIdTokenError("x"), fb.UserDisabledError("x"), ValueError("x"),
])
def test_bad_tokens_are_401(monkeypatch, error):
    def fail(*a, **k):
        raise error
    monkeypatch.setattr(fb, "verify_id_token", fail)
    assert post().status_code == 401


@pytest.mark.parametrize("email,verified,bid,role", [
    ("owner@example.com", True, "main", "owner"),
    ("OWNER@example.com", True, "main", "owner"),
    ("owner@example.com", False, "sandbox-u1", "sandbox"),
    ("jurado@example.com", True, "demo", "demo"),
    ("jurado@example.com", False, "sandbox-u1", "sandbox"),
    ("otro@example.com", True, "sandbox-u1", "sandbox"),
    (None, False, "sandbox-u1", "sandbox"),
])
def test_access(login, email, verified, bid, role):
    claims = login(email=email, email_verified=verified)
    assert post().json() == {"bid": bid, "role": role, "changed": True}
    assert claims == [("u1", {"bid": bid, "role": role})]


def test_claims_not_rewritten(login):
    claims = login(email="owner@example.com", email_verified=True, bid="main", role="owner")
    assert post().json()["changed"] is False
    assert claims == []


def test_stale_owner_claim_is_downgraded(login):
    login(email="ex@example.com", email_verified=True, bid="main", role="owner")
    assert post().json() == {"bid": "sandbox-u1", "role": "sandbox", "changed": True}


def test_require_role_ignores_claims(login):
    guarded = FastAPI()

    @guarded.get("/", dependencies=[Depends(app_auth.require_role("owner"))])
    def ok():
        return {}

    c = TestClient(guarded)
    login(email="ex@example.com", email_verified=True, bid="main", role="owner")
    assert c.get("/", headers=H).status_code == 403
    login(email="owner@example.com", email_verified=True)
    assert c.get("/", headers=H).status_code == 200
