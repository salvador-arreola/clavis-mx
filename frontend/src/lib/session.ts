import { computed, ref, shallowRef } from 'vue'
import {
  GoogleAuthProvider, createUserWithEmailAndPassword, onAuthStateChanged, sendEmailVerification,
  sendPasswordResetEmail, signInWithEmailAndPassword, signInWithPopup, signOut, updateProfile,
  type User,
} from 'firebase/auth'
import { auth } from './firebase'

export interface Access { bid: string; role: 'owner' | 'demo' | 'sandbox' }

// Single session state shared by the whole app.
export const user = shallowRef<User | null>(null)
export const access = ref<Access | null>(null)
export const sessionError = ref('')
export const isLoggedIn = computed(() => user.value !== null)

export class ApiError extends Error {
  constructor(readonly status: number, message: string) { super(message) }
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers)
  const token = await auth.currentUser?.getIdToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const res = await fetch(`/api${path}`, { ...init, headers })
  if (!res.ok) {
    const detail = (await res.json().catch(() => null))?.detail
    throw new ApiError(res.status, typeof detail === 'string' ? detail : 'No pudimos completar la operación.')
  }
  return res
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  return (await request(path, init)).json()
}

/** Save a file the API serves only to signed-in users (a plain link cannot send the token). */
export async function download(path: string) {
  const res = await request(path)
  const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ?? 'archivo'
  const url = URL.createObjectURL(await res.blob())
  const link = Object.assign(document.createElement('a'), { href: url, download: name })
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

export async function loadAccess() {
  const current = auth.currentUser
  if (!current) return
  sessionError.value = ''
  try {
    const result = await api<Access & { changed: boolean }>('/session', { method: 'POST' })
    if (result.changed) await current.getIdToken(true)
    if (auth.currentUser?.uid !== current.uid) return
    access.value = { bid: result.bid, role: result.role }
  } catch {
    if (auth.currentUser?.uid === current.uid) {
      sessionError.value = 'No pudimos cargar tus permisos. Intenta de nuevo.'
    }
  }
}

let markReady: () => void
export const ready = new Promise<void>((resolve) => { markReady = resolve })

onAuthStateChanged(auth, (next) => {
  user.value = next
  access.value = null
  sessionError.value = ''
  markReady()
  if (next) void loadAccess()
})

export const loginWithEmail = (email: string, password: string) =>
  signInWithEmailAndPassword(auth, email, password)

export function loginWithGoogle() {
  const provider = new GoogleAuthProvider()
  provider.setCustomParameters({ prompt: 'select_account' })
  return signInWithPopup(auth, provider)
}

export async function register(name: string, email: string, password: string) {
  const { user: created } = await createUserWithEmailAndPassword(auth, email, password)
  await updateProfile(created, { displayName: name })
  await sendEmailVerification(created)
}

export async function refreshVerification() {
  await auth.currentUser?.reload()
  await auth.currentUser?.getIdToken(true)
  user.value = auth.currentUser
  await loadAccess()
}

export const resendVerification = () => auth.currentUser && sendEmailVerification(auth.currentUser)
export const resetPassword = (email: string) => sendPasswordResetEmail(auth, email)
export const logout = () => signOut(auth)

export function authMessage(error: unknown): string {
  const code = (error as { code?: string })?.code
  switch (code) {
    case 'auth/invalid-credential':
    case 'auth/user-not-found':
    case 'auth/wrong-password': return 'Correo o contraseña incorrectos.'
    case 'auth/email-already-in-use': return 'Ya existe una cuenta con este correo.'
    case 'auth/weak-password':
    case 'auth/password-does-not-meet-requirements': return 'Elige una contraseña más segura.'
    case 'auth/invalid-email': return 'El correo no es válido.'
    case 'auth/too-many-requests': return 'Demasiados intentos. Espera unos minutos.'
    case 'auth/network-request-failed': return 'Sin conexión. Intenta de nuevo.'
    case 'auth/popup-blocked': return 'Tu navegador bloqueó la ventana de Google.'
    case 'auth/popup-closed-by-user':
    case 'auth/cancelled-popup-request': return ''
    default: return 'No pudimos completar la operación. Intenta de nuevo.'
  }
}
