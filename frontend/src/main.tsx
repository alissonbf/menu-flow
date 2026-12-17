import { lazy, StrictMode, Suspense, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { CourierPage } from './CourierPage'
import { HomePage } from './HomePage'
import { ViewerPage } from './ViewerPage'
import './styles.css'

const PanelApp = lazy(() => import('./panel/PanelApp').then((m) => ({ default: m.PanelApp })))

function App() {
  const [hash, setHash] = useState(location.hash)

  useEffect(() => {
    const update = () => setHash(location.hash)
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])

  const [, page, token] = hash.split('/')
  if (page === 'entregador' && token) return <CourierPage key={token} token={token} />
  if (page === 'ver' && token) return <ViewerPage key={token} token={token} />
  if (page === 'painel')
    return (
      <Suspense fallback={null}>
        <PanelApp page={token} />
      </Suspense>
    )
  return <HomePage />
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
