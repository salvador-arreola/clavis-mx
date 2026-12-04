# Cómo probar Clavis

## En línea

### 1. La landing (1 minuto)

Abre [clavis.mx](https://clavis.mx). La factura de ejemplo tiene un botón "Simular pago": el talón pasa a verde y la
factura queda conciliada. Es una demostración visual, no un cobro.

### 2. Tu propio sandbox (5 minutos)

1. Entra a [app.clavis.mx](https://app.clavis.mx/login?modo=registro) y crea una cuenta con tu correo o con Google.
   Entras a un espacio de prueba propio: nadie más ve tus facturas y los pagos son simulados.
2. Presiona **Nueva factura** y luego **Usar cliente de prueba del SAT**, que llena los datos fiscales del contribuyente
   de pruebas. Escribe un concepto y un monto, marca la casilla de consentimiento del cliente (aparece cuando hay correo
   o celular) y presiona **Facturar y cobrar**.
   - El botón muestra "Timbrando factura…" mientras el PAC emite el CFDI, y después "Generando QR…".
   - La factura aparece en la lista y se abre su detalle con el QR. Es un QR de simulación: ningún banco lo puede leer.
3. En la pestaña **Factura** están el folio fiscal (UUID), el PDF y el XML del CFDI, timbrados en el modo de pruebas del
   PAC.
4. En la pestaña **Cobro**, presiona **Simular pago parcial**. La factura pasa a "Pago parcial" y en **Pagos** aparece su
   complemento de pago (REP), con su PDF y XML.
5. Presiona **Simular pago** para liquidar el resto: la fila se ilumina en verde y la factura queda "Pagada", con un
   segundo complemento.
6. Para ver un pago de más, presiona **Simular pago doble** en una factura pagada. Queda "Pagada de más" y en **Pagos**
   aparece la devolución pendiente, donde se registra la clave de rastreo de la transferencia de regreso.
7. Para ver una cancelación, crea otra factura y, sin pagarla, en **Factura** presiona **Cancelar factura**. Se cancela
   ante el SAT (modo de pruebas) con su acuse. Si después presionas **Simular pago después de cancelar**, el pago queda
   "por devolver" y no genera complemento.
8. Crea una factura con fecha límite en el pasado: nace "Vencida". Si tiene correo o celular, el detalle muestra sus
   recordatorios programados.
9. **Copiar enlace** o **Pantalla de pago** muestran lo que ve el cliente: el monto, el QR y una página que se actualiza
   sola cuando llega el pago.

En el sandbox los correos solo pueden ir a tu propio correo verificado. Verifica tu correo para recibir la factura y
los recibos.

### 3. La cuenta de demostración (cobros reales)

En la entrega del hackatón va una cuenta de demostración con cobros reales: cada factura puede ser de hasta $1.00 y se
paga desde cualquier app bancaria con CoDi. Ahí el flujo es el mismo, pero sin botones de simulación:

1. Crea una factura de $0.01 a $1.00 (o usa una de las de ejemplo) con tu propio correo, y escanea su QR con la app
   de tu banco o envía una solicitud de pago a tu celular desde **Cobro al celular**.
2. Paga. En segundos, sin recargar, la factura pasa a "Pagada", aparece su complemento de pago y te llega el recibo
   por correo.

Los cobros de esa cuenta van a la CLABE del proyecto y no se devuelven: usa montos pequeños.

## En tu computadora

Requiere Docker y Node 22 o posterior. No usa credenciales ni toca producción: los emuladores de Firebase, un pey falso
y un Resend falso corren en contenedores.

```sh
docker compose up --build -d --wait emulators api pey && docker compose run --rm seed
cd frontend && npm install && npm run dev
```

Abre http://localhost:5173. La contraseña de todas las cuentas es `clavis1234`.

| Cuenta | Qué ve |
| --- | --- |
| owner@example.com | El negocio principal (local) |
| jurado@example.com | La cuenta de demostración |
| nuevo@example.com | Su propio sandbox, con pagos simulados |

- Los correos de verificación y de cambio de contraseña no se envían: sus enlaces aparecen en
  `docker compose logs emulators`.
- La landing corre aparte: `npm run dev:landing`, en http://localhost:5174.
- Para apagar todo: `docker compose down`. Las cuentas que crees se pierden.

Para timbrar facturas en local hace falta una llave de pruebas de Facturapi. Ponla en un `.env` en la raíz
(`FACTURAPI_KEY=sk_test_...`) y recrea el API con `docker compose up -d api`. Cómo pagar cobros con el pey falso está en
[pey.md](pey.md#en-tu-computadora).

## Pruebas automáticas

```sh
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
FIRESTORE_EMULATOR_HOST=127.0.0.1:8081 .venv/bin/python -m pytest
```

Son 194 pruebas que corren contra el emulador de Firestore, con pey, Facturapi y Resend falsos. Cubren:

- conciliación por webhook y por consulta, pagos parciales, de más y duplicados;
- complementos de pago en orden y sin duplicados;
- cancelaciones y devoluciones;
- correos, recordatorios y vigencia del QR;
- roles y aislamiento entre negocios;
- que Sentry no reciba datos de clientes.

Sin el emulador, las pruebas que necesitan Firestore se omiten.

El frontend se revisa con `npm run build` y `npm run build:landing`, que incluyen la comprobación de tipos.
