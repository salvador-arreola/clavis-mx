# Clavis

Every invoice carries its own CoDi charge.

## Run locally

Requires Docker and Node 22 or later. Uses no credentials and never touches production.

```sh
docker compose up --build -d --wait emulators api pey && docker compose run --rm seed
cd frontend && npm install && npm run dev
```

Open http://localhost:5173. The password for every account is `clavis1234`.

| Account | Sees |
| --- | --- |
| owner@example.com | main business (local) |
| jurado@example.com | demo account for the judges |
| nuevo@example.com | its own sandbox, with simulated payments |

Verification and password reset emails are not sent: their links appear in `docker compose logs emulators`.

Shut down with `docker compose down`. Accounts you created are lost.

The landing page runs apart from the app: `npm run dev:landing`, at http://localhost:5174.

## CoDi QR charges

Locally, charges go to a fake pey (`dev/fake_pey.py`) that signs webhooks like the real one. Pay a QR with:

```sh
curl -X POST http://localhost:9000/simulate/<QR id>              # full amount
curl -X POST "http://localhost:9000/simulate/<QR id>?amount=0.5" # partial
```

Add `&webhook=false` (or `?webhook=false`) to skip the webhook, then use "Revisar pago" in the dashboard.

A QR code cannot be revoked, so it lasts a day at most, or until the due date if that comes first (pey's minimum is
6 minutes). The payment page asks for a fresh one whenever the last expired, up to 20 per invoice a day, and never for
a canceled or paid invoice. Customers should always use the link, not a saved image of the code.

CoDi push requests ask the customer's bank app for the remaining balance (`POST /codi/pn`). pey returns the
transaction id up front, so the `codi.pn.payment_received` webhook is matched by it; "Revisar pago" falls back to
`GET /transaction/{id}`, counting the charge's base amount and not the fee the payer may pay. A request cannot be
withdrawn: it lasts 15 minutes, only one waits at a time, and an invoice gets at most 10. Accept one locally with:

```sh
curl -X POST http://localhost:9000/simulate-push/<transaction id>
```

To use the real pey, create a git-ignored `.env` at the repo root with `PEY_BASE_URL=https://api.pey.mx`, `PEY_API_KEY` and
`PEY_WEBHOOK_SECRET`, then recreate the API with `docker compose up -d api`. pey cannot reach localhost, so use
"Revisar pago" to fetch the payment. Charges are real money: use $0.01.

## Electronic invoices (CFDI)

Invoices and payment complements are stamped by [Facturapi](https://www.facturapi.io) in test mode: real UUIDs, XML and
PDF, with no fiscal validity. The API refuses live keys. Put your test key in the root `.env` as
`FACTURAPI_KEY=sk_test_...` and recreate the API (`docker compose up -d api`); without it, invoices cannot be created.
The form's "Usar cliente de prueba del SAT" link fills in SAT's test taxpayer.

The flow: the invoice is stamped (PPD, payment form 99) before it is saved, so one the SAT rejects is never charged.
Each payment then gets its payment complement, oldest first, keyed by the pey transaction so retries never stamp twice.
Only unpaid invoices can be canceled.

Every invoice has a due date (a week from today by default, printed on the CFDI as its payment conditions). It lasts
until the end of that day in Mexico City; after it, an invoice with a balance shows as "Vencida". The dashboard adds
the overdue amount, what was collected today and the average time from issuing to full payment.

## Customer emails

When an invoice has the customer's email, Clavis sends it through [Resend](https://resend.com) from its own domain:
the invoice PDF and XML plus a button to pay it with CoDi. Each stamped payment complement goes out as a receipt with
the remaining balance. When the SAT accepts a cancellation, the customer is told not to pay the QR or push requests
they still hold, with the SAT's cancellation acknowledgment attached. A failed email never blocks the invoice or the payment; the detail panel shows the outcome and
can send it again (five times per invoice), also to a new address. Only the owner can email third parties: sandboxes
and the demo account can only email their own verified address, so a public sign-up cannot use the domain for spam.

Locally, emails go to a fake Resend in the pey container: `curl localhost:9000/emails` lists them.

## Payment reminders

Invoices with a balance get an email the day before their due date, and an email plus a CoDi push request 1, 3 and 7
days after it. Cloud Scheduler calls `POST /api/jobs/reminders` Monday to Saturday at 10:00 Mexico City (a step that
falls on a Sunday goes out on Monday; after missed runs only the latest step goes out). The call carries a
Google-signed OIDC token for `JOB_SERVICE_ACCOUNT` and `JOB_AUDIENCE`. Each step is claimed in a transaction first,
so it is sent once. The panel shows the history and the next reminder, can turn them off per invoice, and can send
one now (five per invoice). A push still waiting for an answer is not repeated. Run the job locally with:

```sh
docker compose exec api python -c "from app import reminders; print(reminders.run())"
```

## Privacy notice

The full notice is at https://clavis.mx/privacidad, a second page of the landing build (`frontend/src/views/Privacy.vue`,
served by a hosting rewrite with no redirects), following the Ley Federal de
Protección de Datos Personales en Posesión de los Particulares (2025). The responsible party and contact address live in
`frontend/src/lib/privacy.ts`. Short notices sit where data is collected (sign-up and sign-in, the invoice form), and the
landing, dashboard, payment page and every email link to the full one. Requests go to privacy@clavis.mx.

## Refunds

pey cannot send money back: a settled CoDi transfer is final and refunds go out from the business's own bank. Two cases
are set aside as "por devolver": a payment on a canceled invoice, and the excess of an overpayment (the part beyond the
balance, which never entered a payment complement). The dashboard shows the payer's CLABE and bank from the webhook and
the amount; after the SPEI transfer, its tracking key is registered and the refund shows as sent, with a link to
Banxico's CEP. Refunding an overpayment brings the invoice back to its total.

## Error reporting

With `SENTRY_DSN` set, the API reports unhandled errors, 5xx responses and `logging` errors to Sentry, tagged with the
Cloud Run revision (`backend/app/monitoring.py`). Customer data stays out: no request or provider bodies, no user info
or cookies, and no local variables in stack traces. Without the variable, as in local runs and tests, nothing is sent.

## Tests

```sh
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
FIRESTORE_EMULATOR_HOST=127.0.0.1:8081 .venv/bin/python -m pytest
```

Without the emulator, the tests that need Firestore are skipped.
