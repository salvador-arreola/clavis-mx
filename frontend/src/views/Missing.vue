<script setup lang="ts">
import NotFound from '../components/NotFound.vue'
</script>

<template>
  <NotFound :home="{ href: '/tablero', label: 'Ir a mis facturas' }" :other="{ href: 'https://clavis.mx', label: 'Conocer Clavis' }" />
</template>
