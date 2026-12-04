# Seguridad, reglas del dinero y datos personales

## Reglas del dinero

- **Una factura solo se paga con confirmación de pey.** El único camino que marca un pago es un webhook con firma válida
  o una consulta directa al API de pey. La pantalla de pago, el QR o lo que diga el cliente no cuentan.
- **Cada transacción cuenta una sola vez.** El pago se guarda con el id de la transacción de pey dentro de una
  transacción de Firestore; un aviso repetido regresa "duplicado" sin cambiar nada.
- **Simulado y real nunca se mezclan.** Los pagos simulados solo existen en negocios sandbox, y el servidor rechaza un
  pago simulado en un negocio real o uno real en un sandbox. Todo lo simulado se etiqueta así en el tablero, en el QR
  y en la pantalla de pago.
- **El dinero no pasa por Clavis.** CoDi transfiere por SPEI de la cuenta del cliente a la CLABE del negocio. Clavis no
  recibe, guarda ni dispersa fondos, y no usa cuentas concentradoras.
- **Lo que no se puede deshacer, se aparta.** Un pago después de cancelar y el excedente de un pago de más quedan "por
  devolver", visibles en el tablero hasta que se registra la transferencia de regreso.

## Acceso

- **Rol según correo verificado.** El rol y el negocio se asignan en el servidor. Sin correo verificado, cualquier
  cuenta es un sandbox aislado.
- **El navegador solo lee su negocio.** Las reglas de Firestore lo hacen cumplir, y toda escritura pasa por el API con
  el token de Firebase verificado.
- **Enlaces de pago difíciles de adivinar.** La pantalla pública de pago usa un token aleatorio de 32 caracteres,
  guardado fuera del alcance del navegador. Solo muestra el concepto, el saldo y el QR.
- **Tareas programadas autenticadas.** La de recordatorios solo acepta un token OIDC de Google para la cuenta de servicio
  y la audiencia configuradas.

## Protección contra abuso

Cloudflare está delante de clavis.mx y app.clavis.mx, incluido el API (`app.clavis.mx/api/`). Absorbe ataques de
denegación de servicio y limita a 100 peticiones cada 10 segundos; pasado el límite responde 429. Los webhooks de pey
también pasan por ahí, sin retos de bots que los bloqueen.

## Topes

| Qué | Límite |
| --- | --- |
| Monto por factura en la cuenta de demostración | $1.00 |
| Cobros al día en la cuenta de demostración | 30, entre QR y solicitudes al celular |
| QR generados desde la pantalla de pago pública | 20 por factura al día |
| Solicitudes al celular por factura | 10, una a la vez, de 15 minutos cada una |
| Facturas por sandbox | 50 |
| Correos y recordatorios manuales | 5 por factura |
| Correos de la cuenta de demostración a otras direcciones | 30 al día |

## Secretos

- **Llaves en Secret Manager.** Las de pey, el secreto de webhooks, Facturapi y Resend viven ahí, y Cloud Run las monta
  como variables. Nunca están en el repositorio ni en el frontend.
- **Solo llaves de pruebas de Facturapi.** El API rechaza una llave de producción.
- **Logs sin secretos.** No se registran llaves, cuerpos de respuesta de los proveedores ni datos de clientes.
- **Sin llaves de cuentas de servicio.** Cloud Run usa la identidad de su cuenta de servicio; no hay llaves descargadas
  que se puedan filtrar.

## Datos personales

- **Aviso de privacidad** publicado en [clavis.mx/privacidad](https://clavis.mx/privacidad), conforme a la Ley Federal de
  Protección de Datos Personales en Posesión de los Particulares (2025). El formulario de facturas y el login enlazan a
  él, y cada correo lo incluye al pie.
- **Consentimiento de quien paga.** Los términos de pey (cláusula 9.2) hacen responsable a Clavis de tener el
  consentimiento del cliente antes de usar su celular o su correo. El negocio lo confirma con una casilla al capturarlos
  (en la factura, en una solicitud a un celular nuevo o al enviar a un correo nuevo). El servidor rechaza el dato sin esa
  confirmación y guarda quién la dio y cuándo (`contactConsents` en la factura).
- **Solo lo necesario.** Datos fiscales del cliente, su correo y celular si el negocio los captura, y los datos del pago
  que envía el banco (CLABE y clave de rastreo), que hacen falta para una devolución.
- **Reporte de errores sin datos de clientes.** Sentry recibe errores del API sin cuerpos de peticiones, sin llamadas a
  proveedores, sin variables locales y sin datos de usuario o cookies. Una prueba automática verifica que un RFC, un
  correo y un token nunca lleguen.
