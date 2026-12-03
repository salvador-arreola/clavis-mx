"""Payment reminders: an email the day before the due date; an email and a CoDi push request 1, 3 and 7 days after.

Cloud Scheduler calls the job Monday to Saturday at 10:00 Mexico City. Each step is claimed in a transaction
before anything is sent, so a repeated run never sends twice.
"""
import logging

from . import charges, notify, pey, store
from .access import DEMO

log = logging.getLogger(__name__)


def _push(bid: str, invoice_id: str, phone: str | None) -> dict | None:
    if not phone:
        return None
    try:
        charges.send_push(bid, invoice_id, phone, demo=bid == DEMO)
    except store.Conflict as e:
        return {"status": "skipped", "error": str(e)}  # e.g. a request is still waiting for an answer
    except store.QuotaExceeded:
        return {"status": "skipped", "error": "Límite diario de cobros alcanzado"}
    except pey.PeyError:
        return {"status": "failed", "error": "pey no aceptó la solicitud"}
    return {"status": "sent"}


def send(bid: str, invoice_id: str, step: str | None) -> dict:
    """Send one reminder. `step=None` is a manual one. Raises store errors when it cannot be claimed."""
    name, invoice = store.claim_reminder(bid, invoice_id, step)
    customer = invoice.get("customer") or {}
    email = notify.reminder(bid, invoice_id, name) if customer.get("email") else None
    # The day before is a friendly heads-up: no payment request yet.
    push = _push(bid, invoice_id, customer.get("phone")) if name != "before" else None
    result = {"status": "sent" if "sent" in ((email or {}).get("status"), (push or {}).get("status")) else
              "failed" if email or push else "skipped",
              "at": store.now(), "email": email and {k: email[k] for k in ("status", "error") if k in email},
              "push": push}
    store.set_reminder(bid, invoice_id, name, result)
    return {"name": name, **result}


def run() -> dict:
    """The scheduled job: every invoice whose reminder step is due today."""
    counts = {"sent": 0, "failed": 0, "skipped": 0}
    day = store.today()
    for bid, invoice_id, invoice in store.reminder_candidates():
        step = store.reminder_due(invoice, day)
        if not step:
            continue
        try:
            counts[send(bid, invoice_id, step)["status"]] += 1
        except (store.Conflict, store.NotFound):
            continue  # another run took it, or it changed meanwhile
        except Exception:
            log.exception("Reminder for %s failed", invoice_id)
            counts["failed"] += 1
    log.info("Reminders: %s", counts)
    return counts
