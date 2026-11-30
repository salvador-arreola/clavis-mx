<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'
import { collection, limit, onSnapshot, orderBy, query, type Timestamp } from 'firebase/firestore'
import QrCode from './QrCode.vue'
import { db } from '../lib/db'
import { money, parseCents, statusLabel } from '../lib/money'
import { api } from '../lib/session'

interface Invoice {
  id: string; folio: number; customerName: string; concept: string; status: string
  totalCents: number; paidCents: number; payToken: string
  activeCharge: { id: string; qrString: string; amountCents: number; expiresAt: Timestamp } | null
}

const props = defineProps<{ bid: string; canCharge: boolean }>()
const invoices = ref<Invoice[]>([])
const loaded = ref(false)
const selectedId = ref('')
const error = ref('')
const notice = ref('')
const busy = ref(false)
const form = ref({ customerName: '', concept: '', total: '' })
const selected = computed(() => invoices.value.find((i) => i.id === selectedId.value))
const payUrl = computed(() => selected.value ? `${location.origin}/pagar/${selected.value.payToken}` : '')

onUnmounted(onSnapshot(
  query(collection(db, 'businesses', props.bid, 'invoices'), orderBy('createdAt', 'desc'), limit(100)),
  (snap) => {
    invoices.value = snap.docs.map((d) => ({ id: d.id, ...d.data() }) as Invoice)
    loaded.value = true
    error.value = ''
  },
  () => { error.value = 'Se perdió la conexión con el tablero. Recarga la página.' },
))

async function run(action: () => Promise<void>) {
  error.value = notice.value = ''
  busy.value = true
  try { await action() } catch (e) {
    error.value = e instanceof Error ? e.message : 'No pudimos completar la operación.'
  } finally { busy.value = false }
}

const post = <T,>(path: string, body?: unknown) => api<T>(path, {
  method: 'POST',
  ...(body ? { body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } } : {}),
})

const charge = (id: string) => run(async () => {
  selectedId.value = id
  await post(`/invoices/${id}/qr`)
})

const create = () => run(async () => {
  const totalCents = parseCents(form.value.total)
  if (totalCents === null) throw new Error('Escribe un monto válido, por ejemplo 150.00')
  const { id } = await post<{ id: string }>('/invoices', {
    customerName: form.value.customerName, concept: form.value.concept, totalCents,
  })
  form.value = { customerName: '', concept: '', total: '' }
  selectedId.value = id
  await post(`/invoices/${id}/qr`)
})

const check = (id: string) => run(async () => {
  const { recorded } = await post<{ recorded: number }>(`/invoices/${id}/sync`)
  notice.value = recorded ? 'Pago encontrado.' : 'Aún no hay pagos nuevos.'
})

const copy = () => run(async () => {
  await navigator.clipboard.writeText(payUrl.value)
  notice.value = 'Enlace copiado.'
})
</script>

<template>
  <form v-if="canCharge" class="row" @submit.prevent="create">
    <label>Cliente <input v-model="form.customerName" required maxlength="120" /></label>
    <label>Concepto <input v-model="form.concept" required maxlength="40" /></label>
    <label>Monto (MXN) <input v-model="form.total" required inputmode="decimal" placeholder="0.00" /></label>
    <button class="btn primary" :disabled="busy">Crear factura y cobrar</button>
  </form>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <p v-if="notice" role="status">{{ notice }}</p>

  <section v-if="selected" class="panel">
    <h2>Factura {{ selected.folio }} · {{ statusLabel[selected.status] }}</h2>
    <p>{{ selected.customerName }} · {{ money(selected.paidCents) }} de {{ money(selected.totalCents) }}</p>
    <template v-if="selected.activeCharge">
      <QrCode :value="selected.activeCharge.qrString" />
      <p>Cobro de {{ money(selected.activeCharge.amountCents) }} · QR <code>{{ selected.activeCharge.id }}</code></p>
    </template>
    <p v-if="canCharge" class="actions">
      <button v-if="selected.paidCents < selected.totalCents" class="btn" :disabled="busy" @click="charge(selected.id)">Generar QR</button>
      <button class="btn" :disabled="busy" @click="check(selected.id)">Revisar pago</button>
      <button class="btn" :disabled="busy" @click="copy">Copiar enlace de pago</button>
      <a class="btn" :href="payUrl" target="_blank" rel="noopener">Abrir pantalla de pago</a>
    </p>
  </section>

  <p v-if="!loaded && !error">Cargando…</p>
  <p v-else-if="loaded && !invoices.length">Aún no hay facturas.</p>
  <div v-else-if="invoices.length" class="scroll">
    <table>
      <thead><tr><th>Folio</th><th>Cliente</th><th>Concepto</th><th>Total</th><th>Pagado</th><th>Estado</th></tr></thead>
      <tbody>
        <tr v-for="i in invoices" :key="i.id">
          <td><button class="link" @click="selectedId = i.id">{{ i.folio }}</button></td>
          <td>{{ i.customerName }}</td><td>{{ i.concept }}</td>
          <td>{{ money(i.totalCents) }}</td><td>{{ money(i.paidCents) }}</td>
          <td><span class="tag" :class="i.status">{{ statusLabel[i.status] }}</span></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
