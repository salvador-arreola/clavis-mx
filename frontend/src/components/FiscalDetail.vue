<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { collection, onSnapshot, query, where, type Timestamp, type Unsubscribe } from 'firebase/firestore'
import { db } from '../lib/db'
import { money } from '../lib/money'
import { api, download } from '../lib/session'

export interface Mail { status: 'sent' | 'failed'; to: string; error?: string; at: Timestamp }
export interface Cfdi { id: string; status: string; uuid: string | null; series: string | null; folio: number | null; cancellationStatus?: string }
interface Payment {
  id: string; amountCents: number; appliedCents: number; paidAt: Timestamp; source: string; trackingKey: string | null
  rep: (Partial<Cfdi> & { status: string; error?: string }) | null
  refund?: { status: 'due' | 'sent'; amountCents: number; reason: 'canceled' | 'overpaid'; trackingKey?: string; sentAt?: Timestamp }
  payer?: { clabe?: string; bankCode?: number | string } | null
  mail?: Mail | null
}

// First three digits of a CLABE identify the bank (Banxico's SPEI participants, the common ones).
const banks: Record<string, string> = {
  '002': 'Banamex', '012': 'BBVA', '014': 'Santander', '021': 'HSBC', '030': 'BanBajío', '036': 'Inbursa',
  '042': 'Mifel', '044': 'Scotiabank', '058': 'Banregio', '059': 'Invex', '062': 'Afirme', '072': 'Banorte',
  '106': 'Bank of America', '127': 'Banco Azteca', '130': 'Compartamos', '137': 'BanCoppel', '638': 'Nu México',
  '646': 'STP', '722': 'Mercado Pago',
}

const props = defineProps<{
  bid: string
  invoice: {
    id: string; folio: number; paidCents: number; cfdi?: Cfdi | null; cancel?: { status: string } | null
    customer?: { email?: string }; mail?: Mail | null; cancelMail?: Mail | null
  }
  ownEmail: string | null
  // Which half to show: the invoice itself (CFDI, email, cancellation) or its payments and refunds
  part: 'invoice' | 'payments'
}>()

const payments = ref<Payment[]>([])
const error = ref('')
const notice = ref('')
const busy = ref(false)
const pending = ref('') // the button waiting on the server
const confirming = ref(false)
const motive = ref<'02' | '03'>('03')
const trackingKeys = ref<Record<string, string>>({})
const mailTo = ref('')
const mailConsent = ref(false)
// A new address needs the customer's consent (pey's terms; the server checks it too).
const newAddress = computed(() => !!mailTo.value.trim() && mailTo.value.trim().toLowerCase() !== (props.invoice.customer?.email ?? '').toLowerCase())
const date = new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short' })

const cfdi = computed(() => props.invoice.cfdi)
const cancel = computed(() => props.invoice.cancel)
const name = (doc: Partial<Cfdi>) => doc.series && doc.folio ? `${doc.series}-${doc.folio}` : ''
const cfdiLabel = computed(() => {
  if (cancel.value?.status === 'accepted' || cfdi.value?.status === 'canceled') return 'Cancelada ante el SAT'
  if (cancel.value) return 'Cancelación en proceso'
  return cfdi.value?.status === 'valid' ? 'Timbrada' : 'Timbrando…'
})
const downloadable = (doc?: Partial<Cfdi> | null) => !!doc && (doc.status === 'valid' || doc.status === 'canceled')
const canCancel = computed(() => cfdi.value?.status === 'valid' && !cancel.value && props.invoice.paidCents === 0)
const needsRefresh = computed(() => cfdi.value?.status === 'pending' || ['requested', 'pending', 'verifying'].includes(cancel.value?.status ?? '')
  || payments.value.some((p) => ['queued', 'failed', 'pending'].includes(p.rep?.status ?? ''))
  || props.invoice.cancelMail?.status === 'failed')

