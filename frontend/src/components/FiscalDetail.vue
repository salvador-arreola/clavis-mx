<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { collection, onSnapshot, query, where, type Timestamp, type Unsubscribe } from 'firebase/firestore'
import { db } from '../lib/db'
import { money } from '../lib/money'
import { api, download } from '../lib/session'

export interface Cfdi { id: string; status: string; uuid: string | null; series: string | null; folio: number | null; cancellationStatus?: string }
interface Payment {
  id: string; amountCents: number; appliedCents: number; paidAt: Timestamp; source: string
  rep: (Partial<Cfdi> & { status: string; error?: string }) | null
  refund?: { status: string; amountCents: number }
}

const props = defineProps<{
  bid: string
  invoice: { id: string; paidCents: number; cfdi?: Cfdi | null; cancel?: { status: string } | null }
}>()

const payments = ref<Payment[]>([])
const error = ref('')
const notice = ref('')
const busy = ref(false)
const confirming = ref(false)
const motive = ref<'02' | '03'>('03')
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
  || payments.value.some((p) => ['queued', 'failed', 'pending'].includes(p.rep?.status ?? '')))

let stop: Unsubscribe | undefined
watch(() => props.invoice.id, (id) => {
  stop?.()
  payments.value = []
  confirming.value = false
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

async function run(action: () => Promise<void>) {
  error.value = notice.value = ''
  busy.value = true
  try { await action() } catch (e) {
    error.value = e instanceof Error ? e.message : 'No pudimos completar la operación.'
  } finally { busy.value = false }
}

const save = (path: string) => run(() => download(path))
const refresh = () => run(async () => {
  await api(`/invoices/${props.invoice.id}/cfdi/refresh`, { method: 'POST' })
  notice.value = 'Estado fiscal actualizado.'
})
const confirmCancel = () => run(async () => {
  const { cancel: result } = await api<{ cancel: { status: string } | null }>(`/invoices/${props.invoice.id}/cancel`, {
    method: 'POST', body: JSON.stringify({ motive: motive.value }), headers: { 'Content-Type': 'application/json' },
  })
  confirming.value = false
  notice.value = result?.status === 'accepted' ? 'Factura cancelada ante el SAT.'
    : 'Cancelación enviada. El cliente debe aceptarla; revisa el estado más tarde.'
})

function repText(p: Payment) {
  if (p.refund) return `Llegó después de cancelar: ${money(p.refund.amountCents)} por devolver`
  if (!p.rep) return p.appliedCents === 0 ? 'Pago de más: sin complemento' : 'Sin complemento'
  switch (p.rep.status) {
    case 'valid': return `Complemento ${name(p.rep)}`
    case 'canceled': return `Complemento ${name(p.rep)} cancelado`
    case 'failed': return `El complemento falló: ${p.rep.error ?? 'sin detalle'}`
    default: return 'Complemento en proceso…'
  }
}
</script>

<template>
  <section class="fiscal" aria-label="Datos fiscales">
    <h3>Factura electrónica</h3>
    <template v-if="cfdi">
      <p><strong class="num">{{ name(cfdi) || 'Sin folio aún' }}</strong> · {{ cfdiLabel }}</p>
      <p v-if="cfdi.uuid" class="uuid"><span class="muted">UUID</span> <code>{{ cfdi.uuid }}</code></p>
      <div v-if="downloadable(cfdi)" class="files">
        <button class="btn" :disabled="busy" @click="save(`/invoices/${invoice.id}/cfdi.pdf`)">PDF</button>
        <button class="btn" :disabled="busy" @click="save(`/invoices/${invoice.id}/cfdi.xml`)">XML</button>
      </div>
    </template>
    <p v-else class="muted">Esta factura se creó antes de la facturación electrónica.</p>

    <h3>Pagos y complementos</h3>
    <p v-if="!payments.length" class="muted">Sin pagos todavía. Cada pago genera su complemento de pago (REP) al instante.</p>
    <ol v-else class="pays">
      <li v-for="p in payments" :key="p.id">
        <p><strong class="num">{{ money(p.amountCents) }}</strong> <span class="muted">· {{ date.format(p.paidAt.toDate()) }}</span></p>
        <p :class="{ error: p.rep?.status === 'failed' || p.refund }">{{ repText(p) }}</p>
        <div v-if="downloadable(p.rep)" class="files">
          <button class="btn" :disabled="busy" @click="save(`/payments/${p.id}/rep.pdf`)">PDF</button>
          <button class="btn" :disabled="busy" @click="save(`/payments/${p.id}/rep.xml`)">XML</button>
        </div>
      </li>
    </ol>

    <button v-if="needsRefresh" class="btn" :disabled="busy" @click="refresh">Actualizar estado fiscal</button>

    <template v-if="canCancel">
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
          <button class="btn primary" :disabled="busy">Confirmar cancelación</button>
          <button class="btn" type="button" :disabled="busy" @click="confirming = false">No cancelar</button>
        </div>
      </form>
    </template>
    <p v-else-if="cfdi?.status === 'valid' && !cancel && invoice.paidCents > 0" class="muted">
      Con pagos registrados no se puede cancelar desde aquí: primero se devuelve el dinero y se cancelan sus complementos.
    </p>

    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" role="status">{{ notice }}</p>
  </section>
</template>

<style scoped>
.fiscal { display: grid; gap: .75rem; padding-top: 1rem; border-top: 1px solid var(--line); }
.fiscal > * { min-width: 0; }
h3 { font-size: 1rem; }
.uuid code { font-family: var(--mono); font-size: .85rem; overflow-wrap: anywhere; }
.files { display: flex; flex-wrap: wrap; gap: .5rem; }
.files .btn { flex: 1 1 6rem; }
.pays { display: grid; gap: .75rem; margin: 0; padding: 0; list-style: none; }
.pays li { display: grid; gap: .35rem; padding: .75rem; background: var(--bg); }
.cancel { display: grid; gap: .75rem; padding: .75rem; background: var(--wash); }
</style>
