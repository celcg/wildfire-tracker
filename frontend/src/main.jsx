import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource/barlow/latin-400.css'
import '@fontsource/barlow/latin-500.css'
import '@fontsource/barlow/latin-600.css'
import '@fontsource/barlow/latin-700.css'
import './index.css'
import App from './App.jsx'

const isRiskDemo = import.meta.env.DEV && window.location.pathname === '/risk-demo'
const RiskDemo = isRiskDemo
  ? lazy(() => import('./components/RiskDemo.jsx').then(({ RiskDemo }) => ({ default: RiskDemo })))
  : null

createRoot(document.getElementById('root')).render(
  <StrictMode>
    {RiskDemo ? <Suspense fallback={<p role="status">Abriendo la demo…</p>}><RiskDemo /></Suspense> : <App />}
  </StrictMode>,
)