let stop: Unsubscribe | undefined
watch(() => props.invoice.id, (id) => {
  stop?.()
  payments.value = []
  confirming.value = false
  mailTo.value = props.invoice.customer?.email ?? props.ownEmail ?? ''
  error.value = notice.value = ''
  stop = onSnapshot(
    query(collection(db, 'businesses', props.bid, 'payments'), where('invoiceId', '==', id)),
    (snap) => {
      payments.value = snap.docs.map((d) => ({ id: d.id, ...d.data() }) as Payment)
        .sort((a, b) => a.paidAt.toMillis() - b.paidAt.toMillis())
    },
    () => { error.value = 'No pudimos cargar los pagos de esta factura.' },
  )
}, { immediate: true })
onUnmounted(() => stop?.())

async function run(action: () => Promise<void>, key = '') {
  error.value = notice.value = ''
  busy.value = true
  pending.value = key
  try { await action() } catch (e) {
    error.value = e instanceof Error ? e.message : 'No pudimos completar la operación.'
  } finally { busy.value = false; pending.value = '' }
}

const save = (path: string) => run(() => download(path), path)
const refresh = () => run(async () => {
  await api(`/invoices/${props.invoice.id}/cfdi/refresh`, { method: 'POST' })
  notice.value = 'Estado fiscal actualizado.'
}, 'refresh')
const confirmCancel = () => run(async () => {
  const { cancel: result } = await api<{ cancel: { status: string } | null }>(`/invoices/${props.invoice.id}/cancel`, {
    method: 'POST', body: JSON.stringify({ motive: motive.value }), headers: { 'Content-Type': 'application/json' },
  })
  confirming.value = false
  notice.value = result?.status === 'accepted' ? 'Factura cancelada ante el SAT.'
    : 'Cancelación enviada. El cliente debe aceptarla; revisa el estado más tarde.'
}, 'cancel')

function repText(p: Payment) {
  if (p.refund?.reason === 'canceled') return 'Llegó después de cancelar: no se concilia ni lleva complemento'
  if (!p.rep) return p.appliedCents === 0 ? 'Pago de más: sin complemento' : 'Sin complemento'
  switch (p.rep.status) {
    case 'valid': return `Complemento ${name(p.rep)}`
    case 'canceled': return `Complemento ${name(p.rep)} cancelado`
    case 'failed': return `El complemento falló: ${p.rep.error ?? 'sin detalle'}`
    default: return 'Complemento en proceso…'
  }
}

const bank = (p: Payment) => {
  const clabe = p.payer?.clabe
  return clabe ? banks[clabe.slice(0, 3)] ?? `Banco con clave ${clabe.slice(0, 3)}` : ''
}
const refundReason = (p: Payment) => p.refund?.reason === 'overpaid' ? 'Pagado de más' : 'Pagado después de cancelar'

const copyClabe = (clabe: string) => run(async () => {
  await navigator.clipboard.writeText(clabe)
  notice.value = 'CLABE copiada.'
})
const canEmail = computed(() => cfdi.value?.status === 'valid' && !cancel.value)
const sendEmail = () => run(async () => {
  const email = mailTo.value.trim()
  await api(`/invoices/${props.invoice.id}/email`, {
    method: 'POST', body: JSON.stringify(email && email !== props.invoice.customer?.email ? { email, consent: mailConsent.value } : {}),
    headers: { 'Content-Type': 'application/json' },
  })
  notice.value = `Factura enviada a ${email}.`
  mailConsent.value = false
}, 'email')
const mailText = (mail: Mail) => mail.status === 'sent'
  ? `Enviada a ${mail.to} · ${date.format(mail.at.toDate())}`
  : `No se pudo enviar a ${mail.to}: ${mail.error ?? 'sin detalle'}`

const registerRefund = (p: Payment) => run(async () => {
  await api(`/payments/${p.id}/refund`, {
    method: 'POST', body: JSON.stringify({ trackingKey: (trackingKeys.value[p.id] ?? '').trim() }),
    headers: { 'Content-Type': 'application/json' },
  })
  notice.value = 'Devolución registrada.'
}, `refund-${p.id}`)
</script>

