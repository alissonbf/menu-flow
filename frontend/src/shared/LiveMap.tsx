import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { leafletLayer } from 'protomaps-leaflet'
import { useEffect, useRef, useState } from 'react'
import { Notice } from './ui'

// Arquivo do próprio servidor, baixado por app.download_map: funciona sem internet.
const MAP_URL = '/map/sao-paulo.pmtiles'

export interface Position {
  lat: number
  lng: number
  accuracy: number
  age_seconds: number
}

/** Mapa de São Paulo com um ponto, como a posição do entregador. */
export function LiveMap({ position }: { position: Position | null }) {
  const container = useRef<HTMLDivElement>(null)
  const layers = useRef<{ map: L.Map; dot: L.CircleMarker; area: L.Circle } | null>(null)

  const [missing, setMissing] = useState(false)

  useEffect(() => {
    fetch(MAP_URL, { method: 'HEAD' })
      .then((answer) => setMissing(answer.status === 404))
      .catch(() => {})
  }, [])

  useEffect(() => {
    const map = L.map(container.current!, { maxZoom: 19 })
    const streets = leafletLayer({
      url: MAP_URL,
      flavor: 'light',
      lang: 'pt',
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>, Protomaps',
    }) as unknown as L.Layer
    streets.addTo(map)
    // O Leaflet pinta com atributos do SVG, que não aceitam var(): lê o valor do tema.
    const theme = getComputedStyle(document.documentElement)
    const accent = theme.getPropertyValue('--color-accent').trim()
    const border = theme.getPropertyValue('--color-surface').trim()
    const area = L.circle([0, 0], { radius: 0, weight: 1, color: accent })
    const dot = L.circleMarker([0, 0], { radius: 9, color: border, fillColor: accent, fillOpacity: 1 })
    layers.current = { map, dot, area }
    return () => {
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
      {missing && <Notice tone="attention">O mapa ainda não foi baixado no servidor.</Notice>}
      <div className="map" ref={container} />
    </>
  )
}
