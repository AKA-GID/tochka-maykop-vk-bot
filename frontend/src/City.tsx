import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { House, LocateFixed, Minus, Plus } from 'lucide-react'
import { DomEvent, divIcon, marker, latLngBounds, point, type Map } from 'leaflet'
import { inCity } from './boundary'
import { groupPoints, type Group } from './cluster'
import { addBasemap, createCityMap, mobile } from './cityMap'
import { categories, labels, quantity, type Report } from './reports'

type Props = {
  items: Report[]
  selected?: Report
  hovered?: number
  highlight: (id?: number) => void
  onPick: (item: Report) => void
  onGroup: (items: Report[]) => void
  onClear: () => void
}

function Ring({ items }: { items: Report[] }) {
  const counts = categories.map(category => items.filter(item => item.category === category).length)
  return <>
    <svg viewBox="0 0 48 48" aria-hidden="true">
      {counts.map((count, i) => {
        if (!count) return null
        const share = 100 * count / items.length
        const offset = 100 * counts.slice(0, i).reduce((a, b) => a + b, 0) / items.length
        const gap = share === 100 ? 0 : Math.min(1.3, share / 2)
        return <circle key={i} className={categories[i]} cx="24" cy="24" r="21.5" pathLength="100"
          fill="none" stroke="var(--cat)" strokeWidth="5" strokeDasharray={String(share - gap) + ' 100'}
          strokeDashoffset={-offset} />
      })}
    </svg>
    <b className={items.length >= 1000 ? "compact" : ""}>{items.length >= 10000 ? "9999+" : items.length}</b>
  </>
}

type CityView = ReturnType<typeof createCityMap>

type PinProps = {
  view: CityView
  group: Group<Report>
  zoom: number
  chosen?: Report
  active: boolean
  onOpen: () => void
  highlight: Props['highlight']
}

function Pin({ view, group, zoom, chosen, active, onOpen, highlight }: PinProps) {
  const { city } = view
  const clustered = group.items.length > 1
  const many = clustered && !chosen
  const item = chosen ?? group.items[0]
  const title = labels[item.category] + ' · ' + item.title + ' · ' + item.place + ' №' + item.id
  const label = clustered ? (chosen ? title + '. ' : '') + quantity(group.items.length) + ' рядом' : title
  // Leaflet positions the outer node. React owns the accessible, animated button inside.
  const node = useMemo(() => document.createElement('div'), [])
  const pin = useMemo(() => marker(city.unproject(point(group.x, group.y), zoom), {
    icon: divIcon({ className: 'anchor', iconSize: [0, 0], html: node }),
    interactive: false, keyboard: false,
  }), [city, group, zoom, node])

  useEffect(() => {
    DomEvent.disableClickPropagation(node)
    pin.addTo(city)
    return () => { pin.remove() }
  }, [pin, city, node])

  useEffect(() => {
    pin.setLatLng(chosen ? [chosen.lat, chosen.lon] : city.unproject(point(group.x, group.y), zoom))
    pin.setZIndexOffset(active ? 3000 : 0)
  }, [pin, city, chosen, group, zoom, active])

  return createPortal(<button className={'pin ' + (many ? 'cluster' : item.category) +
      (active ? ' active' : '') + (chosen ? ' chosen' : '')}
    data-id={many ? undefined : item.id} data-count={group.items.length} aria-label={label}
    aria-pressed={many ? undefined : !!chosen}
    onFocus={e => {
      if (!e.currentTarget.matches(':focus-visible')) return
      const { lat, lng } = pin.getLatLng()
      view.reveal([lat, lng])
    }}
    onPointerEnter={e => { if (!many && e.pointerType === 'mouse') highlight(item.id) }}
    onPointerLeave={() => highlight()}
    onClick={e => { e.stopPropagation(); onOpen() }}>
    <span className="badge" key={many ? 'group-' + group.items.length : item.id}>
      {many ? <Ring items={group.items}/> : <i className="object"/>}
      {chosen && clustered && <span className="neighbors">+{group.items.length - 1}</span>}
    </span>
    <span className="hint">{many ? label : item.title}</span>
  </button>, node)
}

