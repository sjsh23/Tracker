import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

// Fonts, bundled so they work offline: Latin subset, only the weights the type scale uses.
import '@fontsource/mulish/latin-600.css'
import '@fontsource/mulish/latin-700.css'
import '@fontsource/instrument-sans/latin-400.css'
import '@fontsource/instrument-sans/latin-500.css'
import '@fontsource/instrument-sans/latin-600.css'
import '@fontsource/source-code-pro/latin-400.css'
import './index.css'

import { BrowserRouter } from 'react-router'

import App from './App.tsx'
import { AuthProvider } from './lib/auth'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <App />
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
)
