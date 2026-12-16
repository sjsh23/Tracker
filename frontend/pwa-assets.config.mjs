// How the app icons in public/ were made (step 5c). Run once from frontend/, only when
// favicon.svg changes; the generator is not a dependency:
//   npx @vite-pwa/assets-generator
// The minimal-2023 preset, except that the iPhone (apple) and maskable icons sit on the
// app's dark background (#12131A) instead of the preset's white one.

const background = '#12131A'

export default {
  headLinkOptions: { preset: '2023' },
  preset: {
    transparent: { sizes: [64, 192, 512], favicons: [[48, 'favicon.ico']] },
    maskable: { sizes: [512], padding: 0.3, resizeOptions: { background } },
    apple: { sizes: [180], padding: 0.3, resizeOptions: { background } },
  },
  images: ['public/favicon.svg'],
}
