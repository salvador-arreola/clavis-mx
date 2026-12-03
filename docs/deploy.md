# Despliegue manual

El camino normal a producción es un tag de release (ver [release.md](release.md)). Esta guía cubre la configuración
inicial del proyecto y el despliegue a mano, que sigue sirviendo para las reglas de Firestore o si GitHub Actions no está
disponible.

El frontend y las reglas de Firestore van a Firebase (`clavis-mx`), y el API a Cloud Run (`clavis-api`, `us-central1`).
Hay dos sitios de Hosting:

- `clavis-mx` (clavis.mx): la landing, que no necesita Firebase Auth ni el API.
- `app-clavis-mx` (app.clavis.mx): la app, que reenvía `/api/**` a Cloud Run.

Todo se corre desde la raíz del repo, en un `main` actualizado y sin cambios pendientes.

## Solo la landing

Primero una vista previa, que no toca el sitio en vivo:

```sh
(cd frontend && npm ci && npm run build:landing)
npx firebase-tools@15.37.0 hosting:channel:deploy landing-preview --only clavis-mx --expires 2d --project clavis-mx
npx firebase-tools@15.37.0 deploy --only hosting:clavis-mx --project clavis-mx   # en vivo
```

Los enlaces para entrar y crear cuenta apuntan a `VITE_APP_URL`, definido en `frontend/landing/.env.production`. Si está
vacío, la página los oculta.

## Configuración inicial (una sola vez)

```sh
gcloud auth login
npx firebase-tools@15.37.0 login
export PROJECT=clavis-mx REGION=us-central1
export SA=clavis-api-run@$PROJECT.iam.gserviceaccount.com
```

Revisa que la facturación esté activa y que Firestore esté en modo nativo como `(default)`:

```sh
gcloud billing projects describe $PROJECT --format='value(billingEnabled)'
gcloud firestore databases list --project $PROJECT --format='value(name,type,locationId)'
```

Habilita las APIs y crea una cuenta de servicio con solo lo que el API necesita:

```sh
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com firestore.googleapis.com identitytoolkit.googleapis.com --project $PROJECT
gcloud iam service-accounts create clavis-api-run --project $PROJECT
for role in roles/datastore.user roles/firebaseauth.admin; do
  gcloud projects add-iam-policy-binding $PROJECT --member serviceAccount:$SA --role $role --condition=None
done
```

Crea los secretos de pey con valores provisionales, para que el API pueda arrancar antes de tener los reales. El del
webhook debe ser aleatorio: con uno adivinable, cualquiera podría firmar pagos falsos.

```sh
printf %s placeholder | gcloud secrets create pey-api-key --data-file=- --project $PROJECT
python3 -c "import base64,secrets;print('whsec_'+base64.b64encode(secrets.token_bytes(32)).decode(),end='')" |
  gcloud secrets create pey-webhook-secret --data-file=- --project $PROJECT
for name in pey-api-key pey-webhook-secret; do
  gcloud secrets add-iam-policy-binding $name --project $PROJECT \
    --member serviceAccount:$SA --role roles/secretmanager.secretAccessor
done
```

La llave de pruebas de Facturapi va en su propio secreto. Solo timbra documentos de prueba, pero sigue siendo una
credencial:

```sh
printf 'facturapi-key: '; read -rs VALUE; echo
printf %s "$VALUE" | gcloud secrets create facturapi-key --data-file=- --project $PROJECT
unset VALUE
gcloud secrets add-iam-policy-binding facturapi-key --project $PROJECT \
  --member serviceAccount:$SA --role roles/secretmanager.secretAccessor
```

Los correos a clientes necesitan una llave del API de Resend, de una cuenta con el dominio del remitente verificado
(Resend da los registros DNS para Cloudflare). Créala igual que `facturapi-key`, con el nombre `resend-api-key` y el
mismo permiso `secretAccessor`.

Los recordatorios corren desde Cloud Scheduler, que llama al API con un token OIDC de una cuenta de servicio dedicada.
El API revisa la audiencia y la cuenta del token, así que defínelas en el servicio (siguiente sección) y crea la tarea:

