"""Firestore writes for invoices, charges and payments. All money is integer cents."""
import secrets
from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from typing import NamedTuple

from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore

from .access import is_sandbox

# A QR cannot be revoked, so it lives at most a day (or until the due date, if sooner): a canceled invoice's
# codes stop working soon. The payment page asks for a new one whenever the last one expired.
QR_MAX_SECONDS = 24 * 3600
QR_MIN_SECONDS = 360  # pey's minimum
PUBLIC_DAILY_QRS = 20  # per invoice, created from the payment page
LOCK = timedelta(seconds=45)
DEMO_MAX_CENTS = 100
DEMO_DAILY_CHARGES = 30  # QR codes and push requests together
DEMO_DAILY_MAILS = 30  # emails the demo sends to addresses other than its own
PUSH_SECONDS = 15 * 60
MAX_PUSHES = 10  # per invoice: a phone should not be flooded with requests
SANDBOX_MAX_INVOICES = 50
REP_LEASE = timedelta(seconds=90)


class Conflict(Exception):
    pass


class NotFound(Exception):
    pass


class QuotaExceeded(Exception):
    pass


def now() -> datetime:
    return datetime.now(timezone.utc)


def to_cents(amount) -> int:
    return int((Decimal(str(amount)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


@lru_cache
def db() -> firestore.Client:
    return firestore.Client()


def _business(bid: str):
    return db().collection("businesses").document(bid)


def _invoice(bid: str, invoice_id: str):
    return _business(bid).collection("invoices").document(invoice_id)


def new_invoice_id(bid: str) -> str:
    return _business(bid).collection("invoices").document().id


def check_quota(bid: str) -> None:
    """Fail before stamping a CFDI that could not be saved."""
    counters = _business(bid).collection("meta").document("counters").get().to_dict() or {}
    if is_sandbox(bid) and (counters.get("folio") or 0) >= SANDBOX_MAX_INVOICES:
        raise QuotaExceeded


MEXICO = timezone(timedelta(hours=-6))  # Mexico City has no daylight saving time since 2022


def due_at(day: date) -> datetime:
    """An invoice is due until the end of its due date, Mexico City time."""
    return datetime.combine(day, time(23, 59, 59), MEXICO)


def today() -> date:
    return now().astimezone(MEXICO).date()


def consent_record(access, contacts: dict) -> dict:
    """Who confirmed that the customer agreed to be reached at these contacts, and when."""
    return {"at": now(), "by": access.email, "role": access.role, **contacts}


def add_consent(bid: str, invoice_id: str, record: dict) -> None:
    _invoice(bid, invoice_id).update({"contactConsents": firestore.ArrayUnion([record])})


def create_invoice(bid: str, invoice_id: str, customer: dict, concept: str, total_cents: int,
                   cfdi: dict | None, due_date: date | None = None, consent: dict | None = None) -> str:
    client = db()
    counter = _business(bid).collection("meta").document("counters")
    ref = _invoice(bid, invoice_id)
    pay_token = secrets.token_urlsafe(24)

    @firestore.transactional
    def run(tx):
        folio = ((counter.get(transaction=tx).to_dict() or {}).get("folio") or 0) + 1
        if is_sandbox(bid) and folio > SANDBOX_MAX_INVOICES:
            raise QuotaExceeded
        if folio > 9_999_999:
            raise Conflict("No more folios")  # numRef holds 7 digits
        tx.set(counter, {"folio": folio}, merge=True)
        tx.create(ref, {
            "folio": folio, "customerName": customer["legalName"], "customer": customer, "concept": concept,
            "totalCents": total_cents, "paidCents": 0, "status": "pending", "cfdi": cfdi,
            **({"dueDate": due_date.isoformat(), "dueAt": due_at(due_date)} if due_date else {}),
            "payToken": pay_token, "activeCharge": None, "createdAt": now(),
            **({"contactConsents": [consent]} if consent else {}),
        })
        # Top level, so the browser can never read it.
        tx.create(client.collection("pay_links").document(pay_token), {"bid": bid, "invoiceId": ref.id})

    run(client.transaction())
    return ref.id


def qr_seconds(invoice: dict) -> int:
    """Lifetime of a new QR: 24 hours, or less if the invoice falls due sooner."""
    seconds = QR_MAX_SECONDS
    if due := invoice.get("dueAt"):
        left = int((due - now()).total_seconds())
        if left > 0:  # an overdue invoice can still be paid, for a full day
            seconds = min(seconds, max(left, QR_MIN_SECONDS))
    return seconds


def _active(invoice: dict) -> dict | None:
    charge = invoice.get("activeCharge")
    remaining = invoice["totalCents"] - invoice["paidCents"]
    if charge and charge["amountCents"] == remaining and charge["expiresAt"] > now() + timedelta(minutes=5):
        return charge
    return None


def _chargeable(tx, ref) -> dict:
    snap = ref.get(transaction=tx)
    if not snap.exists:
        raise NotFound
    return _chargeable_invoice(snap.to_dict())


def _chargeable_invoice(invoice: dict) -> dict:
    if invoice.get("cancel"):
        raise Conflict("La factura está cancelada")
    if invoice["totalCents"] - invoice["paidCents"] <= 0:
        raise Conflict("La factura ya está pagada")
    if (cfdi := invoice.get("cfdi")) and cfdi.get("status") != "valid":
        raise Conflict("La factura aún se está timbrando. Intenta en unos minutos")
    return invoice


def _spend_demo_quota(tx, bid: str, remaining: int) -> None:
    quota = _business(bid).collection("meta").document(f"qr-{now():%Y%m%d}")
    used = (quota.get(transaction=tx).to_dict() or {}).get("count", 0)
    if remaining > DEMO_MAX_CENTS or used >= DEMO_DAILY_CHARGES:
        raise QuotaExceeded
    tx.set(quota, {"count": used + 1})


class MailQuota(Exception):
    pass


def spend_demo_mail(bid: str) -> None:
    quota = _business(bid).collection("meta").document(f"mail-{now():%Y%m%d}")

    @firestore.transactional
    def run(tx):
        used = (quota.get(transaction=tx).to_dict() or {}).get("count", 0)
        if used >= DEMO_DAILY_MAILS:
            raise MailQuota
        tx.set(quota, {"count": used + 1})

    run(db().transaction())


def begin_charge(bid: str, invoice_id: str, *, demo: bool, public: bool = False) -> tuple[dict, dict | None]:
    """Return the invoice and its live QR, or take the lock so only one QR gets created.
    `public`: asked by the payment page, where anyone with the link can call it, so it is capped per day."""
    client = db()
    ref = _invoice(bid, invoice_id)

    @firestore.transactional
    def run(tx):
        invoice = _chargeable(tx, ref)
        if charge := _active(invoice):
            return invoice, charge
        if (lock := invoice.get("chargeLock")) and lock > now() - LOCK:
            raise Conflict("Ya se está generando el cobro")
        update: dict = {"chargeLock": now()}
        if public:
            day = today().isoformat()
            used = invoice.get("publicQrs") or {}
            count = used.get("count", 0) if used.get("day") == day else 0
            if count >= PUBLIC_DAILY_QRS:
                raise QuotaExceeded
            update["publicQrs"] = {"day": day, "count": count + 1}
        if demo:
            _spend_demo_quota(tx, bid, invoice["totalCents"] - invoice["paidCents"])
        tx.update(ref, update)
        return invoice, None

    return run(client.transaction())


def live_push(invoice: dict) -> dict | None:
    push = invoice.get("lastPush")
    return push if push and push["status"] == "pending" and push["expiresAt"] > now() else None


def begin_push(bid: str, invoice_id: str, phone: str, *, demo: bool) -> dict:
    """Take the lock for one push request: a request cannot be withdrawn, so only one waits at a time."""
    client = db()
    ref = _invoice(bid, invoice_id)

    @firestore.transactional
    def run(tx):
        invoice = _chargeable(tx, ref)
        if push := live_push(invoice):
            raise Conflict("Ya hay una solicitud esperando respuesta. Vence a las "
                           f"{push['expiresAt'].astimezone(timezone(timedelta(hours=-6))):%H:%M}")
        if (lock := invoice.get("pushLock")) and lock > now() - LOCK:
            raise Conflict("Ya se está enviando la solicitud")
        if invoice.get("pushCount", 0) >= MAX_PUSHES:
            raise Conflict(f"Esta factura ya recibió {MAX_PUSHES} solicitudes de pago")
        if demo:
            _spend_demo_quota(tx, bid, invoice["totalCents"] - invoice["paidCents"])
        tx.update(ref, {"pushLock": now(), "pushCount": invoice.get("pushCount", 0) + 1, "customer.phone": phone})
        return invoice

    return run(client.transaction())


def release_push(bid: str, invoice_id: str) -> None:
    _invoice(bid, invoice_id).update({"pushLock": None})


def finish_push(bid: str, invoice_id: str, transaction_id: str, phone: str, amount_cents: int) -> dict:
    """pey names the transaction up front, so its payment is matched by that id."""
    client = db()
    push = {"id": transaction_id, "phone": phone, "amountCents": amount_cents, "status": "pending",
            "sentAt": now(), "expiresAt": now() + timedelta(seconds=PUSH_SECONDS)}
    batch = client.batch()
    batch.create(_business(bid).collection("charges").document(transaction_id), {
        **push, "kind": "push", "invoiceId": invoice_id, "createdAt": now()})
    batch.create(client.collection("charge_index").document(transaction_id), {"bid": bid, "invoiceId": invoice_id})
    batch.update(_invoice(bid, invoice_id), {"lastPush": push, "pushLock": None})
    batch.commit()
    return push


def release_charge(bid: str, invoice_id: str) -> None:
    _invoice(bid, invoice_id).update({"chargeLock": None})


def finish_charge(bid: str, invoice_id: str, qr: dict, amount_cents: int, seconds: int) -> dict:
    client = db()
    charge = {
        "id": qr["id"], "qrString": qr["qrString"], "amountCents": amount_cents,
        "expiresAt": now() + timedelta(seconds=seconds),
    }
    batch = client.batch()
    batch.create(_business(bid).collection("charges").document(qr["id"]), {
        **charge, "kind": "qr", "invoiceId": invoice_id, "createdAt": now(),
    })
    batch.create(client.collection("charge_index").document(qr["id"]), {"bid": bid, "invoiceId": invoice_id})
    batch.update(_invoice(bid, invoice_id), {"activeCharge": charge, "chargeLock": None})
    batch.commit()
    return charge


def get_invoice(bid: str, invoice_id: str) -> dict:
    snap = _invoice(bid, invoice_id).get()
    if not snap.exists:
        raise NotFound
    return snap.to_dict()


def invoice_charges(bid: str, invoice_id: str, kind: str | None = None) -> list[str]:
    query = _business(bid).collection("charges").where(
        filter=firestore.FieldFilter("invoiceId", "==", invoice_id))
    return [d.id for d in query.stream() if kind is None or d.to_dict().get("kind", "qr") == kind]


def pay_link(token: str) -> dict:
    """The invoice a payment-page token points to: {bid, invoiceId}."""
    link = db().collection("pay_links").document(token).get()
    if not link.exists:
        raise NotFound
    return link.to_dict()


def public_invoice(token: str) -> dict:
    target = pay_link(token)
    invoice = get_invoice(target["bid"], target["invoiceId"])
    charge = _active(invoice) if invoice["status"] in ("pending", "partial") and not invoice.get("cancel") else None
    return {
        "concept": invoice["concept"], "status": "canceled" if invoice.get("cancel") else invoice["status"],
        "remainingCents": max(0, invoice["totalCents"] - invoice["paidCents"]),
        "qrString": charge["qrString"] if charge else None,
        "simulated": is_sandbox(target["bid"]),
        "dueDate": invoice.get("dueDate"),
        # The page may ask for a fresh QR when there is none.
        "payable": charge is None and invoice["status"] in ("pending", "partial") and not invoice.get("cancel")
        and (invoice.get("cfdi") or {}).get("status", "valid") == "valid",
    }


class Recorded(NamedTuple):
    result: str  # recorded, duplicate or unmatched
    bid: str | None = None
    invoice_id: str | None = None


PAYER_FIELDS = ("clabe", "bankCode", "accountType")


def record_payment(*, transaction_id: str, charge_id: str, amount_cents: int, date_paid: int | None,
                   tracking_key: str | None, metadata: dict | None, source: str,
                   payer: dict | None = None) -> Recorded:
    """Idempotent by transactionId, shared by the webhook and the polling fallback."""
    client = db()
    index = client.collection("charge_index").document(charge_id).get().to_dict()
    if not index:
        # Our own metadata covers a crash between creating the QR and indexing it.
        meta = metadata or {}
        bid, invoice_id = meta.get("bid"), meta.get("invoiceId")
        if (isinstance(bid, str) and isinstance(invoice_id, str) and bid and invoice_id
                and "/" not in bid + invoice_id and _invoice(bid, invoice_id).get().exists):
            index = {"bid": bid, "invoiceId": invoice_id}
    payment = {
        "chargeId": charge_id, "amountCents": amount_cents, "trackingKey": tracking_key, "source": source,
        "paidAt": datetime.fromtimestamp(date_paid, timezone.utc) if date_paid else now(),
        "recordedAt": now(),
        # Who paid, as pey reports it: needed to send a refund back.
        "payer": {k: v for k, v in (payer or {}).items() if k in PAYER_FIELDS and isinstance(v, (str, int))} or None,
    }
    if not index:
        try:
            client.collection("unmatched_payments").document(transaction_id).create(payment)
        except AlreadyExists:
            pass
        return Recorded("unmatched")

    bid, invoice_id = index["bid"], index["invoiceId"]
    # Simulated and real payments never mix.
    if is_sandbox(bid) != (source == "simulated"):
        raise RuntimeError("Payment source does not match the business")
    ref = _invoice(bid, invoice_id)
    pay_ref = _business(bid).collection("payments").document(transaction_id)

    @firestore.transactional
    def run(tx):
        if pay_ref.get(transaction=tx).exists:
            return Recorded("duplicate", bid, invoice_id)
        invoice = ref.get(transaction=tx).to_dict()
        push_paid = {"lastPush.status": "paid"} if (invoice.get("lastPush") or {}).get("id") == charge_id else {}
        if invoice.get("cancel"):
            # A QR cannot be revoked: money that arrives after a cancellation goes back to the payer.
            tx.create(pay_ref, {**payment, "invoiceId": invoice_id, "appliedCents": 0, "rep": None,
                                "refund": {"status": "due", "amountCents": amount_cents, "reason": "canceled"}})
            tx.update(ref, {"refundDueCents": firestore.Increment(amount_cents), "activeCharge": None, **push_paid})
            return Recorded("recorded", bid, invoice_id)
        total = invoice["totalCents"]
        applied = max(0, min(amount_cents, total - invoice["paidCents"]))
        paid = invoice["paidCents"] + amount_cents
        status = "partial" if paid < total else "paid" if paid == total else "overpaid"
        # Only the part that settles the balance gets a payment complement; the excess goes back.
        needs_rep = applied > 0 and bool(invoice.get("cfdi"))
        excess = amount_cents - applied
        tx.create(pay_ref, {**payment, "invoiceId": invoice_id, "appliedCents": applied,
                            "rep": {"status": "queued"} if needs_rep else None,
                            **({"refund": {"status": "due", "amountCents": excess, "reason": "overpaid"}} if excess else {})})
        tx.update(ref, {"paidCents": paid, "status": status, "activeCharge": None, "lastPaidAt": payment["paidAt"], **push_paid,
                        **({"refundDueCents": firestore.Increment(excess)} if excess else {})})
        return Recorded("recorded", bid, invoice_id)

    return run(client.transaction())


def register_refund(bid: str, payment_id: str, tracking_key: str) -> dict:
    """Record a refund the business already sent from its bank. pey cannot send money back."""
    client = db()
    pay_ref = _business(bid).collection("payments").document(payment_id)

    @firestore.transactional
    def run(tx):
        snap = pay_ref.get(transaction=tx)
        if not snap.exists:
            raise NotFound
        payment = snap.to_dict()
        refund = payment.get("refund") or {}
        if refund.get("status") != "due":
            raise Conflict("Este pago no tiene una devolución pendiente")
        ref = _invoice(bid, payment["invoiceId"])
        invoice = ref.get(transaction=tx).to_dict()
        amount = refund["amountCents"]
        update: dict = {"refundDueCents": firestore.Increment(-amount), "refundedCents": firestore.Increment(amount)}
        if refund.get("reason") == "overpaid":
            # The excess was counted as paid; a late payment on a canceled invoice never was.
            paid = invoice["paidCents"] - amount
            update |= {"paidCents": paid, "status": "partial" if paid < invoice["totalCents"]
                       else "paid" if paid == invoice["totalCents"] else "overpaid"}
        done = {**refund, "status": "sent", "trackingKey": tracking_key, "sentAt": now()}
        tx.update(pay_ref, {"refund": done})
        tx.update(ref, update)
        return done

    return run(client.transaction())


# Reminders. Steps are days relative to the due date; the job runs Monday to Saturday at 10:00 Mexico City,
# so a step that falls on a Sunday goes out on Monday.
REMINDER_STEPS = (("before", -1), ("d1", 1), ("d3", 3), ("d7", 7))
MAX_MANUAL_REMINDERS = 5


def reminder_due(invoice: dict, day: date) -> str | None:
    """The reminder step this invoice should get today, if any. After a missed run, only the latest step goes out."""
    reminders = invoice.get("reminders") or {}
    if reminders.get("enabled") is False or not invoice.get("dueDate") or invoice.get("cancel"):
        return None
    if invoice["totalCents"] - invoice["paidCents"] <= 0 or (invoice.get("cfdi") or {}).get("status") != "valid":
        return None
    due = date.fromisoformat(invoice["dueDate"])
    reached = [step for step, offset in REMINDER_STEPS if due + timedelta(days=offset) <= day
               and (step != "before" or day <= due)]  # "vence mañana" is pointless once overdue
    if not reached or reached[-1] in (reminders.get("steps") or {}):
        return None
    return reached[-1]


def reminder_candidates():
    """Invoices due between a month ago and tomorrow, across businesses: (bid, invoice id, invoice).
    A month, not a week, so a last reminder missed while the job was down still goes out."""
    start, end = due_at(today() - timedelta(days=30)), due_at(today() + timedelta(days=1))
    query = db().collection_group("invoices").where(filter=firestore.FieldFilter("dueAt", ">=", start)).where(
        filter=firestore.FieldFilter("dueAt", "<=", end))
    for snap in query.stream():
        yield snap.reference.parent.parent.id, snap.id, snap.to_dict()


def claim_reminder(bid: str, invoice_id: str, step: str | None) -> tuple[str, dict]:
    """Reserve a reminder so it goes out once. `step=None` is a manual reminder, capped per invoice."""
    client = db()
    ref = _invoice(bid, invoice_id)

    @firestore.transactional
    def run(tx):
        snap = ref.get(transaction=tx)
        if not snap.exists:
            raise NotFound
        invoice = snap.to_dict()
        reminders = invoice.get("reminders") or {}
        if step is None:
            _chargeable_invoice(invoice)
            count = reminders.get("manualCount", 0) + 1
            if count > MAX_MANUAL_REMINDERS:
                raise QuotaExceeded
            name, update = f"manual-{count}", {"reminders.manualCount": count}
        else:
            if reminder_due(invoice, today()) != step:
                raise Conflict("Already sent or no longer due")
            name, update = step, {}
        tx.update(ref, {**update, f"reminders.steps.`{name}`": {"status": "sending", "at": now()}})
        return name, invoice

    return run(client.transaction())


def set_reminder(bid: str, invoice_id: str, name: str, result: dict) -> None:
    _invoice(bid, invoice_id).update({f"reminders.steps.`{name}`": result})


def set_reminders_enabled(bid: str, invoice_id: str, enabled: bool) -> None:
    ref = _invoice(bid, invoice_id)
    if not ref.get().exists:
        raise NotFound
    ref.update({"reminders.enabled": enabled})


# Email bookkeeping.

def count_mail(bid: str, invoice_id: str, limit: int) -> int:
    """Number this send (1, 2, ...) for its idempotency key, refusing past `limit`."""
    client = db()
    ref = _invoice(bid, invoice_id)

    @firestore.transactional
    def run(tx):
        count = (ref.get(transaction=tx).to_dict() or {}).get("mailCount", 0) + 1
        if count > limit:
            raise QuotaExceeded
        tx.update(ref, {"mailCount": count})
        return count

    return run(client.transaction())


def set_mail(bid: str, invoice_id: str, mail: dict) -> None:
    _invoice(bid, invoice_id).update({"mail": mail})


def set_cancel_mail(bid: str, invoice_id: str, mail: dict) -> None:
    _invoice(bid, invoice_id).update({"cancelMail": mail})


def set_payment_mail(bid: str, payment_id: str, mail: dict) -> None:
    _business(bid).collection("payments").document(payment_id).update({"mail": mail})


def set_customer_email(bid: str, invoice_id: str, email: str) -> None:
    ref = _invoice(bid, invoice_id)
    if not ref.get().exists:
        raise NotFound
    ref.update({"customer.email": email})


# CFDI bookkeeping. Facturapi calls happen outside these transactions.

def set_cfdi(bid: str, invoice_id: str, cfdi: dict) -> None:
    _invoice(bid, invoice_id).update({"cfdi": cfdi})


def take_rep_lease(bid: str, invoice_id: str) -> bool:
    """One worker per invoice issues complements, so installments go out in order."""
    client = db()
    ref = _invoice(bid, invoice_id)

    @firestore.transactional
    def run(tx):
        lease = (ref.get(transaction=tx).to_dict() or {}).get("repLease")
        if lease and lease > now() - REP_LEASE:
            return False
        tx.update(ref, {"repLease": now()})
        return True

    return run(client.transaction())


def release_rep_lease(bid: str, invoice_id: str) -> None:
    _invoice(bid, invoice_id).update({"repLease": None})


def payments_needing_rep(bid: str, invoice_id: str) -> list[tuple[str, dict]]:
    query = _business(bid).collection("payments").where(
        filter=firestore.FieldFilter("invoiceId", "==", invoice_id))
    pending = [(d.id, d.to_dict()) for d in query.stream()]
    pending = [(i, p) for i, p in pending if (p.get("rep") or {}).get("status") in ("queued", "failed", "pending")]
    return sorted(pending, key=lambda item: (item[1]["paidAt"], item[1]["recordedAt"]))


def get_payment(bid: str, payment_id: str) -> dict:
    snap = _business(bid).collection("payments").document(payment_id).get()
    if not snap.exists:
        raise NotFound
    return snap.to_dict()


def set_rep(bid: str, payment_id: str, rep: dict) -> None:
    _business(bid).collection("payments").document(payment_id).update({"rep": rep})


def begin_cancel(bid: str, invoice_id: str, motive: str) -> dict:
    """Stop new charges before asking the SAT, so nothing new gets paid meanwhile."""
    client = db()
    ref = _invoice(bid, invoice_id)

    @firestore.transactional
    def run(tx):
        snap = ref.get(transaction=tx)
        if not snap.exists:
            raise NotFound
        invoice = snap.to_dict()
        if invoice.get("cancel"):
            raise Conflict("La factura ya tiene una cancelación en curso")
        if invoice["paidCents"] > 0:
            raise Conflict("La factura tiene pagos: primero hay que devolverlos y cancelar sus complementos")
        if (lock := invoice.get("chargeLock")) and lock > now() - LOCK:
            raise Conflict("Se está generando un cobro. Intenta en un momento")
        cfdi = invoice.get("cfdi") or {}
        if cfdi.get("status") != "valid":
            raise Conflict("Solo se puede cancelar una factura timbrada")
        tx.update(ref, {"cancel": {"status": "requested", "motive": motive, "requestedAt": now()},
                        "activeCharge": None})
        return invoice

    return run(client.transaction())


def set_cancel(bid: str, invoice_id: str, cancel: dict | None, cfdi: dict | None = None) -> None:
    """`cancel=None` undoes a cancellation that failed or that the customer rejected."""
    update: dict = {"cancel": cancel}
    if cfdi is not None:
        update["cfdi"] = cfdi
    if cancel and cancel.get("status") == "accepted":
        update["status"] = "canceled"
    _invoice(bid, invoice_id).update(update)


def simulate_payment(bid: str, invoice_id: str, kind: str) -> Recorded:
    """Pay a sandbox invoice. Amounts and ids are ours, so retries and double clicks count once."""
    if not is_sandbox(bid):
        raise RuntimeError("Only sandboxes can simulate payments")
    invoice = get_invoice(bid, invoice_id)
    remaining = invoice["totalCents"] - invoice["paidCents"]
    if kind == "late":
        if not invoice.get("cancel") or not (charges := invoice_charges(bid, invoice_id, "qr")):
            raise Conflict("Solo una factura cancelada que tuvo un QR puede recibir un pago tardío")
        charge_id, tx_id, amount = charges[0], f"SIM-{invoice_id}-late", invoice["totalCents"]
    elif kind == "again":
        if invoice["status"] != "paid":
            raise Conflict("Solo una factura pagada se puede pagar de nuevo")
        charge_id, tx_id, amount = invoice_charges(bid, invoice_id, "qr")[0], f"SIM-{invoice_id}-again", invoice["totalCents"]
    elif kind == "push":
        if not (push := live_push(invoice)):
            raise Conflict("Envía una solicitud al celular antes de simular que la aceptan")
        # pey pays a push request under the transaction id it gave when sending it.
        charge_id, tx_id, amount = push["id"], push["id"], push["amountCents"]
    else:
        charge = _active(invoice)
        if charge is None:
            raise Conflict("Genera un QR antes de simular el pago")
        if kind == "partial" and remaining < 2:
            raise Conflict("El monto es muy pequeño para un pago parcial")
        # One payment per QR: full and partial share the id.
        charge_id, tx_id = charge["id"], f"SIM-{charge['id']}"
        amount = remaining if kind == "full" else remaining // 2
    return record_payment(
        transaction_id=tx_id, charge_id=charge_id, amount_cents=amount, date_paid=None,
        tracking_key=None, metadata=None, source="simulated",
    )
