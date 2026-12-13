import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  // Read the repo-root .env (shared with the backend). Vite only ever exposes
  // VITE_* variables to the browser, so backend secrets in it stay out of the bundle.
  // On Cloudflare Pages the VITE_* values come from the dashboard instead.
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
        icons: [], // PNG icons and the Add to Home Screen setup come in step 5
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,woff2}'],
      },
    }),
  ],
})
