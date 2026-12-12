import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// Read without pulling Node's types into the app's tsconfig.
const env = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env ?? {}

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': decodeURIComponent(new URL('./src', import.meta.url).pathname) },
  },
  server: {
    // FastAPI backend (backend/README.md). Same-origin in dev, so no CORS setup needed.
    // Override the target with ARENAHUB_API, e.g. ARENAHUB_API=http://127.0.0.1:8010 pnpm dev
    // ws: true forwards the live-update socket (/api/v1/ws) too.
    proxy: { '/api': { target: env.ARENAHUB_API ?? 'http://127.0.0.1:8000', ws: true } },
  },
})
