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

To use the real pey, create a git-ignored `.env` at the repo root with `PEY_BASE_URL=https://api.pey.mx`, `PEY_API_KEY` and
`PEY_WEBHOOK_SECRET`, then recreate the API with `docker compose up -d api`. pey cannot reach localhost, so use
"Revisar pago" to fetch the payment. Charges are real money: use $0.01.

## Tests

```sh
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
FIRESTORE_EMULATOR_HOST=127.0.0.1:8081 .venv/bin/python -m pytest
```

Without the emulator, the tests that need Firestore are skipped.
