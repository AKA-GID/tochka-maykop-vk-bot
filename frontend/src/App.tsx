import { useEffect, useRef, useState } from 'react'
import { control, map, tileLayer, type Map, type TileLayer } from 'leaflet'
import 'leaflet/dist/leaflet.css'
import './App.css'

const MAYKOP: [number, number] = [44.609, 40.1]
const CITY_ZOOM = 13

export default function App() {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<Map | null>(null)
  const tilesRef = useRef<TileLayer | null>(null)
  const [tileError, setTileError] = useState(false)

  useEffect(() => {
    if (!containerRef.current) return

    const cityMap = map(containerRef.current, { zoomControl: false }).setView(MAYKOP, CITY_ZOOM)
    const tiles = tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    })
    tiles.on('loading', () => setTileError(false))
    tiles.on('tileerror', () => setTileError(true))
    tiles.addTo(cityMap)
    control.zoom({ zoomInTitle: 'Приблизить', zoomOutTitle: 'Отдалить' }).addTo(cityMap)
    control.scale({ imperial: false }).addTo(cityMap)
    mapRef.current = cityMap
    tilesRef.current = tiles

    return () => {
      tiles.off('loading')
      tiles.off('tileerror')
      cityMap.remove()
      tilesRef.current = null
      mapRef.current = null
    }
  }, [])

  return (
    <main className="city">
      <header className="city-header">
        <h1><span className="city-pin" aria-hidden="true" />Точка Майкоп</h1>
        <button type="button" onClick={() => mapRef.current?.setView(MAYKOP, CITY_ZOOM)}>
          К центру города
        </button>
      </header>
      <section className="map-panel" aria-label="Интерактивная карта Майкопа">
        <div ref={containerRef} className="city-map" aria-label="Карта Майкопа" />
        {tileError && (
          <div className="map-notice" role="status">
            Часть карты не загрузилась.
            <button type="button" onClick={() => tilesRef.current?.redraw()}>Повторить</button>
          </div>
        )}
      </section>
    </main>
  )
}
