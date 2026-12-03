from fastapi import Depends, FastAPI
from firebase_admin import auth

from . import invoices, jobs, monitoring, webhooks
from .access import resolve
from .auth import current_token

monitoring.setup()  # before the app exists, so the FastAPI integration hooks in

app = FastAPI(title="Clavis API", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(invoices.router)
app.include_router(webhooks.router)
app.include_router(jobs.router)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/session")
def session(token: dict = Depends(current_token)):
    """Set the claims used by the Firestore rules. The client refreshes its token if they change."""
    access = resolve(token)
    changed = token.get("bid") != access.bid or token.get("role") != access.role
    if changed:
        auth.set_custom_user_claims(token["uid"], {"bid": access.bid, "role": access.role})
    return {"bid": access.bid, "role": access.role, "changed": changed}
