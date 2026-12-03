"""Error reporting with Sentry. Off unless SENTRY_DSN is set, so local runs and tests send nothing."""
import os

import sentry_sdk

# Health checks would drown out the real traffic in the performance view.
QUIET_PATHS = {"/api/health"}


def _sample(context: dict) -> float:
    scope = context.get("asgi_scope") or {}
    if scope.get("path") in QUIET_PATHS:
        return 0
    return float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0.1"))


def setup() -> None:
    dsn = os.getenv("SENTRY_DSN")
    if not dsn:
        return
    sentry_sdk.init(
        dsn=dsn,
        environment=os.getenv("SENTRY_ENVIRONMENT", "production"),
        # Cloud Run names every revision, which ties an error to the deploy that introduced it.
        release=os.getenv("SENTRY_RELEASE") or os.getenv("K_REVISION"),
        # Invoices carry customers' fiscal and contact data: keep it out of Sentry. No user info or cookies, no
        # bodies of our requests or of the calls to pey, Facturapi and Resend, and no local variables in stack
        # traces. Sensitive headers such as Authorization are always filtered.
        data_collection={
            "user_info": False,
            "cookies": {"mode": "off"},
            "http_bodies": [],
            "stack_frame_variables": False,
            "database_query_data": False,
            "queues": False,
            "gen_ai": {"inputs": False, "outputs": False},
        },
        traces_sampler=_sample,
    )
