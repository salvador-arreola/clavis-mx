<script setup lang="ts">
import { ref } from 'vue'
import BrandMark from '../components/BrandMark.vue'
import QrCode from '../components/QrCode.vue'

// Empty until the app is live: the page then shows no sign-in or sign-up links.
const appUrl = import.meta.env.VITE_APP_URL || ''
const paid = ref(false)
</script>

<template>
  <div class="landing">
    <a class="skip" href="#contenido">Ir al contenido</a>
    <header class="top wrap">
      <a class="home" href="/" aria-label="Clavis, inicio"><BrandMark /></a>
      <nav aria-label="Principal">
        <a class="how" href="#como">Cómo funciona</a>
        <a v-if="appUrl" class="btn" :href="`${appUrl}/login`">Entrar</a>
      </nav>
    </header>

    <main id="contenido">
      <section class="hero wrap">
        <div class="pitch">
          <h1>Cada factura trae su propio cobro.</h1>
          <p class="lead">Clavis genera un cobro CoDi por cada factura. Cuando tu cliente paga, sabes al instante qué factura se pagó, sin buscar en el estado de cuenta.</p>
          <div class="cta">
            <a v-if="appUrl" class="btn primary" :href="`${appUrl}/login?modo=registro`">Crear cuenta</a>
            <a class="btn" :class="{ primary: !appUrl }" href="#como">Ver cómo funciona</a>
          </div>
          <p class="muted">El dinero llega directo a tu cuenta por SPEI. Clavis nunca lo toca.</p>
        </div>

        <figure class="demo">
          <div class="invoice" :class="{ paid }">
            <div class="head">
              <div><p class="muted">Factura de ejemplo</p><p class="folio num">Folio 0001042</p></div>
              <span :key="String(paid)" class="tag" :class="{ paid, stamp: paid }">{{ paid ? 'Pagada' : 'Por cobrar' }}</span>
            </div>
            <dl>
              <div><dt>Cliente</dt><dd>Papelería El Trébol</dd></div>
              <div><dt>Concepto</dt><dd>Servicio de noviembre</dd></div>
              <div><dt>Total</dt><dd class="num total">$4,350.00</dd></div>
            </dl>
            <div class="stub">
              <div class="qr"><QrCode value="https://clavis.mx" label="Código QR de ejemplo, no es un cobro" /></div>
              <div class="result">
                <div v-if="paid" key="paid" class="rise">
                  <p class="ok">Pago conciliado</p>
                  <p class="num ref">SPEI $4,350.00<br>Ref. 1042<br>Factura 0001042</p>
                </div>
                <div v-else key="wait">
                  <p class="wait">Esperando pago</p>
                  <p class="num ref">CoDi $4,350.00<br>Ref. 1042</p>
                </div>
                <button class="btn" :class="{ primary: !paid }" type="button" @click="paid = !paid">{{ paid ? 'Reiniciar' : 'Simular pago' }}</button>
              </div>
            </div>
            <p class="sr" role="status">{{ paid ? 'Factura 1042 pagada y conciliada' : '' }}</p>
          </div>
          <figcaption class="muted">Demostración con datos ficticios.</figcaption>
        </figure>
      </section>

      <section class="statement">
        <div class="wrap">
          <h2>El mismo depósito, con y sin referencia</h2>
          <div class="compare">
            <div>
              <h3>Transferencia suelta</h3>
              <ul class="num">
                <li><span>SPEI RECIBIDO</span><span>$4,350.00</span><em>¿Papelería o ferretería?</em></li>
                <li><span>SPEI RECIBIDO</span><span>$4,350.00</span><em>Mismo monto, otro cliente</em></li>
                <li><span>PAGO</span><span>$1,200.00</span><em>¿Abono de cuál factura?</em></li>
              </ul>
            </div>
            <div>
              <h3>Cobro con Clavis</h3>
              <ul class="num matched">
                <li><span>FACTURA 0001042</span><span>$4,350.00</span><em>Pagada</em></li>
                <li><span>FACTURA 0001043</span><span>$4,350.00</span><em>Pagada</em></li>
                <li><span>FACTURA 0001038</span><span>$1,200.00</span><em class="part">Parcial, resta $800.00</em></li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      <section id="como" class="how-it wrap" tabindex="-1">
        <h2>De la factura al pago en tres pasos</h2>
        <ol>
          <li><h3>Crea la factura</h3><p>Escribe cliente, concepto y monto. Clavis le asigna un folio y genera su QR CoDi.</p></li>
          <li><h3>Comparte el cobro</h3><p>Muestra el QR o envía el enlace de pago. Tu cliente lo paga desde la app de su banco.</p></li>
          <li><h3>Mira cómo se concilia</h3><p>Llega la confirmación firmada y la factura cambia a pagada en tu tablero, sin recargar.</p></li>
        </ol>
      </section>

      <section class="cases">
        <div class="wrap">
          <h2>También cuando el pago no sale perfecto</h2>
          <dl>
            <div><dt>Te pagan de menos</dt><dd>Queda como pago parcial y puedes generar un QR por lo que falta.</dd></div>
            <div><dt>Te pagan dos veces</dt><dd>Se marca como pagada de más para que devuelvas la diferencia desde tu banco.</dd></div>
            <div><dt>No llega el aviso</dt><dd>Con un clic, Clavis consulta el pago y actualiza la factura.</dd></div>
            <div><dt>El aviso llega repetido</dt><dd>Cada transacción se registra una sola vez.</dd></div>
          </dl>
        </div>
      </section>

      <section class="faq wrap">
        <h2>Preguntas frecuentes</h2>
        <div>
          <details><summary>¿Quién recibe el dinero?</summary><p>Tú. CoDi transfiere por SPEI de la cuenta de tu cliente a la tuya. Clavis no recibe ni guarda fondos.</p></details>
          <details><summary>¿Mi cliente necesita una cuenta en Clavis?</summary><p>No. Solo necesita la app de su banco con CoDi activo.</p></details>
          <details><summary>¿Clavis ya timbra CFDI?</summary><p>Sí, en el modo de pruebas del PAC: cada factura y cada complemento de pago tienen UUID, XML y PDF, pero todavía no tienen validez fiscal.</p></details>
          <details><summary>¿Puedo cobrar con mi negocio hoy?</summary><p v-if="appUrl">Clavis está en etapa de demostración. Al crear tu cuenta entras a un espacio de prueba y aún no puedes emitir cobros reales.</p><p v-else>Todavía no. Clavis está en desarrollo y pronto abrirá una demostración.</p></details>
        </div>
      </section>

      <section class="final">
        <div class="wrap">
          <template v-if="appUrl"><h2>Conoce el tablero por dentro.</h2><a class="btn" :href="`${appUrl}/login?modo=registro`">Crear cuenta</a></template>
          <h2 v-else>Muy pronto podrás probarlo.</h2>
        </div>
      </section>
    </main>
    <footer class="wrap foot">
      <BrandMark />
      <p class="muted">Integrado con el API de pey. CoDi es una marca de Banco de México. Clavis es un producto independiente y no está afiliado ni respaldado por Banco de México ni por pey.</p>
      <a class="muted" href="/privacidad">Aviso de privacidad</a>
    </footer>
  </div>
