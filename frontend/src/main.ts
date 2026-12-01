import './fonts'
import './style.css'

async function start() {
  const { createApp, watch } = await import('vue')
  const { default: App } = await import('./App.vue')
  const { router } = await import('./router')
  const { isLoggedIn } = await import('./lib/session')

  createApp(App).use(router).mount('#app')

  watch(isLoggedIn, (now) => {
    const route = router.currentRoute.value
    if (now && route.path === '/login') void router.push('/tablero')
    if (!now && route.meta.auth) void router.push('/login')
  })
}

// Show startup errors (e.g. missing Firebase config) instead of leaving a blank page.
start().catch((error: unknown) => {
  console.error(error)
  const box = document.createElement('p')
  box.className = 'page error'
  box.textContent = 'Clavis no pudo iniciar.'
    + (import.meta.env.DEV ? ` ${error instanceof Error ? error.message : error}` : '')
  document.getElementById('app')!.replaceChildren(box)
})
