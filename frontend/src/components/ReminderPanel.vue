<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { Timestamp } from 'firebase/firestore'
import { api } from '../lib/session'

interface Channel { status: 'sent' | 'failed' | 'skipped'; error?: string }
interface Step { status: string; at: Timestamp; email?: Channel | null; push?: Channel | null }
export interface Reminders { enabled?: boolean; steps?: Record<string, Step>; manualCount?: number }

const props = defineProps<{
  invoice: { id: string; dueDate?: string; reminders?: Reminders; customer?: { email?: string; phone?: string } }
  open: boolean // has a balance and is not canceled
  today: string // Mexico City, YYYY-MM-DD
}>()

// Same schedule as the backend: days relative to the due date, Monday to Saturday at 10:00.
const schedule = [['before', -1, 'Un día antes'], ['d1', 1, '1 día vencida'], ['d3', 3, '3 días vencida'], ['d7', 7, '7 días vencida']] as const
const label = (name: string) => schedule.find(([key]) => key === name)?.[2] ?? 'Enviado a mano'
const busy = ref(false)
const sending = ref(false)
const error = ref('')
const notice = ref('')
const dateLabel = new Intl.DateTimeFormat('es-MX', { weekday: 'long', day: 'numeric', month: 'short', timeZone: 'UTC' })
const sentLabel = new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short' })
watch(() => props.invoice.id, () => { error.value = notice.value = '' })

const enabled = computed(() => props.invoice.reminders?.enabled !== false)
const reachable = computed(() => !!(props.invoice.customer?.email || props.invoice.customer?.phone))
const history = computed(() => Object.entries(props.invoice.reminders?.steps ?? {})
  .filter(([, step]) => step.at).sort(([, a], [, b]) => a.at.toMillis() - b.at.toMillis()))

function addDays(iso: string, days: number) {
  const d = new Date(`${iso}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + days)
  return d
}
// The next run: today if it is not 10:00 yet in Mexico City, otherwise tomorrow; never on a Sunday.
function nextRun() {
  const hour = Number(new Intl.DateTimeFormat('en-US', { hour: 'numeric', hourCycle: 'h23', timeZone: 'America/Mexico_City' }).format(new Date()))
  let day = addDays(props.today, hour < 10 ? 0 : 1)
  if (day.getUTCDay() === 0) day = addDays(day.toISOString().slice(0, 10), 1)
  return day
}
const next = computed(() => {
  const due = props.invoice.dueDate
  if (!due || !props.open || !enabled.value) return null
  const sent = props.invoice.reminders?.steps ?? {}
  const run = nextRun()
  const steps = schedule.filter(([key]) => !(key in sent))
  // The run sends the latest step it has reached, so look for the first step not yet passed by a later one.
  for (const [i, [key, offset]] of steps.entries()) {
    const target = addDays(due, offset)
    const later = steps[i + 1]
    if (later && addDays(due, later[1]) <= run) continue // a later step will go out instead
    if (key === 'before' && run > addDays(due, 0)) continue // pointless once overdue
    const day = target > run ? (target.getUTCDay() === 0 ? addDays(due, offset + 1) : target) : run
    return { when: dateLabel.format(day), push: key !== 'before' }
  }
  return 'done' as const
})

const channelText = (name: string, channel?: Channel | null) => !channel ? '' : channel.status === 'sent' ? `${name} enviado`
  : channel.status === 'skipped' ? `${name} omitido (${channel.error})` : `${name} falló${channel.error ? ` (${channel.error})` : ''}`
const describe = (step: Step) => [channelText('correo', step.email), channelText('push', step.push)].filter(Boolean).join(' · ') || 'Sin correo ni celular'

async function run(action: () => Promise<void>) {
  error.value = notice.value = ''
  busy.value = true
  try { await action() } catch (e) {
    error.value = e instanceof Error ? e.message : 'No pudimos completar la operación.'
  } finally { busy.value = false }
}
const toggle = () => run(async () => {
  await api(`/invoices/${props.invoice.id}/reminders`, {
    method: 'POST', body: JSON.stringify({ enabled: !enabled.value }), headers: { 'Content-Type': 'application/json' },
  })
})
const remind = () => run(async () => {
  sending.value = true
  try {
    await api(`/invoices/${props.invoice.id}/remind`, { method: 'POST' })
    notice.value = 'Recordatorio enviado.'
  } finally { sending.value = false }
})
</script>

<template>
  <section v-if="invoice.dueDate && (open || history.length)" class="reminders" aria-label="Recordatorios">
    <h3>Recordatorios</h3>
    <label v-if="open" class="switch">
      <input type="checkbox" :checked="enabled" :disabled="busy" @change="toggle" />
      Recordatorios automáticos
    </label>
    <p v-if="open && !reachable" class="muted">La factura no tiene correo ni celular: no hay a quién recordarle.</p>
    <p v-else-if="next === 'done'" class="muted">Sin más recordatorios automáticos.</p>
    <p v-else-if="next" class="muted">Siguiente: {{ next.when }}, 10:00 · {{ next.push ? 'correo y solicitud al celular' : 'correo' }}</p>
    <ol v-if="history.length" class="log">
      <li v-for="[name, step] in history" :key="name">
        <strong>{{ label(name) }}</strong> <span class="muted">· {{ sentLabel.format(step.at.toDate()) }}</span><br>
        <span :class="{ error: step.status === 'failed' }">{{ step.status === 'sending' ? 'Enviando…' : describe(step) }}</span>
      </li>
    </ol>
    <button v-if="open && reachable" class="btn" :disabled="busy" :aria-busy="sending" @click="remind">{{ sending ? 'Enviando…' : 'Enviar recordatorio ahora' }}</button>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" role="status">{{ notice }}</p>
  </section>
</template>

<style scoped>
.reminders { display: grid; gap: .6rem; padding: .75rem; background: var(--bg); }
h3 { font-size: 1rem; }
.switch { display: flex; align-items: center; gap: .6rem; min-height: 44px; font-weight: 500; }
.switch input { width: 1.25rem; height: 1.25rem; min-height: 0; accent-color: var(--navy); }
.log { display: grid; gap: .5rem; margin: 0; padding: 0; list-style: none; }
</style>
