# Arquitectura

## Componentes

```mermaid
flowchart LR
    subgraph Navegador
      L[Landing<br>clavis.mx]
      A[App Vue<br>app.clavis.mx]
      PG[Pantalla de pago<br>/pagar/token]
    end
    L & A & PG --> CF[Cloudflare<br>proxy, DDoS y límite de peticiones]
    CF --> HO[Firebase Hosting]
    CF -- /api --> API[API FastAPI<br>Cloud Run]
    A -- Firebase Auth --> AU[(Firebase Auth)]
    A -- lectura en vivo --> FS[(Firestore)]
    API --> FS
    API --> PEY[pey<br>CoDi]
    API --> FAC[Facturapi<br>CFDI]
    API --> RS[Resend<br>correo]
    API -. errores .-> SEN[Sentry]
    PEY -- webhooks firmados --> CF
    SCH[Cloud Scheduler] -- OIDC --> API
```

| Pieza | Tecnología | Papel |
| --- | --- | --- |
| Borde | Cloudflare | DNS y proxy de clavis.mx y app.clavis.mx, incluido el API: protección contra DDoS y límite de 100 peticiones cada 10 segundos (después responde 429) |
| Landing | Vue 3 + Vite, Firebase Hosting (`clavis-mx`) | Presentación, demostración de un pago y aviso de privacidad |
| App | Vue 3 + Vite + TypeScript, Firebase Hosting (`app-clavis-mx`) | Tablero, facturas, cobros y pantalla de pago pública |
| API | FastAPI en Cloud Run (`clavis-api`) | Toda escritura: facturas, cobros, webhooks, correos y tareas programadas |
| Datos | Firestore | Fuente de verdad. El navegador solo lee, y solo su negocio |
| Identidad | Firebase Auth (correo y Google) | El API asigna el negocio y el rol según el correo verificado |
| Cobros | [pey](https://docs.pey.mx) | QR y solicitudes CoDi, avisos de pago |
| Facturación | [Facturapi](https://www.facturapi.io) (PAC) | CFDI 4.0, complementos de pago y cancelaciones, en modo de pruebas |
| Correo | [Resend](https://resend.com), dominio clavis.mx | Facturas, recibos, avisos de cancelación y recordatorios |
| Tareas | Cloud Scheduler | Recordatorios de lunes a sábado a las 10:00 |
| Errores | Sentry | Reporte de errores del API, sin datos de clientes |

Toda petición a clavis.mx y app.clavis.mx pasa primero por Cloudflare, incluidas las del API y los webhooks de pey.
Después, Hosting reenvía `app.clavis.mx/api/**` al servicio de Cloud Run, así que la app y el API comparten origen.

## Roles y negocios

Cada cuenta pertenece a un negocio (`businesses/{bid}`), asignado en el servidor al iniciar sesión:

| Rol | Quién | Negocio | Cobros |
| --- | --- | --- | --- |
| `owner` | Correos en `OWNER_EMAILS` | El negocio real | Dinero real, sin topes de demostración |
| `demo` | El correo en `DEMO_EMAIL` (jurado) | `demo` | Dinero real, hasta $1.00 por factura y 30 cobros al día; correos a cualquier dirección, hasta 30 al día |
| `sandbox` | Cualquier cuenta nueva | Uno propio por cuenta | Simulados: no se mueve dinero |

Solo un correo verificado puede obtener los roles `owner` o `demo`. El rol y el negocio viajan en los claims del token,
y las reglas de Firestore (`firestore.rules`) solo dejan leer el negocio propio. El navegador nunca escribe.

## Estados de una factura

```mermaid
stateDiagram-v2
    [*] --> Por_cobrar: se timbra y se crea su cobro
    Por_cobrar --> Parcial: llega un pago menor al saldo
    Parcial --> Parcial: otro pago parcial
    Por_cobrar --> Pagada: pago por el saldo
    Parcial --> Pagada: pago por el resto
    Pagada --> Pagada_de_mas: llega otro pago
    Por_cobrar --> Pagada_de_mas: pago mayor al saldo
    Pagada_de_mas --> Pagada: se registra la devolución del excedente
    Por_cobrar --> Cancelada: se cancela ante el SAT (sin pagos)
    Cancelada --> Cancelada: un pago tardío queda por devolver
    Pagada --> [*]
```

"Vencida" no es un estado guardado: es una factura con saldo cuya fecha límite ya pasó en la Ciudad de México.

## Datos

```
businesses/{bid}
  invoices/{id}        factura: cliente, montos, estado, cfdi, cobro activo, correos, recordatorios
  payments/{txId}      pago, con el id de la transacción de pey: monto aplicado, complemento, devolución
  charges/{id}         cobros creados (QR y solicitudes al celular)
  meta/counters        folio consecutivo
pay_links/{token}      enlace público de pago → negocio y factura (el navegador no lo lee)
charge_index/{id}      cobro de pey → negocio y factura, para conciliar el webhook
unmatched_payments/{id} pagos que no corresponden a ningún cobro
```

Usar la transacción de pey como id del pago hace que un aviso repetido sea un no-op dentro de una transacción de
Firestore.

## Decisiones

| Decisión | Por qué |
| --- | --- |
| Timbrar antes de guardar la factura | Una factura que el SAT rechaza nunca se cobra |
| Un QR dura 24 horas como máximo, o hasta la fecha límite si es antes | pey no permite revocar un QR. Por omisión no vence, y uno cancelado seguiría siendo pagable. La pantalla de pago pide uno nuevo cuando vence |
| Un pago después de cancelar queda "por devolver" | El QR no se puede revocar y pey no devuelve dinero: se aparta, sin complemento, con la CLABE de origen para la transferencia de regreso |
| Solo el excedente de un pago de más se devuelve | El complemento cubre lo que salda la factura; lo demás no entra en ningún complemento |
| Respaldo por consulta ("Revisar pago") | Si un webhook no llega, se consulta la transacción en pey con el monto base, sin la comisión del pagador |
| Recordatorios reclamados en una transacción | Cada paso se envía una sola vez aunque la tarea se repita |
| Sentry sin datos de clientes | Las facturas llevan RFC, correos y montos. Se excluyen cuerpos de peticiones, variables locales y datos de usuario |
| Facturapi como PAC | API completa (factura, complemento y cancelación), modo de pruebas gratis y pago por uso. La comparación con otros PAC está en el plan del proyecto |
