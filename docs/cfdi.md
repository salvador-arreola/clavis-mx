# Facturas, complementos de pago y cobranza

## Facturación electrónica (CFDI 4.0)

Clavis timbra con [Facturapi](https://www.facturapi.io) como PAC, en **modo de pruebas**: cada documento tiene UUID, XML
y PDF reales, pero sin validez fiscal ante el SAT. El cliente del API está en `backend/app/facturapi.py`, y el API
rechaza las llaves de producción.

| Momento | Llamada a Facturapi | Detalle |
| --- | --- | --- |
| Crear la factura | `POST /invoices` | Ingreso, método de pago PPD y forma de pago 99 (por definir): se cobra después de emitirla. El total incluye IVA del 16% |
| Cada pago | `GET /invoices/{id}/payment-summary` y `POST /invoices` (tipo P) | Complemento de pago con forma 03 (transferencia, porque CoDi liquida por SPEI) y su parcialidad |
| Cancelar | `DELETE /invoices/{id}?motive=` | Motivo 02 (con errores sin relación) o 03 (no se llevó a cabo la operación) |
| Descargas | `GET /invoices/{id}/pdf\|xml` y `/cancellation_receipt/{pdf\|xml}` | Factura, complemento y acuse de cancelación |

### Reglas

- **Se timbra antes de guardar.** Si el SAT o el PAC rechazan la factura, no se crea ni se cobra, y el formulario
  muestra el motivo.
- **Sin duplicados.** Cada timbrado lleva una llave de idempotencia (`idempotency_key` y `external_id`). Si una respuesta
  se pierde y se reintenta, se recupera el documento ya timbrado en lugar de emitir otro.
- **Un complemento por pago, en orden.** Los complementos se emiten del pago más antiguo al más reciente, porque cada
  parcialidad depende del saldo anterior. Un candado con vencimiento evita que dos procesos timbren a la vez. Si uno
  falla, el detalle lo muestra y "Actualizar estado fiscal" lo reintenta.
- **Solo lo que salda la factura lleva complemento.** El excedente de un pago de más y los pagos que llegan después de
  cancelar no entran en ningún complemento; quedan por devolver.
- **Solo se cancela una factura sin pagos.** Con pagos, primero habría que devolver el dinero y cancelar sus
  complementos. Al aceptarse la cancelación, se avisa al cliente por correo con el acuse.
- **Fecha límite de pago.** Por omisión es una semana después, se imprime en el CFDI como condiciones de pago y dura
  hasta el final de ese día en la Ciudad de México. Después, una factura con saldo aparece como "Vencida".

En el formulario, "Usar cliente de prueba del SAT" llena los datos del contribuyente de pruebas del SAT.

## Correos

Los correos salen por [Resend](https://resend.com) desde `facturas@clavis.mx` (cliente en `backend/app/mailer.py`,
plantillas en `backend/app/notify.py`):

| Cuándo | Qué recibe el cliente |
| --- | --- |
| Al crear la factura, si tiene correo | La factura en PDF y XML, y un botón para pagarla con CoDi |
| Por cada complemento timbrado | Recibo del pago, con el saldo restante y el complemento adjunto |
| Al aceptarse una cancelación | Aviso de no pagar los cobros que conserve, con el acuse de cancelación |
| Recordatorios | El saldo, la fecha límite y el botón para pagar |

- **Un correo fallido no bloquea nada.** Ni la factura ni el pago dependen del correo. El detalle muestra el resultado y
  permite reenviar, hasta cinco veces por factura y también a otra dirección.
- **Solo el negocio real escribe a terceros.** El sandbox y la cuenta de demostración solo pueden enviar a su propio
  correo verificado, para que un registro público no use el dominio para spam.
- **Idempotencia.** Cada envío lleva una llave `Idempotency-Key`, para que un reintento no duplique el correo.

## Recordatorios

| Paso | Cuándo | Canal |
| --- | --- | --- |
| Antes | Un día antes de la fecha límite | Correo |
| 1 día | Al día siguiente de vencer | Correo y nueva solicitud al celular |
| 3 días | Tres días después | Correo y nueva solicitud al celular |
| 7 días | Siete días después | Correo y nueva solicitud al celular |

- **Programación.** Cloud Scheduler llama a `POST /api/jobs/reminders` de lunes a sábado a las 10:00 de la Ciudad de
  México, con un token OIDC firmado por Google para la cuenta de servicio `JOB_SERVICE_ACCOUNT` y la audiencia
  `JOB_AUDIENCE`. El API rechaza cualquier otra llamada.
- **Un solo envío por paso.** Cada paso se reclama en una transacción antes de enviarse. Un paso que cae en domingo sale
  el lunes, y después de corridas perdidas solo sale el más reciente.
- **Sin insistir de más.** No se repite una solicitud al celular que todavía espera respuesta.
- **Control desde el detalle.** Se puede ver el historial y el siguiente envío, apagar los recordatorios de una factura
  o mandar uno al momento (cinco por factura).

En local, la tarea se corre con:

```sh
docker compose exec api python -c "from app import reminders; print(reminders.run())"
```

En local los correos van a un Resend falso dentro del contenedor de pey: `curl localhost:9000/emails` los lista.
