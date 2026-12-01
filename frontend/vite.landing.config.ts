import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

const dir = (path: string) => fileURLToPath(new URL(path, import.meta.url))

// clavis.mx: a standalone site that ships no Firebase code and does not need the API.
export default defineConfig({
  root: dir('./landing'),
  envDir: dir('./landing'),
  publicDir: dir('./public'),
  plugins: [vue()],
  build: { outDir: dir('./dist-landing'), emptyOutDir: true },
  server: { port: 5174 },
})