export default function City({ items, selected, hovered, highlight, onPick, onGroup, onClear }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const area = useRef<HTMLDivElement>(null)
  const [view, setView] = useState<CityView>()
  const city = view?.city
  const [zoom, setZoom] = useState(13)
  const [loaded, setLoaded] = useState(false)
  const [tileError, setTileError] = useState(false)
  const [attempt, retry] = useState(0)
  const [viewport, setViewport] = useState<ReturnType<Map['getBounds']>>()

  useEffect(() => {
    const next = createCityMap(container.current!, area.current!)
    const map = next.city
    map.on('moveend', () => {
      setZoom(map.getZoom())
      setViewport(map.getBounds().pad(.15))
    })
    next.reset(true)
    setView(next)
    return () => { map.remove() }
  }, [])

  useEffect(() => {
    if (!city) return
    const controller = new AbortController()
    void addBasemap(city, controller.signal, () => setLoaded(true), () => setTileError(true))
    return () => controller.abort()
  }, [city, attempt])

  useEffect(() => {
    city?.on('click', onClear)
    return () => { city?.off('click', onClear) }
  }, [city, onClear])

  const groups = useMemo(() => {
    if (!city) return []
    const result = groupPoints(items, item => city.project([item.lat, item.lon], zoom))
    // At a bend in the perimeter a group's centroid can fall outside the city.
    for (const group of result) {
      if (group.items.length < 2) continue
      const center = city.unproject(point(group.x, group.y), zoom)
      if (!inCity(center.lat, center.lng)) {
        const first = group.items[0]
        const anchor = city.project([first.lat, first.lon], zoom)
        group.x = anchor.x
        group.y = anchor.y
      }
    }
    return result
  }, [city, zoom, items])

  useEffect(() => {
    if (selected) view?.reveal([selected.lat, selected.lon])
  }, [selected, view])

  function openGroup(group: Group<Report>) {
    if (!view) return
    const map = view.city
    const bounds = latLngBounds(group.items.map(r => [r.lat, r.lon]))
    const coincident = bounds.getNorthEast().equals(bounds.getSouthWest())
    // The local list always works, even for points no amount of zoom can separate.
    const target = coincident ? map.getZoom() : Math.min(map.getMaxZoom(), map.getZoom() + 2)
    if (mobile() || target !== map.getZoom()) {
      view.focusGroup(bounds, target)
    }
    onGroup(group.items)
  }

  return <section aria-label="Карта Майкопа">
    <div ref={container} className="map"/>
    <div ref={area} className="overview-area" aria-hidden="true"/>
    {view && groups.map(group => {
      const chosen = selected && group.items.includes(selected) ? selected : undefined
      if (!chosen && !viewport?.contains(view.city.unproject(point(group.x, group.y), zoom))) return null
      const active = !!chosen || (hovered !== undefined && group.items.some(item => item.id === hovered))
      return <Pin key={group.items[0].id} {...{ group, view, zoom, active, chosen, highlight }}
        onOpen={() => {
          highlight()
          if (group.items.length === 1) onPick(group.items[0])
          else openGroup(group)
        }}/>
    })}
    {view && <div className="controls">
      <div>
        <button aria-label="Приблизить" disabled={zoom >= view.city.getMaxZoom()} onClick={() => view.zoomBy(1)}><Plus/></button>
        <button aria-label="Отдалить" disabled={zoom <= view.city.getMinZoom()} onClick={() => view.zoomBy(-1)}><Minus/></button>
      </div>
      <button aria-label="Вернуться к центру Майкопа" title="В центр Майкопа" onClick={() => {
        onClear()
        view.reset()
      }}><LocateFixed/></button>
      {selected && <button className="house" aria-label="Приблизить к домам" title="Приблизить к домам"
        onClick={() => view.focusReport([selected.lat, selected.lon])}><House/></button>}
    </div>}
    {!loaded && !tileError && <p className="loading-map" role="status">Загружаем карту…</p>}
    {tileError && <div className="warning" role="status">Карта загружена не полностью
      <button onClick={() => { setLoaded(false); setTileError(false); retry(n => n + 1) }}>Повторить</button>
    </div>}
  </section>
}
