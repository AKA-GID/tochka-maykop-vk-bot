import { useEffect, useRef, useState } from 'react'
import { control, divIcon, featureGroup, marker, tileLayer, type Map, type TileLayer } from 'leaflet'
import { demo, loadReports, type Report } from './reports'
import { CITY_BOUNDS, CITY_ZOOM, MAYKOP, clipBoundaryTile, createCityMap } from './cityMap'
import 'leaflet/dist/leaflet.css'
import './App.css'

export default function App() {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<Map | null>(null)
  const tilesRef = useRef<TileLayer | null>(null)
  const [tileError, setTileError] = useState(false)
  const [reports, setReports] = useState<Report[]>([])
  const [message, setMessage] = useState('Загрузка заявок…')
  const [open, setOpen] = useState(false)
  const [selected, setSelected] = useState<Report | null>(null)
  const drawer = useRef<HTMLElement>(null)
  const toggle = useRef<HTMLButtonElement>(null)
  const resetToCity = useRef(false)

  function choose(report: Report) {
    setOpen(true)
    setSelected(report)
    toggle.current?.focus({ preventScroll: true })
  }

  function closePanel() {
    setOpen(false)
    setSelected(null)
    toggle.current?.focus()
  }

  useEffect(() => {
    const request = new AbortController()
    loadReports(request.signal).then(items => {
      if (request.signal.aborted) return
      setReports(items)
      setMessage(items.length ? '' : 'Опубликованных заявок пока нет.')
    }).catch(error => {
      if (!request.signal.aborted) {
        setMessage(error instanceof TypeError || error instanceof SyntaxError
          ? 'Не удалось загрузить заявки.' : error.message)
      }
    })
    return () => request.abort()
  }, [])

  useEffect(() => {
    if (!containerRef.current) return

    const cityMap = createCityMap(containerRef.current)
    const tiles = tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      bounds: CITY_BOUNDS,
      noWrap: true,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    })
    tiles.on('tileloadstart', clipBoundaryTile)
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

  useEffect(() => {
    const cityMap = mapRef.current
    if (!cityMap || !reports.length) return
    const points = featureGroup().addTo(cityMap)
    for (const report of reports) {
      const active = selected === report
      const label = 'Заявка №' + report.id + ', ' + report.place
      const point = marker([report.lat, report.lon], {
        icon: divIcon({
          className: active ? 'report-pin active' : 'report-pin',
          html: String(report.id),
          iconSize: [40, 36],
          iconAnchor: [20, 36],
        }),
        title: label,
        zIndexOffset: active ? 1000 : 0,
      }).addTo(points)
      point.getElement()?.setAttribute('aria-label', label)
      point.on('click', () => choose(report))
    }

    function showReports() {
      if (!cityMap) return
      const panelWidth = open ? drawer.current?.offsetWidth ?? 0 : 0
      const narrow = cityMap.getSize().x < 700
      const right = narrow ? 20 : panelWidth + 32
      const bottom = open && narrow ? (drawer.current?.offsetHeight ?? 0) + 32 : 32
      const bounds = selected ? [[selected.lat, selected.lon] as [number, number]] : points.getBounds()
      cityMap.fitBounds(bounds, {
        paddingTopLeft: [24, 56], paddingBottomRight: [right, bottom],
        maxZoom: selected ? 16 : CITY_ZOOM, animate: false,
      })
    }
    if (resetToCity.current) {
      resetToCity.current = false
      cityMap.setView(MAYKOP, CITY_ZOOM)
    } else {
      showReports()
    }
    cityMap.on('resize', showReports)
    return () => {
      cityMap.off('resize', showReports)
      points.remove()
    }
  }, [reports, selected, open])

  return (
    <main className="city" onKeyDown={event => {
      if (open && event.key === 'Escape') closePanel()
    }}>
      <header className="city-header">
        <h1><span className="city-pin" aria-hidden="true" />Точка Майкоп</h1>
        <button type="button" onClick={() => {
          if (open && reports.length) {
            resetToCity.current = true
            closePanel()
          } else {
            mapRef.current?.setView(MAYKOP, CITY_ZOOM)
          }
        }}>
          К центру города
        </button>
      </header>
      <section className="map-panel" aria-label="Интерактивная карта Майкопа">
        <div ref={containerRef} className="city-map" aria-label="Карта Майкопа" />
        {demo && !open && <span className="demo-label">Демо · Примеры заявок</span>}
        <aside ref={drawer} className={'reports' + (open ? ' open' : '')} aria-label="Заявки">
          <button type="button" className="drawer-toggle" ref={toggle}
            aria-expanded={open} aria-controls="report-list"
            aria-label={open ? 'Закрыть заявки' : 'Открыть заявки'}
            onClick={() => open ? closePanel() : setOpen(true)}>
            <span aria-hidden="true">{open ? '›' : '‹'}</span>
            {!open && <>Заявки · {reports.length}</>}
          </button>
          <div id="report-list" inert={!open}>
            <h2>Заявки <span>{reports.length}{demo && ' · Демо'}</span></h2>
            {message && <p role="status">{message}</p>}
            {selected ? (
              <article aria-live="polite">
                <button className="back" type="button" onClick={() => {
                  setSelected(null)
                  toggle.current?.focus({ preventScroll: true })
                }}>← Все заявки</button>
                <h3>Заявка №{selected.id}</h3>
                <dl>
                  <dt>Место</dt><dd>{selected.place}</dd>
                  <dt>Описание</dt><dd>{selected.description}</dd>
                </dl>
              </article>
            ) : (
              <ul>
                {reports.map(report => (
                  <li key={report.id}>
                    <button type="button" onClick={() => choose(report)}>
                      <strong>№{report.id}</strong>
                      <span>{report.place}</span>
                      <span aria-hidden="true">›</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </aside>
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