<template>
  <div class="fiscal">
    <template v-if="part === 'invoice'">
    <h3>Factura electrónica</h3>
    <template v-if="cfdi">
      <p><strong class="num">{{ name(cfdi) || 'Sin folio aún' }}</strong> · {{ cfdiLabel }}</p>
      <p v-if="cfdi.uuid" class="uuid"><span class="muted">UUID</span> <code>{{ cfdi.uuid }}</code></p>
      <div v-if="downloadable(cfdi)" class="files">
        <button class="btn" :disabled="busy" :aria-busy="pending === `/invoices/${invoice.id}/cfdi.pdf`" @click="save(`/invoices/${invoice.id}/cfdi.pdf`)">PDF</button>
        <button class="btn" :disabled="busy" :aria-busy="pending === `/invoices/${invoice.id}/cfdi.xml`" @click="save(`/invoices/${invoice.id}/cfdi.xml`)">XML</button>
      </div>
    </template>
    <p v-else class="muted">Esta factura se creó antes de la facturación electrónica.</p>

    <template v-if="canEmail || invoice.mail || invoice.cancelMail">
      <h3>Correo al cliente</h3>
      <p v-if="invoice.mail" :class="{ error: invoice.mail.status === 'failed' }">{{ mailText(invoice.mail) }}</p>
      <p v-if="invoice.cancelMail" :class="{ error: invoice.cancelMail.status === 'failed' }">Aviso de cancelación: {{ mailText(invoice.cancelMail) }}</p>
      <p v-else class="muted">Sin enviar. El correo lleva la factura y el enlace para pagarla con CoDi.</p>
      <form v-if="canEmail" class="mail" @submit.prevent="sendEmail">
        <label>Correo <input v-model="mailTo" type="email" required maxlength="254" autocomplete="off" /></label>
        <label v-if="newAddress" class="consent">
          <input v-model="mailConsent" type="checkbox" required />
          <span>Mi cliente aceptó recibir su factura y avisos en este correo.</span>
        </label>
        <button class="btn" :disabled="busy" :aria-busy="pending === 'email'">{{ pending === 'email' ? 'Enviando…' : invoice.mail ? 'Reenviar' : 'Enviar por correo' }}</button>
      </form>
    </template>

    </template>

    <template v-if="part === 'payments'">
    <h3>Pagos y complementos</h3>
    <p v-if="!payments.length" class="muted">Sin pagos todavía. Cada pago genera su complemento de pago (REP) al instante.</p>
    <ol v-else class="pays">
      <li v-for="p in payments" :key="p.id">
        <p><strong class="num">{{ money(p.amountCents) }}</strong> <span class="muted">· {{ date.format(p.paidAt.toDate()) }}</span></p>
        <p :class="{ error: p.rep?.status === 'failed' || p.refund }">{{ repText(p) }}</p>
        <p v-if="p.mail" class="muted" :class="{ error: p.mail.status === 'failed' }">{{ p.mail.status === 'sent' ? `Recibo enviado a ${p.mail.to}` : `El recibo no se pudo enviar: ${p.mail.error}` }}</p>
        <div v-if="downloadable(p.rep)" class="files">
          <button class="btn" :disabled="busy" :aria-busy="pending === `/payments/${p.id}/rep.pdf`" @click="save(`/payments/${p.id}/rep.pdf`)">PDF</button>
          <button class="btn" :disabled="busy" :aria-busy="pending === `/payments/${p.id}/rep.xml`" @click="save(`/payments/${p.id}/rep.xml`)">XML</button>
        </div>
        <div v-if="p.refund?.status === 'due'" class="refund">
          <p><strong>{{ refundReason(p) }}: devuelve {{ money(p.refund.amountCents) }}</strong></p>
          <p class="muted">pey no puede regresar el dinero: haz una transferencia SPEI desde tu banca y registra aquí su clave de rastreo.</p>
          <dl class="spei">
            <template v-if="p.payer?.clabe">
              <dt>CLABE de origen</dt>
              <dd><code>{{ p.payer.clabe }}</code> <button class="link" type="button" @click="copyClabe(p.payer.clabe)">Copiar</button></dd>
              <dt>Banco</dt><dd>{{ bank(p) }}</dd>
            </template>
            <template v-else><dt>Cuenta de origen</dt><dd>pey no la envió: búscala en tu banco con la clave de rastreo del pago.</dd></template>
            <dt>Monto</dt><dd class="num">{{ money(p.refund.amountCents) }}</dd>
            <dt>Concepto sugerido</dt><dd>Devolución factura {{ invoice.folio }}</dd>
            <template v-if="p.trackingKey"><dt>Rastreo del pago original</dt><dd><code>{{ p.trackingKey }}</code></dd></template>
          </dl>
          <form class="send" @submit.prevent="registerRefund(p)">
            <label>Clave de rastreo de tu transferencia
              <input v-model="trackingKeys[p.id]" required maxlength="30" pattern="[A-Za-z0-9]{1,30}" title="Solo letras y números, hasta 30" autocomplete="off" class="num caps" />
            </label>
            <button class="btn primary" :disabled="busy" :aria-busy="pending === `refund-${p.id}`">Registrar devolución</button>
          </form>
        </div>
        <div v-else-if="p.refund?.status === 'sent'" class="refund done">
          <p><strong>Devuelto {{ money(p.refund.amountCents) }}</strong> <span class="muted">· {{ p.refund.sentAt ? date.format(p.refund.sentAt.toDate()) : '' }}</span></p>
          <p>Clave de rastreo <code>{{ p.refund.trackingKey }}</code></p>
          <p><a href="https://www.banxico.org.mx/cep/" target="_blank" rel="noopener">Consultar el comprobante en el CEP de Banxico</a></p>
        </div>
      </li>
    </ol>
    </template>

    <button v-if="needsRefresh" class="btn" :disabled="busy" :aria-busy="pending === 'refresh'" @click="refresh">Actualizar estado fiscal</button>

    <template v-if="part === 'invoice' && canCancel">
      <button v-if="!confirming" class="link" type="button" @click="confirming = true">Cancelar factura</button>
      <form v-else class="cancel" @submit.prevent="confirmCancel">
        <label>Motivo
          <select v-model="motive">
            <option value="03">03 · La venta no se realizó</option>
            <option value="02">02 · Se emitió con errores</option>
          </select>
        </label>
        <p class="muted">Se cancela ante el SAT y ya no se podrá cobrar. Si alguien paga un QR que ya tenía, el pago quedará marcado para devolución.</p>
        <div class="files">
          <button class="btn primary" :disabled="busy" :aria-busy="pending === 'cancel'">{{ pending === 'cancel' ? 'Cancelando ante el SAT…' : 'Confirmar cancelación' }}</button>
          <button class="btn" type="button" :disabled="busy" @click="confirming = false">No cancelar</button>
        </div>
      </form>
    </template>
    <p v-else-if="part === 'invoice' && cfdi?.status === 'valid' && !cancel && invoice.paidCents > 0" class="muted">
      Con pagos registrados no se puede cancelar desde aquí: primero se devuelve el dinero y se cancelan sus complementos.
    </p>

    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" role="status">{{ notice }}</p>
  </div>