</template>

<style scoped>
.top { display: flex; align-items: center; justify-content: space-between; padding-block: 16px; }
.top nav { display: flex; align-items: center; gap: 1.5rem; }
.how { display: none; padding-block: 10px; font-weight: 500; text-decoration: none; }
.hero { display: grid; gap: 3rem; padding-block: 2.5rem 4rem; }
.hero > * { min-width: 0; }
.pitch { display: grid; gap: 1.5rem; align-content: center; }
/* Arrival, the page's one authored sequence: the pitch sets line by line while the sample invoice,
   stub and QR included, rises in as one piece. */
@keyframes issue { from { opacity: 0; transform: translateY(18px); box-shadow: 0 0 0 -24px rgb(20 41 74 / 0); } }
.pitch > * { animation: rise .5s var(--ease-out) both; }
.pitch > :nth-child(2) { animation-delay: 80ms; } .pitch > :nth-child(3) { animation-delay: 160ms; } .pitch > :nth-child(4) { animation-delay: 220ms; }
.demo .invoice { animation: issue .5s var(--ease-out) .1s both; }
.demo figcaption { animation: fade .3s ease-out .45s both; }
@media (prefers-reduced-motion: reduce) {
  .pitch > *, .demo .invoice { animation-name: fade; }
}
h1 { font-size: clamp(2.6rem, 7vw, 4.6rem); letter-spacing: -.04em; line-height: 1; color: var(--navy); }
.lead { font-size: 1.2rem; max-width: 34em; }
.cta { display: flex; flex-wrap: wrap; gap: .75rem; }
.demo { display: grid; gap: .75rem; align-content: center; }
.invoice { background: #fff; border: 1px solid var(--line); box-shadow: 0 18px 40px -24px rgb(20 41 74 / .45); }
.head { display: flex; justify-content: space-between; align-items: start; gap: 1rem; padding: 1.5rem; }
.folio { font-weight: 600; font-size: 1.15rem; }
.invoice dl { margin: 0; padding: 0 1.5rem 1.5rem; }
.invoice dl div { display: flex; justify-content: space-between; gap: 1rem; padding-block: .5rem; border-top: 1px solid var(--line); }
dt { color: var(--muted); } dd { margin: 0; text-align: right; }
.total { font-size: 1.35rem; font-weight: 600; }
.stub { display: grid; grid-template-columns: minmax(0, 130px) minmax(0, 1fr); gap: 1rem; align-items: center; padding: 1.5rem; border-top: 2px dashed var(--field); background: var(--wash); transition: background-color .25s; }
.paid .stub { background: var(--paid-bg); transition-duration: .6s; }
.qr { aspect-ratio: 1; background: #fff; transition: opacity .25s; } .paid .qr { opacity: .35; }
.result .btn { padding-inline: .75rem; white-space: nowrap; }
.result { display: grid; gap: .6rem; justify-items: start; } .result > div { display: grid; gap: .6rem; }
.ok, .wait { font-weight: 700; } .ok { color: var(--paid); }
.ref { font-size: .9rem; min-height: 4.5em; }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.statement { background: var(--navy-deep); color: #fff; padding-block: 4rem; }
h2 { font-size: clamp(1.75rem, 4vw, 2.5rem); margin-bottom: 2rem; }
.compare { display: grid; gap: 2.5rem; } .compare > * { min-width: 0; }
.compare h3 { margin-bottom: .75rem; }
.compare ul { list-style: none; margin: 0; padding: 0; }
.compare li { display: grid; grid-template-columns: 1fr auto; gap: 0 1rem; padding-block: .75rem; border-top: 1px solid #48608a; }
.compare em { grid-column: 1 / -1; font: 1rem var(--sans); color: #c4d0e2; }
.matched em { color: #7fe0b5; } .matched .part { color: #f5cf7a; }
.how-it, .faq { padding-block: 4.5rem; scroll-margin-top: 0; }
.how-it ol { display: grid; gap: 2rem; margin: 0; padding: 0; list-style: none; counter-reset: s; }
.how-it li { counter-increment: s; display: grid; gap: .5rem; align-content: start; padding-top: 1rem; border-top: 2px solid var(--navy); }
.how-it li::before { content: counter(s); font: 600 1rem var(--mono); color: var(--navy); }
.cases { background: var(--wash); padding-block: 4.5rem; }
.cases dl { display: grid; gap: 1.75rem 3rem; margin: 0; }
.cases dt { font-weight: 600; font-size: 1.15rem; color: var(--ink); } .cases dd { text-align: left; max-width: 40em; }
details { border-top: 1px solid var(--line); } details:last-child { border-bottom: 1px solid var(--line); }
summary { display: flex; align-items: center; justify-content: space-between; gap: 1rem; min-height: 44px; padding: 1rem 0; font-weight: 600; cursor: pointer; list-style: none; }
summary::-webkit-details-marker { display: none; }
summary::after { content: ''; flex: none; width: 8px; height: 8px; margin-right: 4px; border-right: 2px solid var(--navy); border-bottom: 2px solid var(--navy); transform: translateY(-2px) rotate(45deg); transition: transform .18s; }
details[open] > summary::after { transform: translateY(2px) rotate(-135deg); }
summary:hover { color: var(--navy); } details p { padding-bottom: 1rem; max-width: 60ch; }
.final { background: var(--navy); color: #fff; padding-block: 3rem; }
.final .wrap { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 1.5rem; } .final h2 { margin: 0; }
.foot { display: grid; gap: 1rem; padding-block: 2.5rem; } .foot p { max-width: 65ch; font-size: .9rem; }
@media (min-width: 700px) {
  .how { display: inline; }
  .compare, .cases dl { grid-template-columns: 1fr 1fr; }
  .how-it ol { grid-template-columns: repeat(3, 1fr); }
}
@media (min-width: 960px) {
  .hero { grid-template-columns: 1.1fr .9fr; padding-block: 4rem 6rem; }
  .faq { display: grid; grid-template-columns: 1fr 1.6fr; gap: 3rem; }
}
</style>
