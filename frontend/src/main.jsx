import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource/barlow/latin-400.css'
import '@fontsource/barlow/latin-500.css'
import '@fontsource/barlow/latin-600.css'
import '@fontsource/barlow/latin-700.css'
import './index.css'
import { WildfireRouter } from './WildfireRouter.jsx'

const root = document.getElementById('root')

createRoot(root).render(
  <StrictMode>
    <WildfireRouter root={root} />
  </StrictMode>,
)
