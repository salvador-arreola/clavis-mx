<script setup lang="ts">
import { ref } from 'vue'
import Invoices from '../components/Invoices.vue'
import { access, authMessage, loadAccess, logout, refreshVerification, resendVerification, sessionError, user } from '../lib/session'

const message = ref('')
async function act(action: () => unknown, done = '') {
  message.value = ''
  try { await action(); message.value = done } catch (e) { message.value = authMessage(e) }
}
</script>

<template>
  <header class="bar">
    <strong class="brand">Clavis</strong>
    <span>{{ user?.email }}</span>
    <button class="btn" @click="act(logout)">Salir</button>
  </header>
  <main class="page">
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
      <p v-if="access.role === 'viewer'" class="notice">Estás viendo un negocio ficticio.</p>
      <p v-else-if="access.role === 'demo'" class="notice">Cuenta de demostración.</p>
      <Invoices :key="access.bid" :bid="access.bid" :can-charge="access.role !== 'viewer'" />
    </template>
  </main>
</template>
