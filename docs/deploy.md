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

Without `VITE_APP_URL` the page shows no sign-in or sign-up links. Once the app is live, put
`VITE_APP_URL=https://app.clavis.mx` in `frontend/landing/.env.production` and deploy the landing again.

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
NUMBER=$(gcloud projects describe $PROJECT --format='value(projectNumber)')
gcloud projects add-iam-policy-binding $PROJECT --condition=None \
  --member serviceAccount:$NUMBER-compute@developer.gserviceaccount.com --role roles/run.builder
```

Store the pey secrets. The prompt keeps them out of the shell history:

```sh
for name in pey-api-key pey-webhook-secret; do
  printf '%s: ' $name; read -rs VALUE; echo
  printf %s "$VALUE" | gcloud secrets create $name --data-file=- --project $PROJECT
  gcloud secrets add-iam-policy-binding $name --project $PROJECT \
    --member serviceAccount:$SA --role roles/secretmanager.secretAccessor
done
unset VALUE
```

In the Firebase console:

- Authentication: enable Email/Password and Google; add `clavis.mx` and `app.clavis.mx` as authorized domains.
- Hosting: add `app.clavis.mx` as a custom domain of the `app-clavis-mx` site. Create its records in Cloudflare as **DNS only** (grey cloud), so the
  certificate can be issued and no bot challenge blocks pey's webhooks.
- Project settings: copy the web app config into `frontend/.env.production` (git-ignored; see `frontend/.env.example`).

## 1. API, without traffic

`--set-env-vars` and `--set-secrets` replace the whole list: pass every variable each time.

```sh
gcloud run deploy clavis-api --source backend --project $PROJECT --region $REGION \
  --service-account $SA --allow-unauthenticated --max-instances 3 --memory 512Mi \
  --set-env-vars "^;^GOOGLE_CLOUD_PROJECT=$PROJECT;OWNER_EMAILS=OWNER;DEMO_EMAIL=DEMO" \
  --set-secrets PEY_API_KEY=pey-api-key:latest,PEY_WEBHOOK_SECRET=pey-webhook-secret:latest \
  --no-traffic --tag next
```

Replace `OWNER` and `DEMO` with the real emails. To settle into a specific account, add `;PEY_BANK_ACCOUNT_ID=...`.
`--no-traffic` fails if the service does not exist yet: drop it on the first deployment.

Test the `next` URL that the command prints:

```sh
curl https://next---<service-url>/api/health                      # {"ok":true}
curl -X POST https://next---<service-url>/api/session              # 401
curl -X POST https://next---<service-url>/api/webhooks/pey -d '{}' # 400
```

## 2. Switch over

```sh
gcloud run services update-traffic clavis-api --to-latest --project $PROJECT --region $REGION
npx firebase-tools@15.37.0 deploy --only firestore:rules --project $PROJECT
(cd frontend && npm ci && npm run build)
npx firebase-tools@15.37.0 deploy --only hosting:app-clavis-mx --project $PROJECT
```

Publishing the rules replaces the current ones. Save a copy from the Firebase console first.

## 3. Verify

1. `curl https://app.clavis.mx/api/health` returns `{"ok":true}`.
2. Sign in with Google as the owner and with the judges' account. Both emails must be verified.
3. In the pey portal, point the webhook to `https://app.clavis.mx/api/webhooks/pey`.
4. Create a $0.01 invoice, pay it, and see it turn paid **without** pressing "Revisar pago".

Setting up a webhook creates its secret. If it differs from the stored one, add a version and redeploy:

```sh
printf 'pey-webhook-secret: '; read -rs VALUE; echo
printf %s "$VALUE" | gcloud secrets versions add pey-webhook-secret --data-file=- --project $PROJECT; unset VALUE
```

## Rollback

- API: `gcloud run revisions list --service clavis-api --project $PROJECT --region $REGION`, then
  `gcloud run services update-traffic clavis-api --to-revisions REVISION=100 --project $PROJECT --region $REGION`.
- Frontend: Firebase console, Hosting, release history, Roll back.
- Rules: Firebase console, Firestore, Rules, history.
