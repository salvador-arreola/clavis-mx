# Cobros CoDi con pey

Clavis usa el [API de pey](https://docs.pey.mx) (base `https://api.pey.mx`, autenticación `Authorization: Bearer`)
para generar cobros CoDi y saber cuándo se pagan. El cliente del API está en `backend/app/pey.py`.

pey solo tiene ambiente productivo, así que cada pago de prueba es dinero real; Clavis prueba con $0.01. El dinero va
por SPEI directo a la CLABE registrada, sin pasar por pey ni por Clavis.

## Llamadas que usa Clavis

| Para qué | Llamada | Notas |
| --- | --- | --- |
| Cobro con QR | `POST /codi/qr` | Monto por el saldo, concepto, `numRef` con el folio, `expiration` y `metadata` con el negocio y la factura |
| Solicitud al celular | `POST /codi/pn` | Llega a la app del banco del cliente. pey devuelve el id de la transacción al crearla |
| Consultar una transacción | `GET /transaction/{id}` | Respaldo de una solicitud al celular |
| Transacciones de un QR | `GET /transaction/codi/qr/{id}` | Respaldo de un QR; pagina con `nextToken` |
| Aviso de pago | Webhook `POST /api/webhooks/pey` | Eventos `codi.qr.payment_received` y `codi.pn.payment_received` |

## Cobro con QR

- **Vigencia.** pey crea el QR sin vencimiento por omisión (`expiration: 0`), y un QR no se puede revocar. Por eso
  Clavis le pone vigencia: 24 horas como máximo, o hasta la fecha límite de pago si llega antes, y nunca menos de
  360 segundos, que es el mínimo de pey.
- **Un QR vivo por factura.** Si la factura ya tiene uno vigente, se reutiliza.
- **Pantalla de pago pública** (`/pagar/{token}`). Muestra el QR vigente y pide uno nuevo cuando vence: hasta 20 por
  factura al día, nunca para una factura pagada o cancelada.
- **Metadatos.** Cada QR lleva el negocio y la factura en `metadata`, así un pago se puede asociar aunque falle el
  índice local.

## Solicitud al celular

- Dura 15 minutos y solo una espera respuesta a la vez. Una factura recibe como máximo 10, para no saturar el celular
  del cliente.
- pey entrega el id de la transacción al crear la solicitud, y el webhook `codi.pn.payment_received` llega con ese
  mismo id. Así se concilia sin ambigüedad.
- Una solicitud no se puede retirar. Si vence sin respuesta, se puede enviar otra.

## Conciliación

1. **Webhook.** pey firma cada aviso con [Standard Webhooks](https://www.standardwebhooks.com). El API verifica la firma
   sobre el cuerpo crudo con `PEY_WEBHOOK_SECRET` y rechaza con 400 lo que no valida. Un error interno responde 5xx
   para que pey reintente.
2. **Idempotencia.** El pago se guarda con el id de la transacción de pey, dentro de una transacción de Firestore. Un
   aviso repetido no cuenta dos veces ni genera otro complemento.
3. **Aplicación.** El monto se aplica al saldo: la factura queda parcial, pagada o pagada de más. Lo que excede el saldo
   queda "por devolver".
4. **Complemento de pago.** Se timbra al instante, en orden de pago (ver [cfdi.md](cfdi.md)).
5. **Respaldo.** Si un aviso no llega, el botón "Revisar pago" consulta pey (`GET /transaction/...`) y registra lo
   encontrado por el mismo camino idempotente. Cuenta el monto base del cobro (`amountBreakdown.base`), no la comisión
   que el pagador pudo haber pagado a su banco.

Un pago que llega a un cobro desconocido se guarda en `unmatched_payments` y no toca ninguna factura.

## Lo que pey no permite

- **Revocar un QR o una solicitud.** Por eso los QR tienen vigencia corta y una factura cancelada aparta como "por
  devolver" cualquier pago que llegue después.
- **Devolver dinero.** Una transferencia CoDi liquidada es final (términos de pey, cláusula 2.7). La devolución se hace
  por SPEI desde el banco del negocio. Clavis muestra la CLABE y el banco de origen que vienen en el webhook, el monto
  y un concepto sugerido, y registra la clave de rastreo de la transferencia con enlace al CEP de Banxico.

## En tu computadora

En local, los cobros van a un pey falso (`dev/fake_pey.py`) que firma los webhooks igual que el real. Para pagar un QR:

```sh
curl -X POST http://localhost:9000/simulate/<id del QR>              # monto completo
curl -X POST "http://localhost:9000/simulate/<id del QR>?amount=0.5" # pago parcial
```

Agrega `webhook=false` para no mandar el aviso y probar "Revisar pago". Para aceptar una solicitud al celular:

```sh
curl -X POST http://localhost:9000/simulate-push/<id de la transacción>
```

Para usar el pey real, crea un `.env` en la raíz (está en `.gitignore`) con `PEY_BASE_URL=https://api.pey.mx`,
`PEY_API_KEY` y `PEY_WEBHOOK_SECRET`, y recrea el API con `docker compose up -d api`. pey no puede llegar a localhost, así
que usa "Revisar pago". Los cobros son dinero real: usa $0.01.
