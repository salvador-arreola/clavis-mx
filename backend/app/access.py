"""Who can see what. Signing up does not grant access to the real business."""
import os
from dataclasses import dataclass

REAL = "main"      # real business: charges settle to our own CLABE
DEMO = "demo"      # judges' account
SANDBOX_PREFIX = "sandbox-"  # one isolated business per account, simulated payments only


@dataclass(frozen=True)
class Access:
    bid: str
    role: str


def _emails(name: str) -> set[str]:
    return {e.strip().lower() for e in os.getenv(name, "").split(",") if e.strip()}


def resolve(token: dict) -> Access:
    email = (token.get("email") or "").lower()
    # Without verification, anyone could sign up with someone else's email.
    if email and token.get("email_verified") is True:
        if email in _emails("OWNER_EMAILS"):
            return Access(REAL, "owner")
        if email in _emails("DEMO_EMAIL"):
            return Access(DEMO, "demo")
    return Access(SANDBOX_PREFIX + token["uid"], "sandbox")


def is_sandbox(bid: str) -> bool:
    return bid.startswith(SANDBOX_PREFIX)
