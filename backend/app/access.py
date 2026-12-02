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
    email: str | None = None  # verified email of the person signed in


def _emails(name: str) -> set[str]:
    return {e.strip().lower() for e in os.getenv(name, "").split(",") if e.strip()}


def resolve(token: dict) -> Access:
    email = (token.get("email") or "").lower()
    # Without verification, anyone could sign up with someone else's email.
    verified = email if email and token.get("email_verified") is True else None
    if verified in _emails("OWNER_EMAILS"):
        return Access(REAL, "owner", verified)
    if verified in _emails("DEMO_EMAIL"):
        return Access(DEMO, "demo", verified)
    return Access(SANDBOX_PREFIX + token["uid"], "sandbox", verified)


def is_sandbox(bid: str) -> bool:
    return bid.startswith(SANDBOX_PREFIX)
