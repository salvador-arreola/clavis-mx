<script setup lang="ts">
import BrandMark from '../components/BrandMark.vue'
import { privacyUpdated, responsible } from '../lib/privacy'
</script>

<template>
  <div class="page">
    <header class="wrap top"><a href="/" aria-label="Clavis, inicio"><BrandMark /></a></header>
    <main class="wrap doc">
      <h1>Aviso de privacidad</h1>
      <p class="muted">Última actualización: {{ privacyUpdated }}</p>

      <section>
        <h2>1. Quién es responsable de tus datos</h2>
        <p><strong>{{ responsible.name }}</strong>, persona física, con domicilio en {{ responsible.address }}, es responsable
          del tratamiento de los datos personales que se recaban en Clavis (clavis.mx y app.clavis.mx).</p>
        <p>Para cualquier asunto de privacidad escribe a <a :href="`mailto:${responsible.email}`">{{ responsible.email }}</a>.</p>
      </section>

      <section>
        <h2>2. A quién aplica</h2>
        <ul>
          <li><strong>Personas usuarias:</strong> quienes crean una cuenta en Clavis para facturar y cobrar.</li>
          <li><strong>Clientes facturados:</strong> las personas o empresas a quienes un negocio les emite una factura o un
            cobro desde Clavis. En este caso los datos los proporciona el negocio que te factura, y este aviso te explica qué
            hacemos con ellos.</li>
        </ul>
      </section>

      <section>
        <h2>3. Qué datos tratamos</h2>
        <h3>De las personas usuarias</h3>
        <ul>
          <li>Nombre y correo electrónico.</li>
          <li>Contraseña, guardada de forma cifrada por nuestro proveedor de autenticación; Clavis no puede verla.</li>
          <li>Si entras con Google: nombre, correo, foto de perfil e identificador de tu cuenta de Google.</li>
          <li>Datos técnicos de acceso: dirección IP, navegador y fechas de inicio de sesión.</li>
        </ul>
        <h3>De los clientes facturados</h3>
        <ul>
          <li>Datos fiscales: razón social, RFC, régimen fiscal, código postal fiscal y uso del CFDI.</li>
          <li>Datos de contacto, si el negocio los captura: correo electrónico y número de celular.</li>
          <li>Datos de la operación: concepto, montos, fechas, folios y folio fiscal (UUID) de facturas y complementos de pago.</li>
          <li>Datos del pago que envía el banco a través de CoDi: CLABE y banco de la cuenta de origen y clave de rastreo
            de la transferencia. Si hay una devolución, la clave de rastreo de esa transferencia.</li>
        </ul>
        <p><strong>No tratamos datos personales sensibles</strong> ni pedimos datos de tarjetas bancarias.</p>
      </section>

      <section>
        <h2>4. Para qué los usamos</h2>
        <p>Todas las finalidades son necesarias para prestar el servicio:</p>
        <ul>
          <li>Crear y proteger tu cuenta, y darte acceso solo a la información de tu negocio.</li>
          <li>Emitir facturas electrónicas (CFDI), sus complementos de pago y, en su caso, su cancelación.</li>
          <li>Generar cobros CoDi (código QR y solicitudes de pago al celular) y conciliar automáticamente los pagos recibidos.</li>
          <li>Enviar al cliente su factura, sus recibos de pago, avisos de cancelación y recordatorios de pago.</li>
          <li>Identificar pagos que deben devolverse y registrar esas devoluciones.</li>
          <li>Atender solicitudes de soporte y de privacidad.</li>
          <li>Prevenir fraudes y abusos, y mantener la seguridad del servicio.</li>
          <li>Cumplir obligaciones legales, en particular las fiscales.</li>
        </ul>
        <p><strong>No usamos tus datos para publicidad, mercadotecnia ni perfiles, y no los vendemos.</strong> Por eso no hay
          finalidades secundarias que requieran un consentimiento adicional.</p>
      </section>

      <section>
        <h2>5. Con quién los compartimos</h2>
        <p>Para operar, Clavis se apoya en proveedores que tratan los datos <strong>por nuestra cuenta</strong> y solo para las
          finalidades de este aviso:</p>
        <ul>
          <li><strong>Google</strong> (Firebase y Google Cloud): autenticación, base de datos y servidores, en Estados Unidos.</li>
          <li><strong>Cloudflare</strong>: entrega del sitio y protección contra ataques.</li>
          <li><strong>Koshi, S.A. de C.V. (pey)</strong>: generación de cobros CoDi y aviso de pagos recibidos.</li>
          <li><strong>Facturapi</strong>: proveedor de certificación (PAC) para timbrar facturas y complementos de pago.</li>
          <li><strong>Resend</strong>: envío de correos electrónicos, en Estados Unidos.</li>
          <li><strong>Sentry</strong>: registro de errores del servidor para detectarlos y corregirlos, en Estados Unidos.
            Excluimos de esos registros el contenido de las facturas, los datos de contacto y las direcciones IP.</li>
        </ul>
        <p>Además, sin necesidad de tu consentimiento, conforme al artículo 36 de la Ley:</p>
        <ul>
          <li>Al <strong>Servicio de Administración Tributaria (SAT)</strong>, cuando una factura se timbra con validez fiscal,
            porque la ley así lo exige.</li>
          <li>A las <strong>instituciones bancarias y Banco de México</strong>, que procesan cada pago CoDi.</li>
          <li>A <strong>autoridades competentes</strong>, cuando lo requieran conforme a la ley.</li>
        </ul>
        <p>Mientras Clavis esté en etapa de demostración, las facturas se timbran en el modo de pruebas del PAC: no se envían
          al SAT ni tienen validez fiscal.</p>
      </section>

      <section>
        <h2>6. Cómo limitar el uso de tus datos</h2>
        <ul>
          <li>Escríbenos a <a :href="`mailto:${responsible.email}`">{{ responsible.email }}</a> para dejar de recibir
            recordatorios o pedir que limitemos algún uso.</li>
          <li>Si usas Clavis, puedes apagar los recordatorios automáticos de cada factura desde su detalle.</li>
        </ul>
      </section>

      <section>
        <h2>7. Tus derechos ARCO y la revocación del consentimiento</h2>
        <p>Puedes <strong>acceder</strong> a tus datos, <strong>rectificarlos</strong>, <strong>cancelarlos</strong> u
          <strong>oponerte</strong> a su tratamiento, y revocar tu consentimiento. Envía tu solicitud a
          <a :href="`mailto:${responsible.email}`">{{ responsible.email }}</a> con:</p>
        <ul>
          <li>Tu nombre y el medio para responderte.</li>
          <li>Un documento que acredite tu identidad o, si actúas por otra persona, tu representación.</li>
          <li>La descripción clara de los datos y del derecho que quieres ejercer. Para rectificar, indica el cambio y adjunta
            el documento que lo respalde.</li>
        </ul>
        <p>Te responderemos en un máximo de <strong>20 días</strong> y, si procede, lo haremos efectivo dentro de los
          <strong>15 días</strong> siguientes. Estos plazos pueden ampliarse una sola vez por un periodo igual cuando el caso
          lo justifique.</p>
        <p>Algunos datos, como los de las facturas emitidas, deben conservarse durante el plazo que exigen las leyes fiscales;
          mientras tanto los bloquearemos para cualquier otro uso.</p>
      </section>

      <section>
        <h2>8. Cookies y tecnologías similares</h2>
        <p>Clavis guarda tu sesión en el almacenamiento de tu navegador para que no tengas que iniciar sesión en cada visita.
          Cloudflare puede usar cookies técnicas de seguridad. <strong>No usamos cookies de publicidad ni de análisis.</strong></p>
      </section>

      <section>
        <h2>9. Seguridad</h2>
        <p>Usamos conexiones cifradas, acceso con cuenta verificada, separación de la información de cada negocio y
          almacenamiento protegido de las llaves de nuestros proveedores.</p>
      </section>

      <section>
        <h2>10. Cambios a este aviso</h2>
        <p>Publicaremos cualquier cambio en esta página con su nueva fecha de actualización. Si el cambio es relevante, lo
          avisaremos por correo a las personas usuarias registradas.</p>
      </section>

      <section>
        <h2>11. Autoridad</h2>
        <p>Si consideras que tu derecho a la protección de datos personales fue vulnerado, puedes acudir a la Secretaría
          Anticorrupción y Buen Gobierno, autoridad en la materia conforme a la Ley Federal de Protección de Datos Personales
          en Posesión de los Particulares.</p>
      </section>
    </main>
  </div>
</template>

<style scoped>
.page { background: var(--card); min-height: 100dvh; }
.top { padding-block: 16px; border-bottom: 1px solid var(--line); }
.doc { max-width: 46rem; display: grid; gap: 1.75rem; padding-block: 2rem 4rem; }
.doc > * { min-width: 0; }
h1 { font-size: 2rem; }
section { display: grid; gap: .75rem; }
h2 { font-size: 1.25rem; text-wrap: balance; }
h3 { font-size: 1rem; margin-top: .25rem; }
ul { margin: 0; padding-left: 1.25rem; display: grid; gap: .4rem; }
a { color: var(--navy); overflow-wrap: anywhere; }
</style>
