<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import BrandMark from '../components/BrandMark.vue'
import MissingSlip from '../components/MissingSlip.vue'
import QrCode from '../components/QrCode.vue'
import { money } from '../lib/money'
import { ApiError, api } from '../lib/session'
import { privacyUrl } from '../lib/privacy'

interface Charge {
  concept: string; status: string; remainingCents: number; qrString: string | null; simulated: boolean
  dueDate: string | null; payable: boolean
}
const dueLabel = new Intl.DateTimeFormat('es-MX', { day: 'numeric', month: 'long', timeZone: 'UTC' })
const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Mexico_City' }).format(new Date())
const dueText = (iso: string) => `${iso < today ? 'Venció el' : 'Paga antes del'} ${dueLabel.format(new Date(`${iso}T12:00:00Z`))}`
const token = String(useRoute().params.token)
const charge = ref<Charge | null>(null)
const error = ref('')
const missing = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined
let stopped = false
let renewedAt = 0

async function load() {
  let next = 3000
  try {
    let data = await api<Charge>(`/public/pay/${encodeURIComponent(token)}`)
    // QR codes last a day at most: ask for a fresh one when the last expired (at most once a minute). The page
    // keeps showing "Cargando" until the new code arrives, instead of flashing "no hay un cobro activo".
    if (data.payable && Date.now() - renewedAt > 60_000) {
      renewedAt = Date.now()
      try {
        data = await api<Charge>(`/public/pay/${encodeURIComponent(token)}/qr`, { method: 'POST' })
      } catch (e) {
        if (!(e instanceof ApiError) || e.status >= 500) { renewedAt = 0; throw e } // offline or failing: retry soon
        // Refused (daily cap, invoice closed meanwhile): show the charge without a code.
      }
    }
    charge.value = data
    error.value = ''
    if (charge.value.remainingCents === 0) return
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) { missing.value = true; return }
    error.value = 'Sin conexión. Reintentando…'
    next = 10000
  }
  if (!stopped) timer = setTimeout(load, next)
}
onMounted(load)
onUnmounted(() => { stopped = true; clearTimeout(timer) })
</script>

<template>
  <main class="pay" :class="{ done: charge?.remainingCents === 0 }">
    <BrandMark />
    <MissingSlip v-if="missing" class="gone" title="Este cobro no existe" label="Enlace"
      text="Revisa que el enlace esté completo. Si lo copiaste de un correo o de un mensaje, pide al negocio que te lo envíe de nuevo." />
    <p v-else-if="error" class="error" role="alert">{{ error }}</p>
    <p v-else-if="!charge" class="loading" role="status"><span class="spinner" aria-hidden="true"></span>Cargando el cobro…</p>
    <h1 v-if="error && !charge && !missing" class="sr">Cobro</h1>
    <template v-if="charge">
      <p v-if="charge.simulated" class="sim"><strong>Simulación.</strong> No es un cobro real: no pagues ni compartas datos.</p>
      <template v-if="charge.remainingCents === 0">
        <svg class="check stamp" viewBox="0 0 64 64" width="72" height="72" aria-hidden="true"><circle cx="32" cy="32" r="30" fill="currentColor" /><path class="tick" d="M19 33l9 9 18-19" fill="none" stroke="#fff" stroke-width="5" pathLength="1" /></svg>
        <h1><span role="status">Pago recibido</span></h1>
        <p>{{ charge.concept }}</p>
        <p class="muted">Ya puedes cerrar esta página.</p>
      </template>
      <template v-else>
        <div><p class="muted">{{ charge.concept }}</p><h1 class="num">{{ money(charge.remainingCents) }}</h1>
          <p v-if="charge.dueDate && charge.status !== 'canceled'" :class="{ error: charge.dueDate < today }">{{ dueText(charge.dueDate) }}</p></div>
        <template v-if="charge.qrString">
          <QrCode class="qr rise" :value="charge.qrString" :label="charge.simulated ? 'QR de simulación, no es un cobro' : undefined" />
          <ol v-if="!charge.simulated">
            <li>Abre la app de tu banco y entra a CoDi.</li>
            <li>Escanea este código.</li>
            <li>Revisa el monto y autoriza el pago.</li>
          </ol>
          <p class="muted">Esta página se actualiza sola cuando se recibe tu pago.</p>
        </template>
        <p v-else>No hay un cobro activo. Pide uno nuevo a quien te cobra.</p>
      </template>
    </template>
    <p class="muted foot"><a :href="privacyUrl">Aviso de privacidad</a></p>
  </main>
</template>

<style scoped>
.pay { min-height: 100dvh; max-width: 26rem; margin-inline: auto; padding: 2rem 16px; display: grid; gap: 1.25rem; align-content: center; justify-items: center; text-align: center; }
h1 { font-size: 2.6rem; } .qr { border: 1px solid var(--line); background: #fff; }
ol { margin: 0; padding-left: 1.5rem; text-align: left; } .sim { padding: .75rem 1rem; color: var(--warn); background: var(--warn-bg); }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.check { color: var(--paid); }
/* Payment received: the badge stamps in and its tick draws itself */
.tick { stroke-dasharray: 1; animation: draw .4s var(--ease-out) .25s both; }
@keyframes draw { from { stroke-dashoffset: 1; } to { stroke-dashoffset: 0; } }
.loading { display: inline-flex; align-items: center; gap: .6rem; color: var(--muted); }
.spinner { width: 20px; height: 20px; border: 2px solid var(--navy); border-right-color: transparent; border-radius: 50%; animation: spin .8s linear infinite; }
@media (prefers-reduced-motion: reduce) { .tick { animation: none; } .spinner { animation-duration: 1.6s; } }
.foot { font-size: .875rem; }
.gone { width: 100%; }
</style>