</template>

<style scoped>
.fiscal { display: grid; gap: .75rem; }
.fiscal > * { min-width: 0; }
h3 { font-size: 1rem; }
h3:not(:first-child) { margin-top: .5rem; }
.uuid code { font-family: var(--mono); font-size: .85rem; overflow-wrap: anywhere; }
.files { display: flex; flex-wrap: wrap; gap: .5rem; }
.files .btn { flex: 1 1 6rem; }
.pays { display: grid; gap: .75rem; margin: 0; padding: 0; list-style: none; }
.pays li { display: grid; gap: .35rem; padding: .75rem; background: var(--bg); }
.cancel { display: grid; gap: .75rem; padding: .75rem; background: var(--wash); }
.refund { display: grid; gap: .5rem; padding: .75rem; background: var(--warn-bg); }
.refund.done { background: var(--paid-bg); }
.refund code { font-family: var(--mono); overflow-wrap: anywhere; }
.spei { display: grid; gap: .1rem; margin: 0; }
.spei dt { color: var(--muted); font-size: .875rem; } .spei dd { margin: 0 0 .4rem; min-width: 0; }
.send, .mail { display: grid; gap: .5rem; }
.consent { display: flex; align-items: flex-start; gap: .6rem; font-weight: 400; line-height: 1.45; }
.consent input { flex: none; width: 1.25rem; height: 1.25rem; min-height: 0; margin-top: .1rem; }
.caps { text-transform: uppercase; }
</style>
