#!/usr/bin/env bash
# One-time setup: lets this repo's release workflow deploy with Workload Identity Federation, without keys.
# Needs gcloud and gh sessions with owner permissions. Safe to run again.
set -euo pipefail
PROJECT=clavis-mx REGION=us-central1 REPO=salvador-arreola/clavis-mx
POOL=github-release PROVIDER=github
# Numeric ids survive renames and cannot be taken over by recreating the repo with the same name.
REPO_ID=$(gh api "repos/$REPO" --jq .id)
OWNER_ID=$(gh api "repos/$REPO" --jq .owner.id)
NUMBER=$(gcloud projects describe $PROJECT --format='value(projectNumber)')
g() { gcloud "$@" --project $PROJECT --quiet; }

g services enable sts.googleapis.com iamcredentials.googleapis.com

g iam workload-identity-pools describe $POOL --location global >/dev/null 2>&1 ||
  g iam workload-identity-pools create $POOL --location global --display-name "GitHub releases"

# Only this repository and owner, only a push of a release tag, only from release.yml.
mapping="google.subject=assertion.sub,attribute.target=assertion.repository_id+'/'+assertion.environment"
condition="assertion.repository_id=='$REPO_ID' && assertion.repository_owner_id=='$OWNER_ID'"
condition+=" && assertion.event_name=='push' && assertion.ref_type=='tag'"
condition+=" && assertion.ref.matches('^refs/tags/v[0-9]+[.][0-9]+[.][0-9]+(-(api|app|landing))?$')"
condition+=" && assertion.workflow_ref.startsWith('$REPO/.github/workflows/release.yml@')"
verb=create-oidc
g iam workload-identity-pools providers describe $PROVIDER --workload-identity-pool $POOL --location global >/dev/null 2>&1 && verb=update-oidc
g iam workload-identity-pools providers $verb $PROVIDER --workload-identity-pool $POOL --location global \
  --issuer-uri https://token.actions.githubusercontent.com \
  --attribute-mapping "$mapping" --attribute-condition "$condition"

account() { g iam service-accounts describe "$1@$PROJECT.iam.gserviceaccount.com" >/dev/null 2>&1 || { g iam service-accounts create "$1" --display-name "$2"; sleep 10; }; }
allow() { # account, GitHub environment: only jobs running in that environment can act as the account
  g iam service-accounts add-iam-policy-binding "$1@$PROJECT.iam.gserviceaccount.com" --role roles/iam.workloadIdentityUser --format=none \
    --member "principalSet://iam.googleapis.com/projects/$NUMBER/locations/global/workloadIdentityPools/$POOL/attribute.target/$REPO_ID/$2"
}
api=serviceAccount:gha-api@$PROJECT.iam.gserviceaccount.com
hosting=serviceAccount:gha-hosting@$PROJECT.iam.gserviceaccount.com

# API: push to one repository, update one service, and run it as one account.
account gha-api "GitHub release: API"
allow gha-api production-api
g artifacts repositories add-iam-policy-binding clavis --location $REGION --member $api --role roles/artifactregistry.writer --format=none
g run services add-iam-policy-binding clavis-api --region $REGION --member $api --role roles/run.developer --format=none
g iam service-accounts add-iam-policy-binding clavis-api-run@$PROJECT.iam.gserviceaccount.com --member $api --role roles/iam.serviceAccountUser --format=none

# Hosting: the role covers every site of the project; Firebase has no narrower one. The app's /api rewrite needs to
# read the Cloud Run service.
account gha-hosting "GitHub release: Hosting"
allow gha-hosting production-hosting
g projects add-iam-policy-binding $PROJECT --member $hosting --role roles/firebasehosting.admin --condition=None --format=none
g projects add-iam-policy-binding $PROJECT --member $hosting --role roles/serviceusage.serviceUsageConsumer --condition=None --format=none
g run services add-iam-policy-binding clavis-api --region $REGION --member $hosting --role roles/run.viewer --format=none

# GitHub: "release" holds the one manual approval; the deploy environments scope the cloud accounts. All of them accept
# only release tags.
reviewer=$(gh api user --jq .id)
environment() { # name, reviewers (true/false)
  if [ "$2" = true ]; then
    body=$(jq -n --argjson id "$reviewer" '{reviewers:[{type:"User",id:$id}],prevent_self_review:false,can_admins_bypass:false,deployment_branch_policy:{protected_branches:false,custom_branch_policies:true}}')
  else
    body='{"deployment_branch_policy":{"protected_branches":false,"custom_branch_policies":true}}'
  fi
  gh api -X PUT "repos/$REPO/environments/$1" --input - --silent <<<"$body"
  gh api "repos/$REPO/environments/$1/deployment-branch-policies" --jq '.branch_policies[].name' | grep -qx 'v*' ||
    gh api -X POST "repos/$REPO/environments/$1/deployment-branch-policies" -f name='v*' -f type=tag --silent
}
environment release true
environment production-api false
environment production-hosting false

# None of these is secret: they identify, they do not authorize.
gh variable set GCP_WIF_PROVIDER -R $REPO -b "projects/$NUMBER/locations/global/workloadIdentityPools/$POOL/providers/$PROVIDER"
config=$(npx -y firebase-tools@15.37.0 apps:sdkconfig WEB --project $PROJECT --non-interactive 2>/dev/null | sed -n '/{/,/}/p')
for pair in API_KEY:apiKey PROJECT_ID:projectId STORAGE_BUCKET:storageBucket MESSAGING_SENDER_ID:messagingSenderId APP_ID:appId; do
  gh variable set "VITE_FIREBASE_${pair%%:*}" -R $REPO -b "$(jq -er ".${pair##*:}" <<<"$config")"
done
gh variable set VITE_FIREBASE_AUTH_DOMAIN -R $REPO -b app.clavis.mx
echo Done
