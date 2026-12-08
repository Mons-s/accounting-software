import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const API = 'http://127.0.0.1:8765'

// For routes that are both React pages AND API prefixes, bypass HTML navigations
// so Vite serves index.html (SPA) instead of proxying to the backend.
function proxy(bypassHtml = true) {
  return {
    target: API,
    bypass: bypassHtml
      ? (req: { headers: { accept?: string } }) => {
          if (req.headers.accept?.includes('text/html')) return '/index.html'
        }
      : undefined,
  }
}

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/auth':      proxy(false),   // API-only, no React route
      '/products':  proxy(),
      '/clients':   proxy(),
      '/vendors':   proxy(),
      '/invoices':  proxy(),
      '/purchases': proxy(),
      '/payments':  proxy(),
      '/reports':            proxy(),
      '/settings':           proxy(),
      '/stock':              proxy(),
      '/expenses':           proxy(),
      '/credit-notes':       proxy(false),
      '/financial-years':    proxy(false),
      '/accounting':         proxy(),
      '/tds':                proxy(),
      '/tally-import':       proxy(),
      '/shifts':             proxy(),
      '/bank-recon':         proxy(false),
      '/fixed-assets':       proxy(),
      '/payroll':            proxy(),
      '/ai-assistant':       proxy(),
      '/update':             proxy(false),
      '/license':   proxy(false),
      '/health':    proxy(false),
    },
  },
  build: {
    outDir: 'dist',
  },
})
