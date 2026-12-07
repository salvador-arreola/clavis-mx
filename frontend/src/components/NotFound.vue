<script setup lang="ts">
import BrandMark from './BrandMark.vue'
import MissingSlip from './MissingSlip.vue'

// Shared by clavis.mx (its 404.html) and app.clavis.mx (the router's catch-all). Plain links, no router, so the landing
// can use it without vue-router.
defineProps<{
  home: { href: string; label: string }
  other: { href: string; label: string }
}>()
</script>

<template>
  <div class="missing">
    <header class="wrap top"><a class="home" :href="home.href" aria-label="Clavis, inicio"><BrandMark /></a></header>
    <main class="wrap body">
      <MissingSlip title="Esta página no existe" label="Dirección"
        text="Revisa que la dirección esté bien escrita. Si llegaste desde un enlace, puede que ya no esté vigente.">
        <a class="btn primary" :href="home.href">{{ home.label }}</a>
        <a class="btn" :href="other.href">{{ other.label }}</a>
      </MissingSlip>
      <p class="hint muted">¿Te llegó un cobro? Los enlaces de pago empiezan con <span class="mono">app.clavis.mx/pagar/</span></p>
    </main>
  </div>
</template>

<style scoped>
.missing { min-height: 100dvh; display: flex; flex-direction: column; background: var(--bg); }
.top { padding-block: 1.25rem; }
.body { flex: 1; display: grid; grid-template-columns: minmax(0, 30rem); place-content: center; gap: 1.25rem; padding-block: 2rem 4rem; }
.hint { margin: 0; font-size: .875rem; text-align: center; }
.hint .mono { font-family: var(--mono); color: var(--ink); white-space: nowrap; }
</style>
