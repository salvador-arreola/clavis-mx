# Manual deployment

Frontend and Firestore rules go to Firebase (`clavis-mx`); the API goes to Cloud Run (`clavis-api`, `us-central1`).
There are two Hosting sites: `clavis-mx` (clavis.mx, the landing page, which needs neither Firebase nor the API) and
`app-clavis-mx` (app.clavis.mx, the app, which forwards `/api/**` to Cloud Run).
Run everything from the repo root, on an up-to-date `main` with a clean tree.

## Landing page only

Preview first; it does not touch the live site:

```sh
(cd frontend && npm ci && npm run build:landing)
npx firebase-tools@15.37.0 hosting:channel:deploy landing-preview --only clavis-mx --expires 2d --project clavis-mx
npx firebase-tools@15.37.0 deploy --only hosting:clavis-mx --project clavis-mx   # live
```

The sign-in and sign-up links point to `VITE_APP_URL`, set in `frontend/landing/.env.production`. If it is empty, the page
hides them.

## One-time setup

```sh
gcloud auth login
npx firebase-tools@15.37.0 login
export PROJECT=clavis-mx REGION=us-central1
export SA=clavis-api-run@$PROJECT.iam.gserviceaccount.com
```

Check that billing is on, and that Firestore is in Native mode as `(default)`:

```sh
gcloud billing projects describe $PROJECT --format='value(billingEnabled)'
gcloud firestore databases list --project $PROJECT --format='value(name,type,locationId)'
```

Enable the APIs and create a service account with only what the API needs:

```sh
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com firestore.googleapis.com identitytoolkit.googleapis.com --project $PROJECT
gcloud iam service-accounts create clavis-api-run --project $PROJECT
for role in roles/datastore.user roles/firebaseauth.admin; do
  gcloud projects add-iam-policy-binding $PROJECT --member serviceAccount:$SA --role $role --condition=None
done
```

Create the pey secrets with placeholders, so the API can start before the real values exist. The webhook placeholder
must be random: with a guessable one, anyone could sign fake payments.

```sh
printf %s placeholder | gcloud secrets create pey-api-key --data-file=- --project $PROJECT
python3 -c "import base64,secrets;print('whsec_'+base64.b64encode(secrets.token_bytes(32)).decode(),end='')" |
  gcloud secrets create pey-webhook-secret --data-file=- --project $PROJECT
for name in pey-api-key pey-webhook-secret; do
  gcloud secrets add-iam-policy-binding $name --project $PROJECT \
    --member serviceAccount:$SA --role roles/secretmanager.secretAccessor
done
```

The Facturapi test key goes in its own secret. It only stamps test documents, but it is still a credential:

```sh
printf 'facturapi-key: '; read -rs VALUE; echo
printf %s "$VALUE" | gcloud secrets create facturapi-key --data-file=- --project $PROJECT
unset VALUE
gcloud secrets add-iam-policy-binding facturapi-key --project $PROJECT \
  --member serviceAccount:$SA --role roles/secretmanager.secretAccessor
```

Customer emails need a Resend API key, from an account where the sender's domain is verified (Resend gives the DNS
records to add in Cloudflare). Create it the same way as `facturapi-key`, named `resend-api-key`, and grant the same
`secretAccessor` binding.

Payment reminders run from Cloud Scheduler, which calls the API with an OIDC token from a dedicated service account.
The API checks the token's audience and account, so set both on the service (next section) and create the job:

```sh
gcloud services enable cloudscheduler.googleapis.com --project $PROJECT
gcloud iam service-accounts create clavis-scheduler --display-name "Clavis scheduler" --project $PROJECT
JOB_SA=clavis-scheduler@$PROJECT.iam.gserviceaccount.com
JOB_URL=https://clavis-api-hwpuub7rra-uc.a.run.app/api/jobs/reminders
gcloud scheduler jobs create http clavis-reminders --project $PROJECT --location $REGION \
  --schedule "0 10 * * 1-6" --time-zone America/Mexico_City --uri $JOB_URL --http-method POST \
  --oidc-service-account-email $JOB_SA --oidc-token-audience $JOB_URL --attempt-deadline 300s
```

The job finds invoices with a collection-group query on `dueAt`, so deploy the index once:
`npx firebase-tools@15.37.0 deploy --only firestore:indexes --project $PROJECT`.

Set the real pey values later. The prompt keeps them out of the shell history, and a new revision is needed to load them:

```sh
for name in pey-api-key pey-webhook-secret; do
  printf '%s: ' $name; read -rs VALUE; echo
  printf %s "$VALUE" | gcloud secrets versions add $name --data-file=- --project $PROJECT
done
unset VALUE
```

In the Firebase console:

- Authentication: enable Email/Password and Google; add `clavis.mx` and `app.clavis.mx` as authorized domains.
- Hosting: add `app.clavis.mx` as a custom domain of the `app-clavis-mx` site. Create its records in Cloudflare as **DNS only** (grey cloud), so the
  certificate can be issued and no bot challenge blocks pey's webhooks.
