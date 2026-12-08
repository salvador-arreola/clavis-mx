# Servicios, librerías y recursos de terceros

Clavis se construyó del 29 de noviembre al 12 de diciembre de 2026 para el Hackatón México. El historial de git de este
repositorio registra el trabajo desde el primer commit. Esto es lo que Clavis usa y no escribió:

## Servicios

| Servicio | Para qué |
| --- | --- |
| [pey](https://docs.pey.mx) (Koshi, S.A. de C.V.) | Cobros CoDi: QR, solicitudes al celular y avisos de pago |
| [Facturapi](https://www.facturapi.io) | PAC: timbrado de CFDI 4.0, complementos de pago y cancelaciones (modo de pruebas) |
| [Resend](https://resend.com) | Envío de correos desde el dominio clavis.mx |
| [Google Cloud](https://cloud.google.com) | Cloud Run, Cloud Build, Artifact Registry, Secret Manager y Cloud Scheduler |
| [Firebase](https://firebase.google.com) | Hosting, Authentication y Firestore |
| [Sentry](https://sentry.io) | Reporte de errores del API |
| [Cloudflare](https://www.cloudflare.com) | DNS, proxy de los dos dominios y del API, protección contra DDoS, límite de peticiones y correo del dominio |

## Librerías del API (Python)

| Librería | Para qué |
| --- | --- |
| [FastAPI](https://fastapi.tiangolo.com) y [Uvicorn](https://www.uvicorn.org) | Servidor HTTP |
| [firebase-admin](https://github.com/firebase/firebase-admin-python) y [google-cloud-firestore](https://github.com/googleapis/python-firestore) | Autenticación y base de datos |
| [httpx](https://www.python-httpx.org) | Llamadas a pey, Facturapi y Resend |
| [requests](https://requests.readthedocs.io) | Verificación de tokens OIDC de Cloud Scheduler (con google-auth) |
| [standardwebhooks](https://github.com/standard-webhooks/standard-webhooks) | Verificación de la firma de los webhooks de pey |
| [sentry-sdk](https://github.com/getsentry/sentry-python) | Reporte de errores |
| [pytest](https://pytest.org) | Pruebas automáticas |

## Librerías del frontend

| Librería | Para qué |
| --- | --- |
| [Vue](https://vuejs.org) y [Vue Router](https://router.vuejs.org) | Interfaz y navegación |
| [Firebase JS SDK](https://github.com/firebase/firebase-js-sdk) | Autenticación y lectura en vivo de Firestore |
| [qrcode](https://github.com/soldair/node-qrcode) | Dibujar los códigos QR de CoDi |
| [Vite](https://vite.dev), [TypeScript](https://www.typescriptlang.org) y [vue-tsc](https://github.com/vuejs/language-tools) | Compilación y comprobación de tipos |

## Recursos

| Recurso | Para qué |
| --- | --- |
| [IBM Plex Sans y IBM Plex Mono](https://github.com/IBM/plex) (SIL Open Font License), vía [Fontsource](https://fontsource.org) | Tipografía de la interfaz y del logotipo |
| [Firebase Local Emulator Suite](https://firebase.google.com/docs/emulator-suite) | Desarrollo y pruebas en local |

No se usaron plantillas de interfaz, kits de componentes ni imágenes de terceros. El logotipo es propio (`assets/brand/`).

## Herramientas de IA

| Herramienta | Para qué |
| --- | --- |
| [Claude Code](https://www.anthropic.com/claude-code) | Ayuda en el desarrollo del código y la documentación |
| [ElevenLabs](https://elevenlabs.io) | Narración (voz sintética) y música del video |
| [Remotion](https://www.remotion.dev) | Edición del video |
