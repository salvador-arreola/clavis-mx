<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { Timestamp, collection, limit, onSnapshot, orderBy, query, where } from 'firebase/firestore'
import FiscalDetail, { type Cfdi, type Mail } from './FiscalDetail.vue'
import QrCode from './QrCode.vue'
import ReminderPanel, { type Reminders } from './ReminderPanel.vue'
import { db } from '../lib/db'
import { money, parseCents, statusLabel } from '../lib/money'
import { privacyUrl } from '../lib/privacy'
import { api } from '../lib/session'

interface Invoice {
  id: string; folio: number; customerName: string; concept: string; status: string
  totalCents: number; paidCents: number; payToken: string
  activeCharge: { id: string; qrString: string; amountCents: number; expiresAt: Timestamp } | null
  cfdi?: Cfdi | null; cancel?: { status: string } | null; refundDueCents?: number
  customer?: { email?: string; phone?: string }; mail?: Mail | null
  lastPush?: { id: string; phone: string; amountCents: number; status: 'pending' | 'paid'; expiresAt: Timestamp } | null
  dueDate?: string; createdAt: Timestamp; lastPaidAt?: Timestamp; reminders?: Reminders
}

// Dates are Mexico City days, like the backend's due dates.
const mxDay = (d: Date) => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Mexico_City' }).format(d)
const dayLabel = new Intl.DateTimeFormat('es-MX', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const showDay = (iso: string) => dayLabel.format(new Date(`${iso}T12:00:00Z`))
function weekFromToday() {
  const d = new Date(`${mxDay(new Date())}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + 7)
  return d.toISOString().slice(0, 10)
}

// SAT catalogs, trimmed to what a small business invoicing services uses.
const taxSystems = [
  ['601', 'General de Ley Personas Morales'], ['603', 'Personas Morales con Fines no Lucrativos'],
  ['605', 'Sueldos y Salarios'], ['606', 'Arrendamiento'], ['607', 'Enajenación o Adquisición de Bienes'],
  ['608', 'Demás ingresos'], ['610', 'Residentes en el Extranjero'], ['611', 'Dividendos'],
  ['612', 'Personas Físicas con Actividades Empresariales y Profesionales'], ['614', 'Ingresos por intereses'],
  ['615', 'Obtención de premios'], ['616', 'Sin obligaciones fiscales'], ['620', 'Sociedades Cooperativas de Producción'],
  ['621', 'Incorporación Fiscal'], ['622', 'Actividades Agrícolas, Ganaderas, Silvícolas y Pesqueras'],
  ['623', 'Opcional para Grupos de Sociedades'], ['624', 'Coordinados'],
  ['625', 'Actividades Empresariales con ingresos a través de Plataformas Tecnológicas'],
  ['626', 'Régimen Simplificado de Confianza'],
] as const
const uses = [
  ['G03', 'Gastos en general'], ['G01', 'Adquisición de mercancías'], ['I04', 'Equipo de cómputo y accesorios'],
  ['I08', 'Otra maquinaria y equipo'], ['S01', 'Sin efectos fiscales'],
] as const
const emptyForm = () => ({ legalName: '', taxId: '', taxSystem: '601', zip: '', use: 'G03', email: '', phone: '', consent: false, concept: '', total: '', dueDate: weekFromToday() })
// SAT's published test taxpayer, so anyone can try the flow without real fiscal data.
const testCustomer = { legalName: 'ESCUELA KEMPER URGATE', taxId: 'EKU9003173C9', taxSystem: '601', zip: '42501', use: 'G03' }

// ownEmail: null where the account writes to anyone (owner, demo); in a sandbox, the only address it can email.
const props = defineProps<{ bid: string; simulated: boolean; ownEmail: string | null }>()
const invoices = ref<Invoice[]>([])
const loaded = ref(false)
const selectedId = ref('')
const error = ref('')
const notice = ref('')
const busy = ref(false)
const form = ref(emptyForm())
// pey's terms require the customer's consent before their phone or email is used (the server checks it too).
const hasContact = computed(() => !!(form.value.email.trim() || form.value.phone.trim()))
const pushConsent = ref(false)
const newPushPhone = computed(() => !!selected.value && pushPhone.value.replace(/\D/g, '') !== (selected.value.customer?.phone ?? ''))
// The new-invoice form folds away once there are invoices, so the list comes first.
const formOpen = ref(false)
const showForm = computed(() => formOpen.value || (loaded.value && !invoices.value.length))
const selected = computed(() => invoices.value.find((i) => i.id === selectedId.value))
const filter = ref('all')
// Ticks so push requests expire and invoices fall due without a reload.
const clock = ref(Date.now())
const ticker = setInterval(() => { clock.value = Date.now() }, 15_000)
onUnmounted(() => clearInterval(ticker))
const filters = [['all', 'Todas'], ['overdue', 'Vencidas'], ['pending', 'Por cobrar'], ['partial', 'Parciales'], ['paid', 'Pagadas'], ['overpaid', 'De más'], ['canceled', 'Canceladas']] as const
const today = computed(() => mxDay(new Date(clock.value)))
const open = (i: Invoice) => !i.cancel && i.status !== 'canceled'
const remaining = (i: Invoice) => open(i) ? Math.max(0, i.totalCents - i.paidCents) : 0
const overdue = (i: Invoice) => remaining(i) > 0 && !!i.dueDate && i.dueDate < today.value
const matches = (i: Invoice, key: string) => key === 'all' || (key === 'overdue' ? overdue(i) : i.status === key)
const count = (key: string) => invoices.value.filter((i) => matches(i, key)).length
const shown = computed(() => invoices.value.filter((i) => matches(i, filter.value)))
const sum = (f: (i: Invoice) => number) => invoices.value.reduce((total, i) => total + f(i), 0)
const due = computed(() => sum(remaining))
const overdueCents = computed(() => sum((i) => overdue(i) ? remaining(i) : 0))
// Time from issuing to the last payment, over fully paid invoices.
const avgCollection = computed(() => {
  const paid = invoices.value.filter((i) => (i.status === 'paid' || i.status === 'overpaid') && i.lastPaidAt)
  if (!paid.length) return ''
  const ms = paid.reduce((t, i) => t + i.lastPaidAt!.toMillis() - i.createdAt.toMillis(), 0) / paid.length
  const minutes = Math.max(1, Math.round(ms / 60_000))
  if (minutes < 60) return `${minutes} min`
  if (minutes < 48 * 60) return `${Math.round(minutes / 60)} h`
  return `${(minutes / 1440).toFixed(1)} días`
})
function state(i: Invoice): [string, string] {
  if (i.cancel && i.status !== 'canceled') return ['canceled', 'Cancelando']
  if (i.cancel || i.status === 'canceled') return ['canceled', 'Cancelada']
  if (overdue(i)) return ['overdue', 'Vencida']
  return [i.status, statusLabel[i.status] ?? i.status]
}
const dueText = (i: Invoice) => !i.dueDate || !remaining(i) ? ''
  : overdue(i) ? `Venció el ${showDay(i.dueDate)}` : i.dueDate === today.value ? 'Vence hoy' : `Vence el ${showDay(i.dueDate)}`

// Payments received today (Mexico City), for the dashboard.
const paidToday = ref(0)
let stopToday: (() => void) | undefined
function watchToday() {
  stopToday?.()
  const start = Timestamp.fromDate(new Date(`${today.value}T00:00:00-06:00`))
  stopToday = onSnapshot(
    query(collection(db, 'businesses', props.bid, 'payments'), where('paidAt', '>=', start)),
    (snap) => { paidToday.value = snap.docs.reduce((t, d) => t + (d.data().appliedCents ?? 0), 0) },
  )
}
watchToday()
watch(today, watchToday)
onUnmounted(() => stopToday?.())
const refundDue = computed(() => sum((i) => i.refundDueCents ?? 0))
const received = computed(() => sum((i) => i.paidCents))
const excess = computed(() => sum((i) => Math.max(0, i.paidCents - i.totalCents)))
const pushPhone = ref('')
const time = new Intl.DateTimeFormat('es-MX', { timeStyle: 'short' })
const masked = (phone: string) => `${phone.slice(0, 2)} •••• ${phone.slice(-4)}`
const push = computed(() => selected.value?.lastPush ?? null)
const pushLive = computed(() => push.value?.status === 'pending' && push.value.expiresAt.toMillis() > clock.value)
const hasLiveQr = computed(() => (selected.value?.activeCharge?.expiresAt.toMillis() ?? 0) > Date.now() + 5 * 60_000)
const chargeable = computed(() => !!selected.value && selected.value.paidCents < selected.value.totalCents
  && !selected.value.cancel && (!selected.value.cfdi || selected.value.cfdi.status === 'valid'))
const payUrl = computed(() => selected.value ? `${location.origin}/pagar/${selected.value.payToken}` : '')

// The detail is split in tabs so nothing sits far below the fold. It opens where the invoice needs attention.
type Tab = 'charge' | 'invoice' | 'payments'
const tabs: [Tab, string][] = [['charge', 'Cobro'], ['invoice', 'Factura'], ['payments', 'Pagos']]
const tab = ref<Tab>('charge')
const panel = ref<HTMLElement>()
const tabFor = (i: Invoice): Tab => i.refundDueCents ? 'payments' : remaining(i) > 0 && !i.cancel ? 'charge' : 'invoice'
watch(selectedId, async (id, before) => {
  const invoice = invoices.value.find((i) => i.id === id)
  if (!invoice || id === before) return
  tab.value = tabFor(invoice)
  await nextTick()
  // On narrow screens the panel sits above the list: bring it into view.
  if (panel.value && !matchMedia('(min-width: 1000px)').matches) {
    panel.value.scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  }
})
function moveTab(event: KeyboardEvent) {
  const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
  if (!step) return
  const next = tabs[(tabs.findIndex(([key]) => key === tab.value) + step + tabs.length) % tabs.length][0]
  tab.value = next
  nextTick(() => document.getElementById(`tab-${next}`)?.focus())
}

// The settle: an invoice that becomes paid while on screen flashes green once.
const arrived = ref(false)
const fresh = ref(new Set<string>()) // invoices that appeared after the first load, such as one just created
const settled = ref(new Set<string>())
const lastStatus = new Map<string, string>()
function trackSettles(list: Invoice[]) {
  for (const i of list) {
    const before = lastStatus.get(i.id)
    if (!before && arrived.value) {
      fresh.value = new Set(fresh.value).add(i.id)
      setTimeout(() => { const next = new Set(fresh.value); next.delete(i.id); fresh.value = next }, 600)
    }
    if (before && before !== i.status && (i.status === 'paid' || i.status === 'partial' || i.status === 'overpaid')) {
      settled.value = new Set(settled.value).add(i.id)
      setTimeout(() => { const next = new Set(settled.value); next.delete(i.id); settled.value = next }, 1700)
    }
    lastStatus.set(i.id, i.status)
  }
}

onUnmounted(onSnapshot(
  query(collection(db, 'businesses', props.bid, 'invoices'), orderBy('createdAt', 'desc'), limit(100)),
  (snap) => {
    invoices.value = snap.docs.map((d) => ({ id: d.id, ...d.data() }) as Invoice)
    trackSettles(invoices.value)
    if (!loaded.value) setTimeout(() => { arrived.value = true }, 600)
    loaded.value = true
    error.value = ''
  },
  () => { error.value = 'Se perdió la conexión con el tablero. Recarga la página.' },
))

// Which button is waiting on the server; it shows a spinner while the rest are disabled.
const pending = ref('')
// Creating an invoice takes two calls; the button says which one is running.
const creating = ref<'' | 'stamp' | 'qr'>('')
async function run(action: () => Promise<void>, key = '') {
  error.value = notice.value = ''
  busy.value = true
  pending.value = key
  try { await action() } catch (e) {
    error.value = e instanceof Error ? e.message : 'No pudimos completar la operación.'
  } finally { busy.value = false; pending.value = ''; creating.value = '' }
}

const post = <T,>(path: string, body?: unknown) => api<T>(path, {
  method: 'POST',
  ...(body ? { body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } } : {}),
})

const charge = (id: string) => run(async () => {
  selectedId.value = id
  await post(`/invoices/${id}/qr`)
}, 'qr')

const create = () => run(async () => {
  const totalCents = parseCents(form.value.total)
  if (totalCents === null) throw new Error('Escribe un monto válido, por ejemplo 150.00')
  const { legalName, taxId, taxSystem, zip, use, email, phone, concept, dueDate, consent } = form.value
  creating.value = 'stamp'
  const { id, mail } = await post<{ id: string; mail: string | null }>('/invoices', {
    customer: {
      legalName, taxId: taxId.trim().toUpperCase(), taxSystem, zip, use,
      ...(email.trim() ? { email } : {}), ...(phone.trim() ? { phone: phone.trim() } : {}),
    },
    concept, totalCents, dueDate, contactConsent: consent,
  })
  form.value = emptyForm()
  formOpen.value = false
  selectedId.value = id
  pushPhone.value = phone.trim()
  creating.value = 'qr'
  await post(`/invoices/${id}/qr`)
  if (mail === 'sent') notice.value = `Factura enviada a ${email.trim()}.`
  else if (mail) notice.value = 'La factura se creó, pero el correo no se pudo enviar. Puedes reenviarlo desde el detalle.'
}, 'create')

const sendPush = (id: string) => run(async () => {
  const number = pushPhone.value.replace(/\D/g, '')
  if (!/^\d{10}$/.test(number)) throw new Error('Escribe un celular de 10 dígitos')
  await post(`/invoices/${id}/push`, { phone: number, consent: pushConsent.value })
  pushConsent.value = false
  notice.value = props.simulated ? 'Solicitud simulada: ningún celular la recibe.' : 'Solicitud enviada. Tu cliente la verá en la app de su banco.'
}, 'push')
const openPanel = (id: string) => {
  selectedId.value = id
  pushPhone.value = invoices.value.find((i) => i.id === id)?.customer?.phone ?? ''
}

const check = (id: string) => run(async () => {
  const { recorded } = await post<{ recorded: number }>(`/invoices/${id}/sync`)
  notice.value = recorded ? 'Pago encontrado.' : 'Aún no hay pagos nuevos.'
}, 'check')

const simulate = (id: string, kind: 'full' | 'partial' | 'again' | 'late' | 'push') => run(async () => {
  await post(`/invoices/${id}/simulate-payment`, { kind })
  notice.value = 'Pago simulado registrado.'
}, `sim-${kind}`)

const copy = () => run(async () => {
  await navigator.clipboard.writeText(payUrl.value)
  notice.value = 'Enlace copiado.'
})
</script>

<template>
  <section v-if="loaded && invoices.length" class="summary" aria-label="Resumen">
    <dl class="totals">
      <div><dt>Por cobrar</dt><dd class="num">{{ money(due) }}</dd></div>
      <div><dt>Vencido</dt><dd class="num" :class="{ error: overdueCents }">{{ money(overdueCents) }}</dd></div>
      <div><dt>Cobrado hoy</dt><dd class="num">{{ money(paidToday) }}</dd></div>
      <div><dt>Recibido</dt><dd class="num">{{ money(received) }}</dd></div>
    </dl>
    <dl v-if="avgCollection || excess || refundDue" class="minor">
      <div v-if="avgCollection"><dt>Tiempo promedio de cobro</dt><dd class="num">{{ avgCollection }}</dd></div>
      <div v-if="excess"><dt>Pagado de más</dt><dd class="num error">{{ money(excess) }}</dd></div>
      <div v-if="refundDue"><dt>Por devolver</dt><dd class="num error">{{ money(refundDue) }}</dd></div>
    </dl>
  </section>
  <p v-if="invoices.length === 100" class="muted">Los totales consideran las últimas 100 facturas.</p>

  <Teleport defer to="#page-actions">
  <div v-if="loaded && invoices.length" class="toolbar">
    <button class="btn" :class="{ primary: !formOpen }" type="button" aria-controls="new-invoice" :aria-expanded="formOpen" @click="formOpen = !formOpen">
      {{ formOpen ? 'Ocultar formulario' : 'Nueva factura' }}
    </button>
  </div>
  </Teleport>
  <div class="fold" :class="{ open: showForm }" :inert="!showForm">
  <div class="fold-inner">
  <form id="new-invoice" class="new" aria-label="Nueva factura" @submit.prevent="create">
    <fieldset>
      <legend>Cliente <button class="link" type="button" @click="Object.assign(form, testCustomer, ownEmail ? { email: ownEmail } : {})">Usar cliente de prueba del SAT</button></legend>
      <label class="wide">Razón social <input v-model="form.legalName" required maxlength="254" autocomplete="off" placeholder="Sin «S.A. de C.V.»" /></label>
      <label>RFC <input v-model="form.taxId" required maxlength="13" autocomplete="off" class="num caps" pattern="[A-Za-zÑñ&]{3,4}[0-9]{6}[A-Za-z0-9]{3}" title="12 o 13 caracteres, por ejemplo EKU9003173C9" /></label>
      <label>Código postal fiscal <input v-model="form.zip" required inputmode="numeric" maxlength="5" pattern="[0-9]{5}" autocomplete="off" class="num" /></label>
      <label class="wide">Régimen fiscal
        <select v-model="form.taxSystem" required><option v-for="[code, text] in taxSystems" :key="code" :value="code">{{ code }} · {{ text }}</option></select>
      </label>
      <label>Uso del CFDI
        <select v-model="form.use" required><option v-for="[code, text] in uses" :key="code" :value="code">{{ code }} · {{ text }}</option></select>
      </label>
      <label>Celular (opcional) <input v-model="form.phone" type="tel" inputmode="numeric" maxlength="10" pattern="[0-9]{10}" autocomplete="off" class="num" title="10 dígitos, sin lada internacional" /></label>
      <label class="wide">Correo (opcional) <input v-model="form.email" type="email" maxlength="254" autocomplete="off" :aria-describedby="ownEmail !== null ? 'mail-rule' : undefined" />
        <small v-if="ownEmail !== null" id="mail-rule" class="muted">En esta cuenta solo puede ser tu propio correo{{ ownEmail ? ` (${ownEmail})` : '' }}.</small>
      </label>
      <label v-if="hasContact" class="consent wide">
        <input v-model="form.consent" type="checkbox" required />
        <span>Mi cliente aceptó recibir su factura, cobros y recordatorios en este correo o celular, y puede consultar el
          <a :href="privacyUrl" target="_blank" rel="noopener">aviso de privacidad</a>.</span>
      </label>
    </fieldset>
    <fieldset>
      <legend>Venta</legend>
      <label class="wide">Concepto <input v-model="form.concept" required maxlength="40" autocomplete="off" /></label>
      <label>Fecha límite de pago <input v-model="form.dueDate" type="date" required class="num" :aria-describedby="form.dueDate && form.dueDate < today ? 'due-past' : undefined" />
        <small v-if="form.dueDate && form.dueDate < today" id="due-past" class="muted">La fecha ya pasó: la factura nacerá vencida.</small>
      </label>
      <label>Monto con IVA (MXN) <input v-model="form.total" required inputmode="decimal" placeholder="0.00" autocomplete="off" class="num" /></label>
      <button class="btn primary" :disabled="busy" :aria-busy="pending === 'create'">{{ creating === 'stamp' ? 'Timbrando factura…' : creating === 'qr' ? 'Generando QR…' : 'Facturar y cobrar' }}</button>
    </fieldset>
    <p class="muted privacy">Clavis usa los datos de tu cliente para timbrar su factura, cobrarle por CoDi y enviarle
      comprobantes y recordatorios, conforme al <a :href="privacyUrl">aviso de privacidad</a>.</p>
  </form>
  </div>
  </div>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <p v-if="notice" role="status">{{ notice }}</p>
  <p v-if="!loaded && !error">Cargando…</p>

  <div class="work" :class="{ open: selected }">
    <section v-if="selected" ref="panel" class="panel rise" aria-label="Detalle de la factura">
      <header class="phead">
        <h2>Factura <span class="num">{{ selected.folio }}</span></h2>
        <span :key="state(selected)[0]" class="tag stamp" :class="state(selected)[0]" role="status">{{ state(selected)[1] }}</span>
        <button class="close" type="button" aria-label="Cerrar detalle" @click="selectedId = ''">
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" /></svg>
        </button>
      </header>
      <p v-if="dueText(selected)" :class="{ error: overdue(selected) }">{{ dueText(selected) }}</p>
      <p>{{ selected.customerName }}<br><span class="muted">{{ selected.concept }}</span></p>
      <p><strong class="num">{{ money(selected.paidCents) }}</strong> de <span class="num">{{ money(selected.totalCents) }}</span></p>
      <p v-if="selected.refundDueCents" class="error"><strong class="num">{{ money(selected.refundDueCents) }}</strong> por devolver.
        <button v-if="tab !== 'payments'" class="link" type="button" @click="tab = 'payments'">Ver datos para la transferencia</button></p>
      <div class="tabs" role="tablist" aria-label="Secciones de la factura" @keydown="moveTab">
        <button v-for="[key, text] in tabs" :id="`tab-${key}`" :key="key" type="button" role="tab" :aria-selected="tab === key"
          :aria-controls="`pane-${key}`" :tabindex="tab === key ? 0 : -1" @click="tab = key">
          {{ text }}<span v-if="key === 'payments' && selected.refundDueCents" class="dot" aria-label="con devolución pendiente"></span>
        </button>
      </div>
      <div :id="`pane-${tab}`" :key="`${selected.id}-${tab}`" class="pane fade" role="tabpanel" :aria-labelledby="`tab-${tab}`">
        <template v-if="tab === 'charge'">
        <div v-if="!selected.activeCharge && (pending === 'qr' || creating === 'qr')" class="qr-wait" role="status">
          <span class="spinner" aria-hidden="true"></span>Generando el QR de cobro…
        </div>
        <template v-if="selected.activeCharge">
          <QrCode class="qr" :value="selected.activeCharge.qrString" :label="simulated ? 'QR de simulación, no es un cobro' : undefined" />
          <p v-if="simulated" class="sim">Simulación, no es un cobro</p>
          <p class="muted">Cobro de {{ money(selected.activeCharge.amountCents) }} · QR <code>{{ selected.activeCharge.id }}</code></p>
        </template>
        <div class="actions">
          <button v-if="chargeable && !hasLiveQr" class="btn primary" :disabled="busy" :aria-busy="pending === 'qr'" @click="charge(selected.id)">{{ pending === 'qr' ? 'Generando QR…' : 'Generar QR' }}</button>
          <template v-if="simulated">
            <template v-if="hasLiveQr">
              <button class="btn primary" :disabled="busy" :aria-busy="pending === 'sim-full'" @click="simulate(selected.id, 'full')">Simular pago</button>
              <button v-if="selected.totalCents - selected.paidCents > 1" class="btn" :disabled="busy" :aria-busy="pending === 'sim-partial'" @click="simulate(selected.id, 'partial')">Simular pago parcial</button>
            </template>
            <button v-if="selected.status === 'paid'" class="btn" :disabled="busy" :aria-busy="pending === 'sim-again'" @click="simulate(selected.id, 'again')">Simular pago doble</button>
            <button v-if="selected.cancel && !selected.refundDueCents" class="btn" :disabled="busy" :aria-busy="pending === 'sim-late'" @click="simulate(selected.id, 'late')">Simular pago después de cancelar</button>
          </template>
          <button v-else class="btn" :disabled="busy" :aria-busy="pending === 'check'" @click="check(selected.id)">{{ pending === 'check' ? 'Revisando…' : 'Revisar pago' }}</button>
          <div class="share">
            <button class="btn" :disabled="busy" @click="copy">Copiar enlace</button>
            <a class="btn" :href="payUrl" target="_blank" rel="noopener">Pantalla de pago</a>
          </div>
        </div>
        <section v-if="chargeable || push" class="push" aria-label="Cobro al celular">
          <h3>Cobro al celular</h3>
          <template v-if="pushLive && push">
            <p role="status"><strong>Esperando respuesta</strong> de {{ masked(push.phone) }} por <span class="num">{{ money(push.amountCents) }}</span> · vence a las {{ time.format(push.expiresAt.toDate()) }}</p>
            <p class="muted">{{ simulated ? 'Simulación: ningún celular recibió la solicitud.' : 'Tu cliente la acepta en la app de su banco y el pago se concilia solo.' }}</p>
            <button v-if="simulated" class="btn primary" :disabled="busy" :aria-busy="pending === 'sim-push'" @click="simulate(selected.id, 'push')">Simular que el cliente acepta</button>
          </template>
          <p v-else-if="push?.status === 'paid'">Pagada desde el celular {{ masked(push.phone) }}.</p>
          <p v-else-if="push" class="muted">La solicitud a {{ masked(push.phone) }} venció sin respuesta.</p>
          <form v-if="chargeable && !pushLive" class="pushform" @submit.prevent="sendPush(selected.id)">
            <label>Celular del cliente <input v-model="pushPhone" type="tel" inputmode="numeric" maxlength="10" required pattern="[0-9]{10}" autocomplete="off" class="num" /></label>
          <label v-if="newPushPhone && pushPhone" class="consent">
            <input v-model="pushConsent" type="checkbox" required />
            <span>Mi cliente aceptó recibir solicitudes de pago en este celular.</span>
          </label>
            <button class="btn" :disabled="busy" :aria-busy="pending === 'push'">{{ pending === 'push' ? 'Enviando…' : push ? 'Enviar otra solicitud' : 'Enviar solicitud de pago' }}</button>
          </form>
        </section>
        <ReminderPanel :invoice="selected" :open="remaining(selected) > 0" :today="today" />
        <p v-if="!selected.activeCharge && !chargeable && !push" class="muted">Esta factura ya no tiene saldo por cobrar.</p>
        </template>
        <FiscalDetail v-else :bid="bid" :invoice="selected" :own-email="ownEmail" :part="tab === 'invoice' ? 'invoice' : 'payments'" />
      </div>
    </section>

    <section v-if="loaded" class="list" aria-label="Facturas">
      <div v-if="!invoices.length" class="empty">
        <h2>Aún no hay facturas.</h2>
        <p class="muted">Crea la primera con el formulario y aparecerá aquí con su QR.</p>
      </div>
      <template v-else>
        <div class="filters" role="group" aria-label="Filtrar por estado">
          <button v-for="[key, text] in filters" :key="key" type="button" :aria-pressed="filter === key" @click="filter = key">{{ text }} <span class="num">{{ count(key) }}</span></button>
        </div>
        <p v-if="!shown.length" class="empty">Ninguna factura con este estado.</p>
        <table v-else>
          <thead><tr><th scope="col">Folio</th><th scope="col">Cliente</th><th scope="col" class="amt">Total</th><th scope="col" class="amt">Pagado</th><th scope="col">Estado</th></tr></thead>
          <tbody>
            <tr v-for="(i, n) in shown" :key="i.id" class="row" :style="arrived ? undefined : { animationDelay: `${Math.min(n, 8) * 30}ms` }" :class="{ on: i.id === selectedId, settled: settled.has(i.id), rise: !settled.has(i.id) && (!arrived || fresh.has(i.id)) }">
              <td class="fol"><button class="link num" :aria-label="`Ver factura ${i.folio}`" @click="openPanel(i.id)">{{ i.folio }}</button></td>
              <td class="who">{{ i.customerName }}<br><span class="muted">{{ i.concept }}<template v-if="dueText(i)"> · <span :class="{ error: overdue(i) }">{{ dueText(i).toLowerCase() }}</span></template></span></td>
              <td class="amt num">{{ money(i.totalCents) }}</td>
              <td class="amt num paidcol">{{ money(i.paidCents) }}</td>
              <td class="st"><span :key="state(i)[0]" class="tag" :class="[state(i)[0], { stamp: settled.has(i.id) }]">{{ state(i)[1] }}</span></td>
            </tr>
          </tbody>
        </table>
      </template>
    </section>
  </div>
</template>

<style scoped>
.summary { display: grid; gap: .75rem; }
.totals { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem 1.5rem; margin: 0; }
.totals > div, .minor > div { min-width: 0; }
.totals dt, .minor dt { color: var(--muted); }
.totals dd { margin: 0; font-size: clamp(1.25rem, 5vw, 1.6rem); font-weight: 600; }
.minor { display: flex; flex-wrap: wrap; gap: .25rem 2rem; margin: 0; padding-top: .75rem; border-top: 1px solid var(--line); }
.minor > div { display: flex; gap: .5rem; align-items: baseline; }
.minor dd { margin: 0; font-weight: 600; }
.toolbar { display: flex; justify-content: flex-end; }
/* The form folds with a grid-row transition, so its height animates without measuring it */
.fold { display: grid; grid-template-rows: minmax(0, 0fr); opacity: 0; transition: grid-template-rows .32s var(--ease-out), margin .32s var(--ease-out), opacity .2s ease-out; }
.fold.open { grid-template-rows: minmax(0, 1fr); opacity: 1; }
.fold-inner { min-height: 0; overflow: hidden; }
.fold:not(.open) { align-self: start; margin-block-start: -1.25rem; } /* closed, it gives back the page gap it sits in */
.new { display: grid; gap: 1.25rem; padding: 1.25rem; background: var(--wash); }
fieldset { display: grid; gap: 1rem; margin: 0; padding: 0; border: 0; min-width: 0; }
legend { display: flex; flex-wrap: wrap; align-items: center; gap: .25rem 1rem; padding: 0 0 .75rem; font-weight: 600; }
legend .link { font-weight: 500; }
.caps { text-transform: uppercase; }
.privacy { font-size: .875rem; }
.work { display: grid; gap: 1.25rem; align-items: start; } .work > * { min-width: 0; }
.panel { display: grid; gap: 1rem; padding: 1.25rem; background: var(--card); border: 1px solid var(--line); }
.phead { display: flex; align-items: center; gap: .75rem; }
.phead h2 { font-size: 1.3rem; }
.close { display: grid; place-items: center; width: 44px; height: 44px; margin: -10px -10px -10px auto; color: var(--muted); background: none; border: 0; border-radius: 4px; cursor: pointer; transition: background-color .18s, color .18s; }
.close:hover { color: var(--navy); background: var(--wash); }
.qr { justify-self: center; border: 1px solid var(--line); }
.tabs { display: flex; gap: 4px; margin-inline: -1.25rem; padding-inline: 1.25rem; border-bottom: 1px solid var(--line); }
.tabs button { position: relative; display: inline-flex; align-items: center; gap: .4rem; min-height: 44px; padding: 0 .75rem; font: 500 .95rem var(--sans); color: var(--muted); background: none; border: 0; cursor: pointer; transition: color .18s; }
.tabs button::after { content: ''; position: absolute; inset: auto .75rem -1px; height: 2px; background: var(--navy); transform: scaleX(0); transition: transform .25s var(--ease-out); }
.tabs button:hover { color: var(--navy); }
.tabs [aria-selected='true'] { color: var(--navy); font-weight: 600; }
.tabs [aria-selected='true']::after { transform: scaleX(1); }
.dot { width: 8px; height: 8px; background: var(--bad); border-radius: 50%; }
.pane { display: grid; gap: 1rem; } .pane > * { min-width: 0; }
.qr-wait { display: grid; justify-items: center; align-content: center; gap: .75rem; aspect-ratio: 1; width: min(100%, 260px); justify-self: center; color: var(--muted); background: var(--bg); border: 1px dashed var(--field); }
.spinner { width: 28px; height: 28px; border: 3px solid var(--navy); border-right-color: transparent; border-radius: 50%; animation: spin .8s linear infinite; }
@media (prefers-reduced-motion: reduce) { .spinner { animation-duration: 1.6s; } }
.sim { padding: .25rem .75rem; justify-self: center; font-weight: 600; color: var(--warn); background: var(--warn-bg); }
.actions { display: grid; gap: .5rem; }
.share { display: grid; grid-template-columns: repeat(auto-fit, minmax(10rem, 1fr)); gap: .5rem; }
.push { display: grid; gap: .6rem; padding: .75rem; background: var(--bg); }
.push h3 { font-size: 1rem; }
.pushform { display: grid; gap: .5rem; }
.consent { display: flex; align-items: flex-start; gap: .6rem; font-weight: 400; line-height: 1.45; }
.consent input { flex: none; width: 1.25rem; height: 1.25rem; min-height: 0; margin-top: .1rem; }
.list { background: var(--card); border: 1px solid var(--line); }
.empty { padding: 2.5rem 1.25rem; display: grid; gap: .5rem; }
/* One scrollable row instead of wrapping onto several lines on narrow screens */
.filters { display: flex; gap: 4px; padding: 8px; overflow-x: auto; scrollbar-width: thin; border-bottom: 1px solid var(--line); }
.filters button { flex: none; min-height: 44px; padding: 0 .75rem; white-space: nowrap; font: 500 .95rem var(--sans); color: var(--muted); background: none; border: 0; border-radius: 4px; cursor: pointer; }
.filters button:hover { background: var(--bg); }
.filters [aria-pressed='true'] { color: var(--navy); background: var(--wash); font-weight: 600; }
table { width: 100%; border-collapse: collapse; } thead { display: none; }
/* Narrow screens: the customer gets the full width, amount and state share the line below */
tr { display: grid; grid-template-columns: 44px minmax(0, 1fr) auto; grid-template-areas: "fol who who" "fol amt st"; gap: .35rem .75rem; align-items: center; padding: .75rem 1rem; border-bottom: 1px solid var(--line); }
tbody tr:last-child { border-bottom: 0; } tr.on { background: var(--bg); } tr.on .fol .link { font-weight: 700; }
.fol { grid-area: fol; align-self: start; } .fol .link { min-width: 44px; text-align: left; } .who { grid-area: who; } .amt { grid-area: amt; text-align: left; } .paidcol { display: none; } .st { grid-area: st; text-align: right; }
td, th { padding: 0; }
@media (min-width: 760px) {
  fieldset { grid-template-columns: repeat(4, minmax(0, 1fr)); align-items: end; }
  .totals { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .wide { grid-column: span 2; }
  thead { display: table-header-group; } tr { display: table-row; }
  .fol { vertical-align: middle; }
  td, th { padding: .6rem 1rem; text-align: left; border-bottom: 1px solid var(--line); } th { font-size: .9rem; color: var(--muted); font-weight: 500; }
  .amt { text-align: right; } .paidcol { display: table-cell; } .st { text-align: left; }
}
@media (min-width: 1000px) {
  .work.open { grid-template-columns: minmax(0, 1fr) 360px; }
  .work.open .list { grid-column: 1; grid-row: 1; }
  /* The detail stays in view while the list scrolls, and scrolls on its own when long */
  .work.open .panel { grid-column: 2; grid-row: 1; position: sticky; top: 16px; max-height: calc(100dvh - 32px); overflow-y: auto; overscroll-behavior: contain; scrollbar-width: thin; }
}
</style>
