# Releases

Un tag en un commit de `main` despliega a producción con GitHub Actions (`.github/workflows/release.yml`):

| Tag | Despliega | Ejemplo |
| --- | --- | --- |
| `vX.Y.Z` | El API, después la app y la landing, y publica el release en GitHub | `v1.0.0` |
| `vX.Y.Z-api` | Solo el API (Cloud Run `clavis-api`) | `v1.0.1-api` |
| `vX.Y.Z-app` | Solo la app (app.clavis.mx) | `v1.0.1-app` |
| `vX.Y.Z-landing` | Solo la landing (clavis.mx) | `v1.0.1-landing` |

```sh
git switch main && git pull
git tag -a v1.0.0 -m "Clavis v1.0.0" && git push origin v1.0.0
```

Después aprueba el despliegue en la pestaña Actions (ambiente `release`). Es la única aprobación: lo demás corre solo.

## Qué hace

1. **Revisa el tag:** que tenga el formato correcto y que el commit esté en `main`.
2. **Prueba y compila, sin credenciales:**
   - el API corre sus pruebas contra el emulador de Firestore y construye la imagen;
   - la app y la landing se compilan.
3. **Espera la aprobación.**
4. **API:**
   - sube la imagen etiquetada con el commit y la versión;
   - la despliega sin tráfico y la verifica con `scripts/smoke-api.sh`;
   - le pasa el tráfico y la verifica otra vez;
   - si algo falla, regresa a la revisión anterior.
5. **App y landing:** se despliegan cuando el API ya está en vivo, para que la app nunca llame a algo que no existe.
   Después se comprueba que el sitio en vivo sirva exactamente lo compilado.
6. **Release en GitHub:** con un tag completo, publica el release con las notas de los PR incluidos.

Las variables de entorno y los secretos del API se quedan como están configurados en Cloud Run. Cada revisión nueva lee
la versión más reciente de los secretos de Secret Manager. Las reglas e índices de Firestore no son parte del release: se
despliegan a mano (ver [deploy.md](deploy.md)).

Para regresar a una versión anterior:

- **API:** `gcloud run services update-traffic clavis-api --to-revisions REVISION=100`.
- **App y landing:** el historial de versiones de Hosting en la consola de Firebase.

## Dónde vive cada valor

| Valor | Lugar | Por qué |
| --- | --- | --- |
| Llaves de pey, Facturapi y Resend, secreto del webhook | Secret Manager | Solo el API en ejecución los lee. GitHub nunca los ve |
| Correos del dueño y del jurado, DSN de Sentry | Variables de entorno de Cloud Run | Privados, no secretos. Los releases los conservan |
| Configuración web de Firebase, proveedor de Workload Identity | Variables de GitHub | Públicos por diseño: identifican, no autorizan |
| Credenciales de Google Cloud | En ningún lado | Workload Identity Federation emite credenciales de corta duración |

No hay secretos en GitHub.

## Seguridad

- **Quién puede pedir credenciales.** Google Cloud solo acepta un token de este repositorio y de su dueño (por id
  numérico, que no cambia al renombrar), de un push de un tag de release y desde `release.yml`.
- **Una cuenta por tarea:**

  | Cuenta | Ambiente de GitHub | Puede |
  | --- | --- | --- |
  | `gha-api` | `production-api` | Subir imágenes al repositorio `clavis` y actualizar el servicio `clavis-api` |
  | `gha-hosting` | `production-hosting` | Desplegar los sitios de Firebase Hosting |

- **Ambientes:** solo aceptan tags `v*`. El ambiente `release` pide la aprobación manual.
- **Sin credenciales en pruebas ni compilaciones.** El código de terceros (dependencias) nunca corre con permisos de
  despliegue.

## Configuración inicial (una sola vez)

`scripts/setup-github-wif.sh` crea el pool `github-release` y su proveedor, las dos cuentas de servicio con sus permisos,
los ambientes de GitHub y las variables. Necesita sesiones de `gcloud` y `gh` con permisos de dueño, y se puede correr
de nuevo sin romper nada.
