<script setup lang="ts">
import { ref, watchEffect } from 'vue'
import QRCode from 'qrcode'

const props = withDefaults(defineProps<{ value: string; label?: string }>(), { label: 'Código QR CoDi' })
const src = ref('')
watchEffect(async (onCleanup) => {
  let stale = false
  onCleanup(() => { stale = true })
  const url = await QRCode.toDataURL(props.value, { width: 280, margin: 2, errorCorrectionLevel: 'M' })
  if (!stale) src.value = url
})
</script>

<template><img v-if="src" :src="src" width="280" height="280" :alt="label" /></template>
