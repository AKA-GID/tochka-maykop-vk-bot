import { useEffect, useMemo, useRef, useState } from 'react'
import { ArrowLeft, ChevronRight, Crosshair, Droplets, Grid2X2, LampDesk, List, MapPin, Milestone, Route, Search, X } from 'lucide-react'
import '@fontsource-variable/manrope'
import Panorama from './Panorama'
import { control, divIcon, featureGroup, marker, tileLayer, type Map, type TileLayer } from 'leaflet'
import { demo, loadReports, type Report } from './reports'
import { CITY_BOUNDS, CITY_ZOOM, MAYKOP, clipBoundaryTile, createCityMap } from './cityMap'
import 'leaflet/dist/leaflet.css'
import './App.css'

function categoryStyle(category?: string) {
  switch (category) {
    case 'Тротуары': return { Icon: Grid2X2, color: 'coral' }
    case 'Освещение': return { Icon: LampDesk, color: 'amber' }
    case 'Водоотведение': return { Icon: Droplets, color: 'blue' }
    case 'Дорожные знаки': return { Icon: Milestone, color: 'violet' }
    case 'Разметка': return { Icon: Route, color: 'green' }
    default: return { Icon: MapPin, color: 'green' }
  }
}

function ReportIcon({ report }: { report: Report }) {
  const { Icon, color } = categoryStyle(report.category)
  return <span className={'symbol ' + color}><Icon size={21} /></span>
}

export default function App() {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<Map | null>(null)
  const tilesRef = useRef<TileLayer | null>(null)
  const [tileError, setTileError] = useState(false)
  const [reports, setReports] = useState<Report[]>([])
  const [message, setMessage] = useState('Загрузка заявок…')
  const [open, setOpen] = useState(() => window.innerWidth >= 760)
  const [query, setQuery] = useState('')
  const visible = useMemo(() => {
    const term = query.trim().toLowerCase()
    return reports.filter(report => [report.title, report.place, report.description, report.category, '№' + report.id]
      .some(value => value?.toLowerCase().includes(term)))
  }, [reports, query])
  const [selected, setSelected] = useState<Report | null>(null)
  const drawer = useRef<HTMLElement>(null)
  const toggle = useRef<HTMLButtonElement>(null)
  const resetToCity = useRef(false)

  function highlightMarker(id: number, highlighted: boolean) {
    const pin = containerRef.current?.querySelector(`[data-report="${id}"]`)
    pin?.classList.toggle('highlight', highlighted)
  }

  function choose(report: Report) {
    setOpen(true)
    setSelected(report)
    toggle.current?.focus({ preventScroll: true })
  }

  function closePanel() {
    setQuery('')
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
    if (!cityMap) return
    cityMap.invalidateSize({ animate: false })
    if (!visible.length && !resetToCity.current) return
    const points = featureGroup().addTo(cityMap)
    for (const report of visible) {
      const active = selected === report
      const label = 'Заявка №' + report.id + ', ' + report.place
      const point = marker([report.lat, report.lon], {
        icon: divIcon({
          className: 'report-pin ' + categoryStyle(report.category).color + (active ? ' active' : ''),
          html: String(report.id),
          iconSize: [44, 34],
          iconAnchor: [22, 40],
        }),
        title: label,
        zIndexOffset: active ? 1000 : 0,
      }).addTo(points)
      const element = point.getElement()
      element?.setAttribute('aria-label', label)
      element?.setAttribute('data-report', String(report.id))
      point.on('click', () => choose(report))
    }

    function showReports() {
      if (!cityMap) return
      const narrow = window.innerWidth < 760
      const bottom = open && narrow ? (drawer.current?.offsetHeight ?? 0) + 32 : 48
      const bounds = selected ? [[selected.lat, selected.lon] as [number, number]] : points.getBounds()
      cityMap.fitBounds(bounds, {
        paddingTopLeft: [44, 68], paddingBottomRight: [36, bottom],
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
  }, [visible, selected, open])

  return (
    <main className="city" onKeyDown={event => {
      if (open && event.key === 'Escape') closePanel()
    }}>
      <header className="city-header">
        <h1><span className="brand"><MapPin size={31} strokeWidth={2.5} /></span>Точка Майкоп</h1>
        {demo && <span className="demo-label">Демо</span>}
        <Panorama />
        <button className="center" type="button" aria-label="К центру города" onClick={() => {
          if (open && reports.length) {
            resetToCity.current = true
            closePanel()
          } else {
            mapRef.current?.setView(MAYKOP, CITY_ZOOM)
          }
        }}>
          <Crosshair size={18} /><span>К центру города</span>
        </button>
      </header>
      <section className={'map-panel' + (open ? ' expanded' : '')} aria-label="Интерактивная карта Майкопа">
        <div ref={containerRef} className="city-map" aria-label="Карта Майкопа" />
        <aside ref={drawer} className={'reports' + (open ? ' open' : '')} aria-label="Заявки">
          <button type="button" className="drawer-toggle" ref={toggle}
            aria-expanded={open} aria-controls="report-list"
            aria-label={open ? 'Закрыть заявки' : 'Открыть заявки'}
            onClick={() => open ? closePanel() : setOpen(true)}>
            {open ? <X size={20} /> : <><List size={19} />Заявки <b>{reports.length}</b></>}
          </button>
          <div id="report-list" inert={!open}>
            {!selected && <>
              <h2>Заявки города <b>{visible.length}</b></h2>
              <label className="search">
                <Search size={18} />
                <input type="search" aria-label="Поиск заявок" placeholder="Номер, место или проблема" value={query}
                  onChange={event => setQuery(event.target.value)} />
              </label>
            </>}
            {message && <p role="status">{message}</p>}
            {!message && !visible.length && <p role="status">Заявок не найдено. <button className="clear" onClick={() => setQuery('')}>Очистить поиск</button></p>}
            {selected ? (
              <article aria-live="polite">
                <button className="back" type="button" onClick={() => {
                  setSelected(null)
                  toggle.current?.focus({ preventScroll: true })
                }}><ArrowLeft size={17} />К списку</button>
                <div className="detail-title">
                  <ReportIcon report={selected} />
                  <div><small>Заявка №{selected.id}</small><h3>{selected.title || selected.category || selected.place}</h3></div>
                </div>
                <dl>
                  <dt>Место</dt><dd>{selected.place}</dd>
                  <dt>Описание</dt><dd>{selected.description}</dd>
                </dl>
              </article>
            ) : (
              <ul>
                {visible.map(report => (
                  <li key={report.id}>
                    <button type="button" onClick={() => choose(report)}
                      onMouseEnter={() => highlightMarker(report.id, true)}
                      onMouseLeave={() => highlightMarker(report.id, false)}
                      onFocus={() => highlightMarker(report.id, true)}
                      onBlur={() => highlightMarker(report.id, false)}>
                      <ReportIcon report={report} />
                      <span className="summary">
                        <strong>{report.title || report.category || 'Заявка'}</strong>
                        <span><small>№{report.id}</small> {report.place}</span>
                      </span>
                      <ChevronRight size={17} />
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
