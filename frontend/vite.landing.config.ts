import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

const dir = (path: string) => fileURLToPath(new URL(path, import.meta.url))

// clavis.mx: a standalone site that ships no Firebase code and does not need the API.
// It also hosts the privacy notice, which the app links to.
export default defineConfig({
  root: dir('./landing'),
  envDir: dir('./landing'),
  publicDir: dir('./public'),
  plugins: [vue()],
  build: {
    outDir: dir('./dist-landing'),
    emptyOutDir: true,
    // The landing, the privacy notice (rewritten to /privacidad) and the page Firebase Hosting serves for unknown paths.
    rollupOptions: {
      input: {
        main: dir('./landing/index.html'),
        privacidad: dir('./landing/privacidad.html'),
        404: dir('./landing/404.html'),
      },
    },
  },
  server: { port: 5174 },
})
