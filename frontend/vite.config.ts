import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/auth':     'http://127.0.0.1:8765',
      '/products': 'http://127.0.0.1:8765',
      '/clients':  'http://127.0.0.1:8765',
      '/vendors':  'http://127.0.0.1:8765',
      '/invoices': 'http://127.0.0.1:8765',
      '/update':   'http://127.0.0.1:8765',
      '/license':  'http://127.0.0.1:8765',
      '/health':   'http://127.0.0.1:8765',
    },
  },
  build: {
    outDir: 'dist',
  },
})