- Google sign-in on our domain: in Google Cloud, APIs & Services, Credentials, add to the OAuth web client the origin
  `https://app.clavis.mx` and the redirect URI `https://app.clavis.mx/__/auth/handler`. Do this **before** building with
  `VITE_FIREBASE_AUTH_DOMAIN=app.clavis.mx`, or Google sign-in fails with `redirect_uri_mismatch`. Keep the
  `firebaseapp.com` entries for rollback.
- Project settings: copy the web app config into `frontend/.env.production` (git-ignored; see `frontend/.env.example`).

## 1. API, without traffic

Build the image in Cloud Build and tag it with the commit. Run this from a clean `main` that matches GitHub, so the tag
tells the truth:

```sh
git fetch && test -z "$(git status --porcelain)" && test "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" || echo STOP
COMMIT=$(git rev-parse HEAD)
IMAGE=$REGION-docker.pkg.dev/$PROJECT/clavis/clavis-api:$COMMIT
gcloud builds submit backend --tag $IMAGE --project $PROJECT --region $REGION \
  --gcs-source-staging-dir gs://run-sources-$PROJECT-$REGION/builds
```

Do not use `gcloud run deploy --source`: it stores images in a separate `cloud-run-source-deploy` repository, without
the commit tag.

Deploy it. `--set-env-vars` and `--set-secrets` replace the whole list: pass every variable each time. Without
`--no-traffic` the revision goes live at once.

```sh
gcloud run deploy clavis-api --image $IMAGE --project $PROJECT --region $REGION \
  --service-account $SA --max-instances 3 --memory 512Mi \
  --set-env-vars "^;^GOOGLE_CLOUD_PROJECT=$PROJECT;OWNER_EMAILS=OWNER;DEMO_EMAIL=DEMO" \
  --set-secrets PEY_API_KEY=pey-api-key:latest,PEY_WEBHOOK_SECRET=pey-webhook-secret:latest,FACTURAPI_KEY=facturapi-key:latest,RESEND_API_KEY=resend-api-key:latest \
  --update-labels commit-sha=$COMMIT --no-traffic --tag next
```

Add `;JOB_AUDIENCE=$JOB_URL;JOB_SERVICE_ACCOUNT=$JOB_SA` for the reminder job.
Add `;MAIL_FROM=Clavis <facturas@clavis.mx>` with an address on the domain verified in Resend, and
`;APP_URL=https://app.clavis.mx` for the payment links in emails (that is also the default).
Add `;SENTRY_DSN=https://...ingest.us.sentry.io/...` to report errors to Sentry (without it nothing is sent). Each
event carries the Cloud Run revision as its release; `SENTRY_TRACES_SAMPLE_RATE` (default `0.1`) sets how many requests
are traced, and `SENTRY_ENVIRONMENT` (default `production`) names the environment.

Replace `OWNER` and `DEMO` with the real emails, or leave them out: then no account can charge. To settle into a
specific account, add `;PEY_BANK_ACCOUNT_ID=...`. The service is public because its IAM invoker check is disabled; a new
service needs `--no-invoker-iam-check`, and cannot use `--no-traffic` on its first deployment.

Cloud Run pins the revision to the image digest. Test the `next` URL that the command prints:

```sh
curl https://next---<service-url>/api/health                         # {"ok":true}
curl -X POST https://next---<service-url>/api/session                 # 401
curl -X POST https://next---<service-url>/api/webhooks/pey -d '{}'    # 400
curl https://next---<service-url>/api/public/pay/does-not-exist       # 404: Firestore is reachable
```

## 2. Switch over

```sh
gcloud run services update-traffic clavis-api --to-latest --project $PROJECT --region $REGION
npx firebase-tools@15.37.0 deploy --only firestore:rules --project $PROJECT
(cd frontend && npm ci && npm run build)
npx firebase-tools@15.37.0 deploy --only hosting:app-clavis-mx --project $PROJECT
```

Publishing the rules replaces the current ones. Save a copy from the Firebase console first.

To try the app before going live, deploy it to a preview channel. It uses the production services, and the CLI adds the
preview domain to the authorized domains of Firebase Auth; remove it when the channel expires.

```sh
npx firebase-tools@15.37.0 hosting:channel:deploy app-preview --only app-clavis-mx --expires 2d --project $PROJECT
```

## 3. Verify

1. `curl https://app.clavis.mx/api/health` returns `{"ok":true}`.
2. Sign in with Google as the owner and with the judges' account. Both emails must be verified.
3. In the pey portal, point the webhook to `https://app.clavis.mx/api/webhooks/pey`.
4. Create a $0.01 invoice, pay it, and see it turn paid **without** pressing "Revisar pago".

Setting up a webhook creates its secret. If it differs from the stored one, set the real value as shown in the one-time
setup and deploy a new revision.

## Rollback

A revision needs its image: do not delete the images of revisions you may return to.

- API: `gcloud run revisions list --service clavis-api --project $PROJECT --region $REGION`, then
  `gcloud run services update-traffic clavis-api --to-revisions REVISION=100 --project $PROJECT --region $REGION`.
- Frontend: Firebase console, Hosting, release history, Roll back.
- Rules: Firebase console, Firestore, Rules, history.
