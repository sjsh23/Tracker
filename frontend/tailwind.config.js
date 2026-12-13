// The approved Rupiah Minimal theme lives in docs/design/; it is used unchanged.
import stitch from '../docs/design/tailwind-theme.js'

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  ...stitch,
}
