import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useRef, useState } from 'react'
import { request } from '../api'
import { Notice } from './ui'

const CREDIT = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
// Arquivo do próprio servidor, baixado por app.download_map: funciona sem internet.
const LOCAL_MAP_URL = '/map/sao-paulo.pmtiles'

async function localStreets() {
  const file = await fetch(LOCAL_MAP_URL, { method: 'HEAD' })
  if (!file.ok) throw new Error('Mapa não baixado')
  const { leafletLayer } = await import('protomaps-leaflet')
  return leafletLayer({
    url: LOCAL_MAP_URL,
    flavor: 'light',
    lang: 'pt',
    attribution: `${CREDIT}, Protomaps`,
  }) as unknown as L.Layer
}

const onlineStreets = () =>
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: CREDIT })

/** O servidor diz qual mapa usar, conforme MENU_FLOW_OFFLINE. */
async function loadStreets() {
  const features = await request<{ local_map: boolean }>('/api/features')
  return features.local_map ? localStreets() : onlineStreets()
}

export interface Position {
  lat: number
  lng: number
  accuracy: number
  age_seconds: number
}

/** Mapa com um ponto, como a posição do entregador. */
export function LiveMap({ position }: { position: Position | null }) {
  const container = useRef<HTMLDivElement>(null)
  const layers = useRef<{ map: L.Map; dot: L.CircleMarker; area: L.Circle } | null>(null)

  const [missing, setMissing] = useState(false)

  useEffect(() => {
    const map = L.map(container.current!, { maxZoom: 19 })
    let removed = false
    loadStreets().then(
      (streets) => removed || streets.addTo(map),
      () => removed || setMissing(true),
    )
    // O Leaflet pinta com atributos do SVG, que não aceitam var(): lê o valor do tema.
    const theme = getComputedStyle(document.documentElement)
    const accent = theme.getPropertyValue('--color-accent').trim()
    const border = theme.getPropertyValue('--color-surface').trim()
    const area = L.circle([0, 0], { radius: 0, weight: 1, color: accent })
    const dot = L.circleMarker([0, 0], { radius: 9, color: border, fillColor: accent, fillOpacity: 1 })
    layers.current = { map, dot, area }
    return () => {
      removed = true
      map.remove()
      layers.current = null
    }
  }, [])

  useEffect(() => {
    if (!layers.current || !position) return
    const { map, dot, area } = layers.current
    const point: L.LatLngTuple = [position.lat, position.lng]
    area.setLatLng(point).setRadius(position.accuracy)
    dot.setLatLng(point)
    if (!map.hasLayer(dot)) {
      map.setView(point, 16)
      area.addTo(map)
      dot.addTo(map)
    } else {
      // Só acompanha quando o ponto chega perto da borda: quem arrastou o mapa não é puxado de volta.
      if (!map.getBounds().pad(-0.15).contains(point)) map.panTo(point)
    }
  }, [position])

  return (
    <>
      {missing && <Notice tone="attention">As ruas do mapa não puderam ser carregadas.</Notice>}
      <div className="map" ref={container} />
    </>
  )
}
