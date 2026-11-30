<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import QrCode from '../components/QrCode.vue'
import { money } from '../lib/money'
import { ApiError, api } from '../lib/session'

interface Charge { concept: string; status: string; remainingCents: number; qrString: string | null }
const token = String(useRoute().params.token)
const charge = ref<Charge | null>(null)
const error = ref('')
let timer: ReturnType<typeof setTimeout> | undefined
let stopped = false

async function load() {
  let next = 3000
  try {
    charge.value = await api<Charge>(`/public/pay/${encodeURIComponent(token)}`)
    error.value = ''
    if (charge.value.remainingCents === 0) return
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) { error.value = 'Este cobro no existe.'; return }
    error.value = 'Sin conexión. Reintentando…'
    next = 10000
  }
  if (!stopped) timer = setTimeout(load, next)
}
onMounted(load)
onUnmounted(() => { stopped = true; clearTimeout(timer) })
</script>

<template>
  <main class="card pay">
    <p class="brand">Clavis</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-else-if="!charge">Cargando…</p>
    <template v-if="charge">
      <h1 v-if="charge.remainingCents === 0" role="status">Pago recibido</h1>
      <template v-else>
        <h1>{{ money(charge.remainingCents) }}</h1>
        <p>{{ charge.concept }}</p>
        <template v-if="charge.qrString">
          <QrCode :value="charge.qrString" />
          <p>Escanéalo con la opción CoDi de la app de tu banco. Sin comisión.</p>
        </template>
        <p v-else>No hay un cobro activo. Pide uno nuevo a quien te cobra.</p>
      </template>
    </template>
  </main>
</template>
