#!/usr/bin/env bash
# Quick checks that an API URL answers like production should, without credentials or side effects.
# Usage: smoke-api.sh <base url>
set -euo pipefail
base=${1:?base url}
fail=0
check() { # expected status, method, path, description
  got=$(curl -s -o /dev/null -w '%{http_code}' -m 20 -X "$2" -H 'Content-Type: application/json' ${4:+-d "$4"} "$base$3")
  if [[ $got == "$1" ]]; then echo "ok   $1 $2 $3"; else echo "FAIL $2 $3: expected $1, got $got"; fail=1; fi
}
check 200 GET /api/health
check 401 POST /api/session
check 401 POST /api/invoices
check 400 POST /api/webhooks/pey '{}'          # unsigned events are refused
check 404 GET /api/public/pay/does-not-exist     # Firestore is reachable
check 401 POST /api/jobs/reminders               # only Cloud Scheduler may call it
exit $fail
