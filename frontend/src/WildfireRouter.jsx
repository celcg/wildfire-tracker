import { lazy, Suspense, useEffect, useState } from 'react'
import App from './App.jsx'
import { GALICIA_AVAILABLE, GALICIA_PATH } from './config/galiciaPreview.js'
import { t, useLanguage } from './services/i18n.js'

const RiskDemo = GALICIA_AVAILABLE
  ? lazy(() => import('./components/RiskDemo.jsx').then(({ RiskDemo }) => ({ default: RiskDemo })))
  : null

export function WildfireRouter({ root }) {
  const language = useLanguage()
  const [path, setPath] = useState(window.location.pathname)
  const showsGalicia = Boolean(RiskDemo) && path === GALICIA_PATH

  useEffect(() => {
    document.title = `Wildfire Tracker · ${showsGalicia ? t("Galicia") : t("Iberian Peninsula")}`
  }, [language, showsGalicia])

  useEffect(() => {
    const updatePath = () => setPath(window.location.pathname)
    window.addEventListener('popstate', updatePath)
    return () => window.removeEventListener('popstate', updatePath)
  }, [])

  function navigate(event) {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey ||
        event.ctrlKey || event.shiftKey || event.altKey) return

    event.preventDefault()
    const destination = event.currentTarget.pathname
    window.history.pushState(null, '', destination)
    setPath(destination)
    root.focus({ preventScroll: true })
    window.scrollTo({ top: 0, behavior: 'instant' })
  }

  return showsGalicia
    ? <Suspense fallback={<p role="status">{t("Abriendo la demo…")}</p>}><RiskDemo onNavigate={navigate} /></Suspense>
    : <App onNavigate={navigate} />
}
