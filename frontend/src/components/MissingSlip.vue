<script setup lang="ts">
// "Nothing on file" card: the 404 pages and a payment link that does not exist. Actions go in the slot, on the stub.
defineProps<{ title: string; text: string; label: string }>()
const path = decodeURI(location.pathname)
</script>

<template>
  <article class="slip rise">
    <p class="code">Error 404</p>
    <h1>{{ title }}</h1>
    <p class="muted">{{ text }}</p>
    <dl class="rows">
      <div><dt>{{ label }}</dt><dd class="mono" :title="path">{{ path }}</dd></div>
      <div><dt>Estado</dt><dd><span class="tag none">Sin registro</span></dd></div>
    </dl>
    <div v-if="$slots.default" class="stub"><slot /></div>
  </article>
</template>

<style scoped>
.slip { padding: 1.75rem 1.5rem 1.5rem; text-align: left; background: var(--card); border: 1px solid var(--line); border-radius: 4px; }
.code { margin: 0 0 .5rem; font: 600 .875rem/1.2 var(--mono); letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
h1 { margin: 0 0 .5rem; font-size: 2rem; line-height: 1.15; letter-spacing: -.02em; color: var(--ink); text-wrap: balance; }
.slip > .muted { margin: 0; }
.rows { margin: 1.5rem 0 0; }
.rows > div { display: flex; align-items: baseline; justify-content: space-between; gap: 1rem; padding-block: .6rem; border-top: 1px solid var(--line); }
.rows dt { flex: none; font-size: .875rem; font-weight: 600; color: var(--muted); }
.rows dd { min-width: 0; margin: 0; text-align: right; }
.rows .mono { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: var(--mono); color: var(--ink); }
.tag.none { color: var(--muted); background: var(--bg); }
.tag.none::before { height: 2px; border: 0; border-radius: 0; background: currentColor; } /* a dash: nothing on file */
/* The invoice's pay stub: here, the way back. */
.stub { display: flex; flex-wrap: wrap; gap: .75rem; margin-top: 1.25rem; padding-top: 1.25rem; border-top: 2px dashed var(--field); }
.stub :slotted(.btn) { flex: 1 1 10rem; }
</style>
