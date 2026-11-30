<script setup lang="ts">
import { computed, ref } from 'vue'
import { authMessage, loginWithEmail, loginWithGoogle, register, resetPassword } from '../lib/session'

type Mode = 'login' | 'register' | 'reset'
const mode = ref<Mode>('login')
const name = ref('')
const email = ref('')
const password = ref('')
const error = ref('')
const notice = ref('')
const busy = ref(false)
const title = computed(() => ({ login: 'Iniciar sesión', register: 'Crear cuenta', reset: 'Recuperar contraseña' })[mode.value])

function go(next: Mode) {
  mode.value = next
  error.value = notice.value = ''
}

async function run(action: () => Promise<unknown>) {
  error.value = notice.value = ''
  busy.value = true
  try { await action() } catch (e) { error.value = authMessage(e) } finally { busy.value = false }
}

const submit = () => run(async () => {
  const address = email.value.trim()
  if (mode.value === 'login') await loginWithEmail(address, password.value)
  else if (mode.value === 'register') await register(name.value.trim(), address, password.value)
  else {
    try { await resetPassword(address) } catch (e) {
      // Do not reveal whether the email has an account.
      if ((e as { code?: string }).code !== 'auth/user-not-found') throw e
    }
    notice.value = 'Si el correo tiene cuenta, te enviamos un enlace.'
  }
})
</script>

<template>
  <main class="card">
    <RouterLink class="brand" to="/">Clavis</RouterLink>
    <h1>{{ title }}</h1>
    <template v-if="mode !== 'reset'">
      <button class="btn" type="button" :disabled="busy" @click="run(loginWithGoogle)">Continuar con Google</button>
      <p class="or">o con tu correo</p>
    </template>
    <form @submit.prevent="submit">
      <label v-if="mode === 'register'">Nombre
        <input v-model="name" required minlength="2" autocomplete="name" />
      </label>
      <label>Correo
        <input v-model="email" type="email" required autocomplete="username" />
      </label>
      <label v-if="mode !== 'reset'">Contraseña
        <input v-model="password" type="password" required :minlength="mode === 'register' ? 8 : undefined"
          :autocomplete="mode === 'register' ? 'new-password' : 'current-password'" />
      </label>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <p v-if="notice" role="status">{{ notice }}</p>
      <button class="btn primary" :disabled="busy">{{ mode === 'reset' ? 'Enviar enlace' : title }}</button>
    </form>
    <nav>
      <button v-if="mode !== 'login'" type="button" @click="go('login')">Ya tengo cuenta</button>
      <button v-if="mode !== 'register'" type="button" @click="go('register')">Crear cuenta</button>
      <button v-if="mode !== 'reset'" type="button" @click="go('reset')">Olvidé mi contraseña</button>
    </nav>
  </main>
</template>
