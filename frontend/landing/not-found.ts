import { createApp, h } from 'vue'
import '../src/fonts'
import '../src/style.css'
import NotFound from '../src/components/NotFound.vue'

createApp({
  render: () => h(NotFound, {
    home: { href: '/', label: 'Ir al inicio' },
    other: { href: 'https://app.clavis.mx', label: 'Entrar a Clavis' },
  }),
}).mount('#app')
