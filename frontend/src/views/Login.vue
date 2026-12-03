<script setup lang="ts">
import { privacyPath, responsible } from '../lib/privacy'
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
  <div class="auth">
  <aside>
    <p class="big">Cada pago llega con su factura.</p>
  </aside>
  <main>
  <div class="box">
    <RouterLink class="home" to="/" aria-label="Clavis, inicio"><BrandMark /></RouterLink>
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
          :autocomplete="mode === 'register' ? 'new-password' : 'current-password'" :aria-describedby="mode === 'register' ? 'password-hint' : undefined" />
      </label>
      <small v-if="mode === 'register'" id="password-hint" class="muted">Mínimo 8 caracteres.</small>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <p v-if="notice" role="status">{{ notice }}</p>
      <button class="btn primary" :disabled="busy">{{ mode === 'reset' ? 'Enviar enlace' : title }}</button>
    </form>
    <!-- Short privacy notice where data is collected (LFPDPPP art. 16) -->
    <p v-if="mode !== 'reset'" class="notice muted">
      {{ responsible.name }} es responsable de tus datos. Usamos tu nombre y correo, o los de tu cuenta de Google, solo para
      darte acceso a Clavis y avisarte sobre tu cuenta; no los usamos para publicidad. Para limitar su uso escribe a
      {{ responsible.email }}. Consulta el <RouterLink :to="privacyPath">aviso de privacidad</RouterLink>.
    </p>
    <div class="alt">
      <button class="link" v-if="mode !== 'login'" type="button" @click="go('login')">Ya tengo cuenta</button>
      <button class="link" v-if="mode !== 'register'" type="button" @click="go('register')">Crear cuenta</button>
      <button class="link" v-if="mode !== 'reset'" type="button" @click="go('reset')">Olvidé mi contraseña</button>
    </div>
  </div>
  </main>
  </div>
</template>

<style scoped>
.auth { min-height: 100dvh; display: grid; }
aside { display: none; }
main { display: grid; align-content: center; justify-items: center; padding: 2rem 16px; }
.box { width: 100%; max-width: 400px; display: grid; gap: 1.25rem; }
h1 { font-size: 1.9rem; }
form { display: grid; gap: 1rem; }
.or { text-align: center; color: var(--muted); }
.alt { display: flex; flex-wrap: wrap; gap: 0 1.5rem; }
small { font-weight: 400; }
.notice { font-size: .875rem; }
@media (min-width: 900px) {
  .auth { grid-template-columns: 1fr 1fr; }
  aside { display: flex; align-items: end; padding: 4rem; color: #fff; background: var(--navy-deep); }
  .big { font-size: 2.4rem; font-weight: 600; line-height: 1.2; letter-spacing: -.02em; text-wrap: balance; }
}
</style>
