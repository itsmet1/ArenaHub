import { defineConfig, type ProxyOptions } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import basicSsl from '@vitejs/plugin-basic-ssl'

// Read without pulling Node's types into the app's tsconfig.
const env = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env ?? {}

// MediaMTX (media/mediamtx.yml), served under the app's own origin so pages on https never load
// plain-http media (browsers block that) and phones only need to reach one address.
// Override the host with ARENAHUB_MEDIA_HOST if MediaMTX runs elsewhere.
const media = env.ARENAHUB_MEDIA_HOST ?? '127.0.0.1'
// The proxy is an EventEmitter; typed by hand because this config is checked without Node's types.
type ProxyEvents = { on(event: 'proxyRes', fn: (res: { headers: Record<string, unknown> }) => void): void }
const mediaProxy = (prefix: string, port: number): ProxyOptions => ({
  target: `http://${media}:${port}`,
  rewrite: (path) => path.slice(prefix.length),
  // MediaMTX answers with root-relative Locations (HLS cookie check redirect, WHIP/WHEP sessions);
  // keep them under the prefix.
  configure: (proxy) => {
    ;(proxy as unknown as ProxyEvents).on('proxyRes', (res) => {
      const loc = res.headers.location
      if (typeof loc === 'string' && loc.startsWith('/') && !loc.startsWith(prefix)) {
        res.headers.location = prefix + loc
      }
    })
  },
})

// FastAPI backend (backend/README.md). Same-origin in dev, so no CORS setup needed.
// Override the target with ARENAHUB_API, e.g. ARENAHUB_API=http://127.0.0.1:8010 pnpm dev
// ws: true forwards the live-update socket (/api/v1/ws) too.
const proxy: Record<string, ProxyOptions> = {
  '/api': { target: env.ARENAHUB_API ?? 'http://127.0.0.1:8000', ws: true },
  '/media/webrtc': mediaProxy('/media/webrtc', 8889), // WHIP publish / WHEP play (signalling only)
  '/media/hls': mediaProxy('/media/hls', 8888),
  '/media/playback': mediaProxy('/media/playback', 9996), // replays
}

export default defineConfig(({ mode }) => ({
  // `pnpm dev:https`: self-signed https, needed to use a phone's camera from the browser studio
  // (browsers only allow camera capture on https or localhost). Accept the warning once per device.
  plugins: [react(), tailwindcss(), ...(mode === 'https' ? [basicSsl({ name: 'arenahub-dev' })] : [])],
  resolve: {
    alias: { '@': decodeURIComponent(new URL('./src', import.meta.url).pathname) },
  },
  server: { proxy },
  preview: { proxy },
}))