```sh
gcloud services enable cloudscheduler.googleapis.com --project $PROJECT
gcloud iam service-accounts create clavis-scheduler --display-name "Clavis scheduler" --project $PROJECT
JOB_SA=clavis-scheduler@$PROJECT.iam.gserviceaccount.com
JOB_URL=https://clavis-api-hwpuub7rra-uc.a.run.app/api/jobs/reminders
gcloud scheduler jobs create http clavis-reminders --project $PROJECT --location $REGION \
  --schedule "0 10 * * 1-6" --time-zone America/Mexico_City --uri $JOB_URL --http-method POST \
  --oidc-service-account-email $JOB_SA --oidc-token-audience $JOB_URL --attempt-deadline 300s
```

La tarea busca facturas con una consulta de grupo de colecciones sobre `dueAt`, así que despliega el índice una vez:
`npx firebase-tools@15.37.0 deploy --only firestore:indexes --project $PROJECT`.

Los valores reales de pey se cargan después. El prompt los deja fuera del historial del shell, y hace falta una revisión
nueva para que el API los lea:

```sh
for name in pey-api-key pey-webhook-secret; do
  printf '%s: ' $name; read -rs VALUE; echo
  printf %s "$VALUE" | gcloud secrets versions add $name --data-file=- --project $PROJECT
done
unset VALUE
```

En la consola de Firebase:

- **Authentication:** habilita correo y contraseña y Google; agrega `clavis.mx` y `app.clavis.mx` como dominios
  autorizados.
- **Hosting:** agrega `app.clavis.mx` como dominio del sitio `app-clavis-mx`. Crea sus registros en Cloudflare como
  **solo DNS** (nube gris) mientras Firebase emite el certificado.
- **Cloudflare:** después activa el proxy (nube naranja) en clavis.mx y app.clavis.mx, con una regla de límite de 100
  peticiones cada 10 segundos (responde 429). No actives retos de bots en `/api/webhooks/pey`: pey no puede resolverlos
  y los avisos de pago se perderían.
- **Google en nuestro dominio:** en Google Cloud, APIs y servicios, Credenciales, agrega al cliente web de OAuth el origen
  `https://app.clavis.mx` y la URI de redirección `https://app.clavis.mx/__/auth/handler`. Hazlo **antes** de compilar con
  `VITE_FIREBASE_AUTH_DOMAIN=app.clavis.mx`, o el acceso con Google falla con `redirect_uri_mismatch`. Conserva las
  entradas de `firebaseapp.com` por si hay que regresar.
- **Configuración del proyecto:** copia la configuración de la app web a `frontend/.env.production` (fuera de git; ver
  `frontend/.env.example`).

## 1. API, sin tráfico

Construye la imagen en Cloud Build y etiquétala con el commit. Córrelo desde un `main` limpio e igual al de GitHub, para
que la etiqueta diga la verdad:

```sh
git fetch && test -z "$(git status --porcelain)" && test "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" || echo STOP
COMMIT=$(git rev-parse HEAD)
IMAGE=$REGION-docker.pkg.dev/$PROJECT/clavis/clavis-api:$COMMIT
gcloud builds submit backend --tag $IMAGE --project $PROJECT --region $REGION \
  --gcs-source-staging-dir gs://run-sources-$PROJECT-$REGION/builds
```

No uses `gcloud run deploy --source`: guarda las imágenes en otro repositorio (`cloud-run-source-deploy`) y sin la
etiqueta del commit.

Despliégala. `--set-env-vars` y `--set-secrets` reemplazan la lista completa: pasa todas las variables cada vez. Sin
`--no-traffic`, la revisión entra en vivo de inmediato.

