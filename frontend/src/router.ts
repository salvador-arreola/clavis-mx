import { createRouter, createWebHistory } from 'vue-router'
import { isLoggedIn, ready } from './lib/session'

export const router = createRouter({
  history: createWebHistory(),
  scrollBehavior: (to, _from, saved) => saved ?? (to.hash ? { el: to.hash } : { top: 0 }),
  routes: [
    { path: '/', component: () => import('./views/Landing.vue') },
    { path: '/login', component: () => import('./views/Login.vue') },
    { path: '/tablero', component: () => import('./views/Dashboard.vue'), meta: { auth: true } },
    { path: '/pagar/:token', component: () => import('./views/Pay.vue') },
    { path: '/:rest(.*)*', redirect: '/' },
  ],
})

router.beforeEach(async (to) => {
  if (!to.meta.auth && to.path !== '/login') return true
  await ready
  if (to.meta.auth && !isLoggedIn.value) return '/login'
  if (to.path === '/login' && isLoggedIn.value) return '/tablero'
  return true
})
