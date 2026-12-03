#!/usr/bin/env bash
# Deploy an image to Cloud Run: without traffic, checked, switched, checked again. Rolls back on failure.
# Environment variables and secrets stay as configured in the service.
# Usage: deploy-api.sh <image@sha256:digest> <commit>
set -euo pipefail
image=${1:?image with digest} commit=${2:?commit}
: "${PROJECT:?}" "${REGION:?}"
service=clavis-api
here=$(cd "$(dirname "$0")" && pwd)
run() { gcloud run "$@" --project "$PROJECT" --region "$REGION" --quiet; }
field() { run services describe "$service" --format=json | jq -er "$1"; }

[[ $image == *@sha256:* ]] || { echo "The image must be pinned to a digest"; exit 1; }
previous=$(field '[.status.traffic[] | select(.percent == 100) | .revisionName][0]')
echo "Serving now: $previous"

run services update "$service" --image "$image" --update-labels "commit-sha=$commit" --no-traffic --tag next
new=$(field '.status.latestReadyRevisionName')
next_url=$(field '.status.traffic[] | select(.tag == "next") | .url')
[[ $(field '[.status.traffic[] | select(.tag == "next") | .revisionName][0]') == "$new" ]] || { echo "The next tag is not on $new"; exit 1; }
[[ $(run revisions describe "$new" --format=json | jq -er '.spec.containers[0].image') == "$image" ]] || { echo "$new does not run $image"; exit 1; }
[[ $new != "$previous" ]] || { echo "No new revision was created"; exit 1; }

echo "Checking $new before it gets traffic"
bash "$here/smoke-api.sh" "$next_url"

rollback() {
  echo "Failed: going back to $previous"
  run services update-traffic "$service" --to-revisions "$previous=100"
  exit 1
}
live_url=$(field '.status.url')
run services update-traffic "$service" --to-revisions "$new=100" || rollback
bash "$here/smoke-api.sh" "$live_url" || rollback
echo "Live: $new (previous: $previous)"