```sh
gcloud run deploy clavis-api --image $IMAGE --project $PROJECT --region $REGION \
  --service-account $SA --max-instances 3 --memory 512Mi \
  --set-env-vars "^;^GOOGLE_CLOUD_PROJECT=$PROJECT;OWNER_EMAILS=OWNER;DEMO_EMAIL=DEMO" \
  --set-secrets PEY_API_KEY=pey-api-key:latest,PEY_WEBHOOK_SECRET=pey-webhook-secret:latest,FACTURAPI_KEY=facturapi-key:latest,RESEND_API_KEY=resend-api-key:latest \
  --update-labels commit-sha=$COMMIT --no-traffic --tag next
```

Variables opcionales:

- `;JOB_AUDIENCE=$JOB_URL;JOB_SERVICE_ACCOUNT=$JOB_SA` para la tarea de recordatorios.
- `;MAIL_FROM=Clavis <facturas@clavis.mx>`, con una dirección del dominio verificado en Resend.
- `;APP_URL=https://app.clavis.mx` para los enlaces de pago en los correos (también es el valor por omisión).
- `;SENTRY_DSN=https://...ingest.us.sentry.io/...` para reportar errores a Sentry (sin ella no se envía nada).
  - Cada evento lleva la revisión de Cloud Run como versión.
  - `SENTRY_TRACES_SAMPLE_RATE` (por omisión `0.1`) define cuántas peticiones se trazan.
  - `SENTRY_ENVIRONMENT` (por omisión `production`) nombra el ambiente.
- `;PEY_BANK_ACCOUNT_ID=...` para liquidar en una cuenta específica.

Sobre `OWNER` y `DEMO`:

- Reemplázalos con los correos reales, u omítelos; sin ellos, ninguna cuenta puede cobrar.
- El servicio es público porque tiene desactivada la revisión de invocador de IAM.
- Un servicio nuevo necesita `--no-invoker-iam-check` y no puede usar `--no-traffic` en su primer despliegue.

Cloud Run fija la revisión al digest de la imagen. Prueba la URL `next` que imprime el comando:

```sh
curl https://next---<url-del-servicio>/api/health                         # {"ok":true}
curl -X POST https://next---<url-del-servicio>/api/session                 # 401
curl -X POST https://next---<url-del-servicio>/api/webhooks/pey -d '{}'    # 400
curl https://next---<url-del-servicio>/api/public/pay/does-not-exist       # 404: Firestore responde
```

## 2. Cambio a la versión nueva

```sh
gcloud run services update-traffic clavis-api --to-latest --project $PROJECT --region $REGION
npx firebase-tools@15.37.0 deploy --only firestore:rules --project $PROJECT
(cd frontend && npm ci && npm run build)
npx firebase-tools@15.37.0 deploy --only hosting:app-clavis-mx --project $PROJECT
```

Publicar las reglas reemplaza las actuales. Guarda antes una copia desde la consola de Firebase.

Para probar la app antes de que entre en vivo, despliégala a un canal de vista previa. Usa los servicios de producción, y
la CLI agrega el dominio de la vista previa a los dominios autorizados de Firebase Auth; quítalo cuando el canal venza.

```sh
npx firebase-tools@15.37.0 hosting:channel:deploy app-preview --only app-clavis-mx --expires 2d --project $PROJECT
```

## 3. Verificación

1. `curl https://app.clavis.mx/api/health` responde `{"ok":true}`.
2. Entra con Google como dueño y con la cuenta del jurado. Ambos correos deben estar verificados.
3. En el portal de pey, apunta el webhook a `https://app.clavis.mx/api/webhooks/pey`.
4. Crea una factura de $0.01, págala y revisa que pase a pagada **sin** presionar "Revisar pago".

Configurar un webhook crea su secreto. Si no coincide con el guardado, carga el valor real como en la configuración
inicial y despliega una revisión nueva.

## Regresar a la versión anterior

Una revisión necesita su imagen: no borres las imágenes de revisiones a las que podrías regresar.

- **API:** `gcloud run revisions list --service clavis-api --project $PROJECT --region $REGION`, y después
  `gcloud run services update-traffic clavis-api --to-revisions REVISION=100 --project $PROJECT --region $REGION`.
- **Frontend:** consola de Firebase, Hosting, historial de versiones, Revertir.
- **Reglas:** consola de Firebase, Firestore, Reglas, historial.
