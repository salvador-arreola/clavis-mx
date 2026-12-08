<p align="center"><img src="assets/brand/logo/clavis-horizontal-navy.svg" alt="Clavis" width="260"></p>

<p align="center"><strong>Cada factura trae su propio cobro.</strong></p>

<p align="center"><a href="https://github.com/salvador-arreola/clavis-mx/actions/workflows/ci.yml"><img src="https://github.com/salvador-arreola/clavis-mx/actions/workflows/ci.yml/badge.svg" alt="CI"></a></p>

<p align="center">
  <a href="https://clavis.mx">Sitio</a> ·
  <a href="https://app.clavis.mx">Aplicación</a> ·
  <a href="https://www.youtube.com/watch?v=cmrgKaKUqd0">Video</a> ·
  <a href="docs/testing.md">Cómo probarlo</a> ·
  <a href="docs/architecture.md">Arquitectura</a>
</p>

Las pymes en México esperan en promedio **66 días** para cobrar sus facturas ([IDC con datos de Xepelin, julio de
2026](https://idconline.mx/finanzas/2026/07/22/dias-de-credito-extendido-y-falta-de-estrategia-financiera-asfixian-a-las-pymes-mexicanas)).
Cuando por fin llega una transferencia, alguien revisa el estado de cuenta, adivina qué factura se pagó y emite a mano
el complemento de pago que pide el SAT.

Clavis une la factura y el cobro. Cada factura electrónica (CFDI 4.0) nace con su propio cobro **CoDi** por medio de
[pey](https://docs.pey.mx). El cliente paga con el QR o con una solicitud en la app de su banco, y Clavis concilia el
pago por sí solo: lo asocia a su factura, timbra el complemento de pago, le manda el recibo al cliente y actualiza el
tablero. Nadie revisa el estado de cuenta y nadie captura referencias.

El dinero va directo de la cuenta del cliente a la del negocio por SPEI. Clavis nunca lo toca, y CoDi no cobra
comisión ([Banxico](https://www.banxico.org.mx/sistemas-de-pago/codi-cobro-digital-banco-me.html)).

Proyecto para el [Hackatón México 2026](https://hackatonmexico.com/reglas), con el API de pey.

<p align="center"><a href="https://www.youtube.com/watch?v=cmrgKaKUqd0"><img src="assets/screenshots/video.png" alt="Video de 2 minutos: un cobro CoDi real de principio a fin" width="640"></a></p>

<p align="center"><a href="https://www.youtube.com/watch?v=cmrgKaKUqd0">Ver el video (2 min)</a>: un cobro CoDi real de principio a fin, sin cortes.</p>

![Landing de Clavis](assets/screenshots/landing.png)

## Cobros reales

Clavis está en producción y cobra con dinero real. El 2 de diciembre de 2026 se pagaron tres facturas de $0.01 con el
QR de CoDi, de punta a punta: pago desde la app del banco, webhook firmado de pey, factura marcada como pagada,
complemento de pago timbrado y recibo enviado por correo.

| Hora (Ciudad de México) | Monto | Cobro | Complemento de pago | Transacción de pey |
| --- | --- | --- | --- | --- |
| 15:56 | $0.01 | QR | P-6 | `01M8WC5D8Q6GF6VB7ZMQZGVQBR` |
| 17:41 | $0.01 | QR | P-11 | `01M8WJ4V055ENKT4EJQJPRJAD1` |
| 19:52 | $0.01 | QR | P-15 | `01M8WSN2NS69YQ46ZNW5G5ZVB5` |

El 7 de diciembre se grabó en [el video](https://www.youtube.com/watch?v=cmrgKaKUqd0) un pago de $1.00 desde otro
banco: el cliente escanea el QR, Clavis marca la factura como pagada y timbra el complemento P-26, y el depósito
aparece en la cuenta del negocio con su clave de rastreo SPEI.

Las facturas y los complementos se timbran en el modo de pruebas del PAC: tienen UUID, XML y PDF, pero no validez
fiscal.

## Qué hace

- **Factura y cobro en un solo paso.** Al crear la factura se timbra el CFDI (PPD, forma de pago 99) y se genera su QR
  CoDi por el saldo. Si el SAT la rechaza, no se cobra.
- **Dos formas de cobrar.** Un QR que dura hasta 24 horas, con una pantalla de pago para compartir que renueva el
  código cuando vence, o una solicitud de pago que llega a la app del banco del cliente y dura 15 minutos.
- **Conciliación automática.** El webhook firmado de pey marca la factura como pagada, parcial o pagada de más. Si un
  aviso no llega, "Revisar pago" consulta la transacción en pey.
- **Complemento de pago en segundos.** Cada pago genera su complemento (REP), en orden de parcialidades y sin duplicarse
  aunque el aviso se repita.
- **Cobranza que corre sola.** Fecha límite de pago y estado "Vencida". Un recordatorio por correo un día antes de
  vencer, y correo más una nueva solicitud al celular a los 1, 3 y 7 días de vencida.
- **Correos del negocio.** La factura con su PDF, su XML y un botón para pagar; un recibo por cada pago; y el aviso de
  cancelación con su acuse.
- **Cancelación y devoluciones.** Se cancela ante el SAT una factura sin pagos. Un pago que llega después de cancelar,
  o el excedente de un pago de más, queda "por devolver" con la CLABE de origen, y se registra la clave de rastreo de
  la transferencia SPEI de regreso.
- **Tablero de cobranza.** Por cobrar, vencido, cobrado hoy, recibido, tiempo promedio de cobro y lo que hay que
  devolver, con filtros por estado y cambios en vivo.
- **Sandbox abierto.** Cualquiera crea una cuenta y prueba todo con pagos simulados, sin mover dinero.

![Tablero de cobranza con la cuenta de demostración](assets/screenshots/dashboard.png)

<table>
<tr>
<td width="34%"><img src="assets/screenshots/invoice-charge.png" alt="Detalle de una factura: QR de cobro y acciones"></td>
<td width="34%"><img src="assets/screenshots/invoice-payments.png" alt="Detalle de una factura pagada de más: pagos, complementos y devolución"></td>
<td width="32%"><img src="assets/screenshots/payment-page.png" alt="Pantalla de pago que ve el cliente"><br><img src="assets/screenshots/payment-received.png" alt="Pago recibido"></td>
</tr>
<tr>
<td>El cobro de una factura</td>
<td>Pagos, complementos y una devolución pendiente</td>
<td>Lo que ve quien paga</td>
</tr>
</table>

Las capturas del detalle y de la pantalla de pago son del sandbox, con pagos simulados.

## Cómo usa CoDi y pey

```mermaid
sequenceDiagram
    autonumber
    participant N as Negocio
    participant C as Clavis
    participant F as Facturapi (PAC)
    participant P as pey
    participant B as Banco del cliente
    N->>C: Crea la factura
    C->>F: Timbra el CFDI
    C->>P: POST /codi/qr (o /codi/pn al celular)
    P-->>C: QR o transacción
    C-->>N: Factura con su cobro
    B->>P: El cliente paga desde su app (SPEI)
    P->>C: Webhook firmado codi.*.payment_received
    C->>C: Concilia: pagada, parcial o de más
    C->>F: Timbra el complemento de pago
    C-->>B: Recibo por correo al cliente
```

| Uso | Llamada a pey |
| --- | --- |
| Cobro con QR | `POST /codi/qr`, con vigencia de hasta 24 horas y metadatos de la factura |
| Solicitud al celular | `POST /codi/pn`, de 15 minutos |
| Aviso de pago | Webhooks `codi.qr.payment_received` y `codi.pn.payment_received`, con firma Standard Webhooks |
| Respaldo si no llega el aviso | `GET /transaction/{id}` y `GET /transaction/codi/qr/{id}` |

Los detalles (vigencias, montos con comisión del pagador, idempotencia y lo que pey no permite) están en
[docs/pey.md](docs/pey.md). La facturación electrónica está en [docs/cfdi.md](docs/cfdi.md).

## Pruébalo

- **Sitio:** [clavis.mx](https://clavis.mx). La factura de ejemplo simula un pago en vivo.
- **Sandbox:** crea una cuenta en [app.clavis.mx](https://app.clavis.mx/login?modo=registro). Entras a un espacio de
  prueba propio, donde las facturas se timbran en modo de pruebas y los pagos se simulan con un botón.
- **Cuenta de demostración:** el jurado recibe en la entrega una cuenta con cobros reales de hasta $1.00.

El recorrido paso a paso está en [docs/testing.md](docs/testing.md).

## Seguridad y reglas del dinero

- **Una factura solo se marca como pagada con un pago confirmado por pey:** un webhook con firma válida o una consulta
  directa a su API. La pantalla de pago y el QR no prueban nada.
- **Cada aviso cuenta una sola vez.** Los pagos se identifican por la transacción de pey, así que un webhook repetido
  no duplica el pago ni el complemento.
- **Lo simulado y lo real nunca se mezclan.** Los pagos simulados solo existen en el sandbox, se etiquetan como
  simulación y el servidor rechaza cualquier mezcla.
- **Cada cuenta ve solo su negocio.** El servidor asigna el negocio según el correo verificado, y las reglas de
  Firestore lo hacen cumplir en el navegador.
- **Protección contra abuso.** Cloudflare está delante de los dos dominios y del API, con un límite de 100 peticiones
  cada 10 segundos.
- **Topes.** La cuenta de demostración cobra hasta $1.00 por factura y 30 cobros al día. La pantalla de pago pública
  genera hasta 20 QR por factura al día. Hay un máximo de 10 solicitudes al celular por factura.
- **Consentimiento de quien paga.** Para usar el celular o el correo del cliente, el negocio confirma que lo aceptó, y el
  servidor guarda quién y cuándo (términos de pey, cláusula 9.2).
- **Correos solo a quien corresponde.** El sandbox solo puede escribir a su propio correo verificado. La cuenta de
  demostración escribe a cualquier correo, hasta 30 al día.
- **Secretos fuera del código.** Las llaves viven en Secret Manager. El API rechaza llaves de producción de Facturapi y
  el reporte de errores (Sentry) excluye datos de clientes.

Más detalle en [docs/security.md](docs/security.md).

## Arquitectura

```mermaid
flowchart LR
    subgraph Navegador
      L[Landing<br>clavis.mx]
      A[App Vue<br>app.clavis.mx]
    end
    L & A --> CF[Cloudflare<br>proxy y límite de peticiones]
    CF --> HO[Firebase Hosting]
    CF -- /api --> API[API FastAPI<br>Cloud Run]
    A -- Firebase Auth --> AU[(Firebase Auth)]
    A -- lectura en vivo --> FS[(Firestore)]
    API --> FS
    API --> PEY[pey<br>CoDi]
    API --> FAC[Facturapi<br>CFDI]
    API --> RS[Resend<br>correo]
    PEY -- webhooks firmados --> CF
    SCH[Cloud Scheduler] -- OIDC --> API
```

Cloudflare recibe todo el tráfico de clavis.mx y app.clavis.mx, incluido el API, y limita a 100 peticiones cada 10
segundos (después responde 429) para frenar ataques de denegación de servicio. Detrás están FastAPI en Cloud Run, Vue 3 con Vite y TypeScript en Firebase Hosting, Firestore y Firebase Auth. Los estados de una
factura, el modelo de datos y las decisiones de diseño están en [docs/architecture.md](docs/architecture.md).

## Limitaciones conocidas

- **Timbrado en pruebas.** Las facturas no tienen validez fiscal, y pasar a producción requiere el CSD de cada negocio
  y la suscripción del PAC.
- **Un solo negocio.** Hoy todos los cobros caen en una sola CLABE. Abrirlo a muchos negocios está planeado (ver "Lo
  que sigue").
- **Un QR no se puede revocar.** pey no lo permite. Por eso el QR dura 24 horas como máximo, y un pago que llega
  después de cancelar queda por devolver.
- **pey no devuelve dinero.** Las devoluciones se hacen por SPEI desde el banco del negocio y Clavis solo las registra.
- **Pendiente de probar con dinero real:** una solicitud al celular pagada y una devolución.

## Lo que sigue

Clavis ya funciona de punta a punta con dinero real para un negocio. El siguiente paso es abrirlo a muchos. Cada
negocio sube su sello digital y su CLABE, y en menos de una semana factura con validez fiscal y cobra directo a su
cuenta:

1. **Un emisor por negocio en el PAC.** Facturapi permite varios RFC en una sola cuenta: se crea la organización, se
   sube el CSD y el negocio firma la carta manifiesto.
2. **Una cuenta de cobro por negocio en pey.** `POST /bank-account` registra la CLABE del negocio ante Banxico, y cada
   cobro lleva su `bankAccountId`. Los términos de pey permiten este modelo de plataforma, siempre que cada negocio
   cobre en cuentas propias.
3. **Precio por negocio**, con los timbres incluidos.

## Evidencia

| Qué | Resultado |
| --- | --- |
| Pruebas del API | 194 pruebas con el emulador de Firestore, con fakes de pey, Facturapi y Resend |
| Cobros reales | 3 pagos de $0.01 por QR, con webhook, complemento de pago y recibo por correo |
| Video | [Un pago de $1.00 de punta a punta](https://www.youtube.com/watch?v=cmrgKaKUqd0), desde otro banco, sin cortes |
| Producción | API en Cloud Run, app y landing en Firebase Hosting, recordatorios con Cloud Scheduler |
| Correos | Factura, recibo de pago y aviso de cancelación recibidos desde facturas@clavis.mx |

## Documentación

| Documento | Contenido |
| --- | --- |
| [docs/testing.md](docs/testing.md) | Cómo probar Clavis, en línea y en tu computadora |
| [docs/architecture.md](docs/architecture.md) | Componentes, estados de una factura, modelo de datos y decisiones |
| [docs/pey.md](docs/pey.md) | Cobros CoDi con pey: QR, solicitudes al celular, webhooks y respaldo |
| [docs/cfdi.md](docs/cfdi.md) | Facturas, complementos de pago, cancelación, correos y recordatorios |
| [docs/security.md](docs/security.md) | Acceso, reglas del dinero, secretos y datos personales |
| [docs/release.md](docs/release.md) | Releases con tags: GitHub Actions y Workload Identity, sin llaves |
| [docs/deploy.md](docs/deploy.md) | Configuración inicial y despliegue manual en Google Cloud y Firebase |
| [docs/third-party.md](docs/third-party.md) | Servicios, librerías y recursos de terceros |
| [assets/brand/](assets/brand/README.md) | Logotipo y guía de uso |

## Correr en local

Requiere Docker y Node 22 o posterior. No usa credenciales ni toca producción.

```sh
docker compose up --build -d --wait emulators api pey && docker compose run --rm seed
cd frontend && npm install && npm run dev
```

Abre http://localhost:5173. La contraseña de todas las cuentas es `clavis1234`; los detalles están en
[docs/testing.md](docs/testing.md#en-tu-computadora).

## Componentes previos y de terceros

**Previos al hackatón.** Antes del hackatón existía un proyecto propio con el nombre Clavis. De él se reutilizaron la
arquitectura (sitio y app en Firebase Hosting, API en Cloud Run, inicio de sesión con Google), el nombre, el dominio
clavis.mx y el proyecto de Google Cloud. No se reutilizó código: todo el código de este repositorio se escribió
durante el hackatón.

**Servicios de terceros.**

| Servicio | Para qué |
| --- | --- |
| [pey](https://docs.pey.mx) | Cobros CoDi (QR y solicitudes al celular) y webhooks de pago |
| [Facturapi](https://www.facturapi.io) | PAC: timbrado de facturas, complementos de pago y cancelaciones, en modo de pruebas |
| [Resend](https://resend.com) | Envío de correos desde facturas@clavis.mx |
| Firebase | Authentication, Firestore y Hosting |
| Google Cloud | Cloud Run, Cloud Scheduler, Artifact Registry y Secret Manager |
| Cloudflare | DNS, proxy y límite de peticiones |
| Sentry | Reporte de errores del API |
| GitHub Actions | Pruebas, escaneo de secretos y despliegues |

**Librerías de código abierto.** En el API: FastAPI, Uvicorn, firebase-admin, google-cloud-firestore, HTTPX, Requests,
standardwebhooks y sentry-sdk. En el frontend: Vue, Vue Router, el SDK de Firebase, qrcode, Vite y TypeScript. La
tipografía es IBM Plex Sans y Mono (SIL Open Font License). Las versiones exactas están en
[backend/constraints.txt](backend/constraints.txt) y [frontend/package-lock.json](frontend/package-lock.json).

**Herramientas de IA.** El código se desarrolló con ayuda de Claude Code. En el video, la narración (voz sintética) y la
música se generaron con ElevenLabs, y la edición se hizo con Remotion.

## Equipo

| Nombre | GitHub |
| --- | --- |
| Jesus Salvador Arreola Rojas | [salvador-arreola](https://github.com/salvador-arreola) |

Aviso de privacidad: [clavis.mx/privacidad](https://clavis.mx/privacidad).

## Derechos

© 2026 Jesus Salvador Arreola Rojas. Todos los derechos reservados. El código se publica para la evaluación del
Hackatón México 2026; no se otorga licencia para usarlo, copiarlo, modificarlo ni distribuirlo. "Clavis" y su logotipo
son marcas de su titular.
