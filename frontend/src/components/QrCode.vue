<script setup lang="ts">
import { computed } from 'vue'
import QRCode from 'qrcode'

const props = withDefaults(defineProps<{ value: string; label?: string }>(), { label: 'Código QR CoDi' })
const MARGIN = 2 // quiet zone, in modules

// Built synchronously as one SVG path, so the code is there on first paint and can animate with its container
// (a PNG data URL arrives a moment later and pops in).
const qr = computed(() => {
  const { modules } = QRCode.create(props.value, { errorCorrectionLevel: 'M' })
  const size = modules.size
  let d = ''
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      if (modules.get(x, y)) d += `M${x + MARGIN} ${y + MARGIN}h1v1h-1z`
    }
  }
  return { d, box: size + MARGIN * 2 }
})
</script>

<template>
  <svg :viewBox="`0 0 ${qr.box} ${qr.box}`" width="280" height="280" role="img" :aria-label="label" shape-rendering="crispEdges">
    <rect :width="qr.box" :height="qr.box" fill="#fff" />
    <path :d="qr.d" fill="#000" />
  </svg>
</template>

<style scoped>
svg { display: block; max-width: 100%; height: auto; }
</style>
