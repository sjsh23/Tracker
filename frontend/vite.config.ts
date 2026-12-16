import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  // Read the repo-root .env (shared with the backend). Vite only ever exposes
  // VITE_* variables to the browser, so backend secrets in it stay out of the bundle.
  // On Vercel the VITE_* values come from the project settings instead.
  envDir: '..',
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      manifest: {
        name: 'Expense tracker',
        short_name: 'Tracker',
        description: 'Personal expense tracker',
        lang: 'en',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        background_color: '#12131A',
        theme_color: '#12131A',
        id: '/',
        orientation: 'portrait',
        // Made from public/favicon.svg with `npx @vite-pwa/assets-generator`
        // (settings in pwa-assets.config.mjs).
        // iOS ignores these and uses the apple-touch-icon link in index.html.
        icons: [
          { src: 'pwa-64x64.png', sizes: '64x64', type: 'image/png' },
          { src: 'pwa-192x192.png', sizes: '192x192', type: 'image/png' },
          { src: 'pwa-512x512.png', sizes: '512x512', type: 'image/png' },
          {
            src: 'maskable-icon-512x512.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'maskable',
          },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,png,ico,woff2}'],
      },
    }),
  ],
})
