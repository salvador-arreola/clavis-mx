<script setup lang="ts">
import { ref } from 'vue'
import BrandMark from '../components/BrandMark.vue'
import Invoices from '../components/Invoices.vue'
import { privacyUrl } from '../lib/privacy'
import { access, authMessage, loadAccess, logout, refreshVerification, resendVerification, sessionError, user } from '../lib/session'

const message = ref('')
async function act(action: () => unknown, done = '') {
  message.value = ''
  try { await action(); message.value = done } catch (e) { message.value = authMessage(e) }
}
</script>

<template>
  <header class="bar"><div class="wrap">
    <RouterLink class="home" to="/" aria-label="Clavis, inicio"><BrandMark /></RouterLink>
    <span class="who muted">{{ user?.email }}</span>
    <button class="btn" @click="act(logout)">Salir</button>
  </div></header>
  <main class="wrap body">
    <section v-if="user && !user.emailVerified" class="notice">
      <p>Verifica tu correo con el enlace que te enviamos.</p>
      <button class="btn" @click="act(resendVerification, 'Correo enviado.')">Reenviar</button>
      <button class="btn" @click="act(refreshVerification)">Ya lo verifiqué</button>
    </section>
    <p v-if="message" role="status">{{ message }}</p>
    <h1>Cobranza</h1>
    <p v-if="sessionError" class="error" role="alert">{{ sessionError }} <button class="btn" @click="loadAccess">Reintentar</button></p>
    <p v-else-if="!access">Cargando…</p>
    <template v-else>
      <p v-if="access.role === 'sandbox'" class="info"><strong>Espacio de prueba.</strong> Los pagos son simulados: no se mueve dinero y ningún banco puede leer estos QR.</p>
      <p v-else-if="access.role === 'demo'" class="info">Cuenta de demostración.</p>
      <p class="info">Las facturas y los complementos de pago se timbran en el <strong>modo de pruebas</strong> del PAC: tienen UUID, XML y PDF, pero no tienen validez fiscal.</p>
      <Invoices :key="access.bid" :bid="access.bid" :simulated="access.role === 'sandbox'"
        :own-email="access.role === 'owner' ? null : (user?.emailVerified ? user.email : '')" />
    </template>
    <p class="muted"><a :href="privacyUrl">Aviso de privacidad</a></p>
  </main>
</template>

<style scoped>
.bar { background: var(--card); border-bottom: 1px solid var(--line); }
.bar .wrap { display: flex; align-items: center; gap: 1rem; padding-block: 8px; }
.who { margin-left: auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.body { display: grid; gap: 1.25rem; padding-block: 1.75rem 4rem; }
.body > * { min-width: 0; }
h1 { font-size: 2rem; }
</style>
