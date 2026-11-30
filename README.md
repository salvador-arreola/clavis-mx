# Clavis

Every invoice carries its own CoDi charge.

## Run locally

Requires Docker and Node 22 or later. Uses no credentials and never touches production.

```sh
docker compose up --build -d --wait emulators api && docker compose run --rm seed
cd frontend && npm install && npm run dev
```

Open http://localhost:5173. The password for every account is `clavis1234`.

| Account | Sees |
| --- | --- |
| owner@example.com | main business (local) |
| jurado@example.com | demo account for the judges |
| nuevo@example.com | fictional data |

Verification and password reset emails are not sent: their links appear in `docker compose logs emulators`.

Shut down with `docker compose down`. Accounts you created are lost.

## Tests

```sh
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```
