"""Endpoints called by Cloud Scheduler, authenticated with a Google-signed OIDC token."""
import logging
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from . import reminders

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/jobs")


def scheduler(request: Request) -> None:
    """Only the configured service account, with a token minted for this audience, may call a job."""
    audience, account = os.getenv("JOB_AUDIENCE"), os.getenv("JOB_SERVICE_ACCOUNT")
    if not audience or not account:
        log.error("JOB_AUDIENCE or JOB_SERVICE_ACCOUNT is not set")
        raise HTTPException(503, "Jobs not configured")
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(401, "Missing token")
    try:
        claims = id_token.verify_oauth2_token(header[7:], google_requests.Request(), audience=audience)
    except ValueError:
        raise HTTPException(401, "Invalid token")
    if claims.get("email") != account or not claims.get("email_verified"):
        raise HTTPException(403, "Not allowed")


@router.post("/reminders", dependencies=[Depends(scheduler)])
def run_reminders():
    return reminders.run()
