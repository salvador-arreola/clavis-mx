<script setup lang="ts">
import { privacyUrl } from '../lib/privacy'
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import BrandMark from '../components/BrandMark.vue'
import { authMessage, loginWithEmail, loginWithGoogle, register, resetPassword } from '../lib/session'

type Mode = 'login' | 'register' | 'reset'
const mode = ref<Mode>(useRoute().query.modo === 'registro' ? 'register' : 'login')
const name = ref('')
const email = ref('')
const password = ref('')
const error = ref('')
const notice = ref('')
const busy = ref(false)
const pending = ref<'google' | 'form' | ''>('')
const title = computed(() => ({ login: 'Iniciar sesión', register: 'Crear cuenta', reset: 'Recuperar contraseña' })[mode.value])

function go(next: Mode) {
  mode.value = next
  error.value = notice.value = ''
}

let attempt = 0
async function run(action: () => Promise<unknown>, key: 'google' | 'form' = 'form') {
  const mine = ++attempt
  error.value = notice.value = ''
  busy.value = true
  pending.value = key
  try { await action() } catch (e) {
    if (mine === attempt) error.value = authMessage(e)
  } finally {
    // A newer attempt owns the state; an older one settling late must not reset it.
    if (mine === attempt) { busy.value = false; pending.value = '' }
  }
}

// Firebase reports a closed Google popup only 8-10 s later (it polls, then waits for a late sign-in). The person is
// back as soon as this window has focus again, so free the buttons then; a sign-in that still lands goes through.
function google() {
  const release = () => setTimeout(() => {
    if (pending.value === 'google') { busy.value = false; pending.value = '' }
  }, 1000)
  window.addEventListener('focus', release, { once: true })
  return run(loginWithGoogle, 'google').finally(() => window.removeEventListener('focus', release))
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
  <div class="auth">
  <aside>
    <p class="big">Cada pago llega con su factura.</p>
  </aside>
  <main>
  <div class="box">
    <RouterLink class="home" to="/" aria-label="Clavis, inicio"><BrandMark /></RouterLink>
    <h1>{{ title }}</h1>
    <template v-if="mode !== 'reset'">
      <button class="btn" type="button" :disabled="busy" :aria-busy="pending === 'google'" @click="google">Continuar con Google</button>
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
          :autocomplete="mode === 'register' ? 'new-password' : 'current-password'" :aria-describedby="mode === 'register' ? 'password-hint' : undefined" />
      </label>
      <small v-if="mode === 'register'" id="password-hint" class="muted">Mínimo 8 caracteres.</small>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <p v-if="notice" role="status">{{ notice }}</p>
      <button class="btn primary" :disabled="busy" :aria-busy="pending === 'form'">{{ pending === 'form' ? (mode === 'login' ? 'Entrando…' : mode === 'register' ? 'Creando cuenta…' : 'Enviando…') : mode === 'reset' ? 'Enviar enlace' : title }}</button>
    </form>
    <div class="alt">
      <button class="link" v-if="mode !== 'login'" type="button" @click="go('login')">Ya tengo cuenta</button>
      <button class="link" v-if="mode !== 'register'" type="button" @click="go('register')">Crear cuenta</button>
      <button class="link" v-if="mode !== 'reset'" type="button" @click="go('reset')">Olvidé mi contraseña</button>
    </div>
    <p v-if="mode !== 'reset'" class="privacy muted">Consulta el <a :href="privacyUrl">aviso de privacidad</a></p>
  </div>
  </main>
  </div>
</template>

<style scoped>
.auth { min-height: 100dvh; display: grid; }
aside { display: none; }
main { display: grid; align-content: center; justify-items: center; padding: 2rem 16px; }
.box { width: 100%; max-width: 400px; display: grid; gap: 1.25rem; }
/* Arrival: the form builds top to bottom, the aside's line settles a beat later */
.box > * { animation: rise .4s var(--ease-out) both; }
.box > :nth-child(2) { animation-delay: 40ms; } .box > :nth-child(3) { animation-delay: 80ms; }
.box > :nth-child(4) { animation-delay: 120ms; } .box > :nth-child(n + 5) { animation-delay: 160ms; }
.big { animation: rise .6s var(--ease-out) .15s both; }
@media (prefers-reduced-motion: reduce) { .box > *, .big { animation-name: fade; } }
h1 { font-size: 1.9rem; }
form { display: grid; gap: 1rem; }
.or { text-align: center; color: var(--muted); }
.alt { display: flex; flex-wrap: wrap; justify-content: center; gap: 0 1.5rem; }
small { font-weight: 400; }
.privacy { font-size: .875rem; text-align: center; }
@media (min-width: 900px) {
  .auth { grid-template-columns: 1fr 1fr; }
  aside { display: flex; align-items: end; padding: 4rem; color: #fff; background: var(--navy-deep); }
  .big { font-size: 2.4rem; font-weight: 600; line-height: 1.2; letter-spacing: -.02em; text-wrap: balance; }
}
</style>
