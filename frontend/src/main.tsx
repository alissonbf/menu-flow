import { lazy, StrictMode, Suspense, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { CourierPage } from './CourierPage'
import { CustomerApp } from './customer/CustomerApp'
import { HomePage } from './HomePage'
import '../../design-system/components.css'
import './map.css'

const AddressPage = lazy(() => import('./AddressPage').then((m) => ({ default: m.AddressPage })))
const ViewerPage = lazy(() => import('./ViewerPage').then((m) => ({ default: m.ViewerPage })))
const DesignPage = lazy(() => import('./design/DesignPage').then((m) => ({ default: m.DesignPage })))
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
  if (page === 'ver' && token)
    return (
      <Suspense fallback={null}>
        <ViewerPage key={token} token={token} />
      </Suspense>
    )
  if (page === 'mapa' && token)
    return (
      <Suspense fallback={null}>
        <AddressPage key={token} point={token} />
      </Suspense>
    )
  if (page === 'painel')
    return (
      <Suspense fallback={null}>
        <PanelApp page={token} />
      </Suspense>
    )
  if (page === 'design')
    return (
      <Suspense fallback={null}>
        <DesignPage />
      </Suspense>
    )
  if (page === 'teste') return <HomePage />
  return <CustomerApp page={page} token={token} />
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
