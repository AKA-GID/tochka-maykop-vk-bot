import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from 'react'
import { createPortal } from 'react-dom'
import { LocateFixed, Minus, Plus } from 'lucide-react'
import { DomEvent, divIcon, marker, latLngBounds, point, type Map } from 'leaflet'
import { inCity } from './boundary'
import { groupPoints, type Group } from './cluster'
import { addBasemap, createCityMap, focusPoint, mobile, reduced, resetView } from './cityMap'
import { categories, labels, quantity, type Report } from './reports'

type Props = {
  items: Report[]
  panel: RefObject<HTMLElement | null>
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

function reveal(city: Map, location: [number, number], left: number, bottom: number) {
  city.panInside(location, {
    paddingTopLeft: [left + 60, mobile() ? 116 : 166],
    paddingBottomRight: [90, bottom], duration: .24, animate: !reduced(),
  })
}

type PinProps = {
  city: Map
  group: Group<Report>
  zoom: number
  chosen?: Report
  active: boolean
  panel: Props['panel']
  onOpen: () => void
  highlight: Props['highlight']
}

function Pin({ city, group, zoom, chosen, active, panel, onOpen, highlight }: PinProps) {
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
      const rect = panel.current?.getBoundingClientRect()
      reveal(city, [lat, lng], mobile() ? 0 : Math.max(0, rect?.right ?? 0),
        mobile() ? (rect?.height ?? 0) + 52 : 50)
    }}
    onPointerEnter={e => { if (!many && e.pointerType === 'mouse') highlight(item.id) }}
    onPointerLeave={() => highlight()}
    onClick={e => { e.stopPropagation(); onOpen() }}>
    <span className="badge" key={many ? group.items.length : item.category}>
      {many ? <Ring items={group.items}/> : <i className="object"/>}
      {chosen && clustered && <span className="neighbors">+{group.items.length - 1}</span>}
    </span>
    <span className="hint">{many ? label : item.title}</span>
  </button>, node)
}

export default function City({ items, panel, selected, hovered, highlight, onPick, onGroup, onClear }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const [city, setCity] = useState<Map>()
  const [zoom, setZoom] = useState(13)
  const [loaded, setLoaded] = useState(false)
  const [tileError, setTileError] = useState(false)
  const [viewport, setViewport] = useState<ReturnType<Map['getBounds']>>()

  const panelWidth = useCallback(() => {
    const element = panel.current
    return mobile() || !element || element.closest('.wide') ? 0 : element.offsetLeft + element.offsetWidth
  }, [panel])

  useEffect(() => {
    const map = createCityMap(container.current!, panelWidth)
    const controller = new AbortController()
    map.on('moveend', () => {
      setZoom(map.getZoom())
      setViewport(map.getBounds().pad(.15))
    })
    resetView(map, panelWidth(), true)
    setCity(map)
    void addBasemap(map, controller.signal, () => setLoaded(true), () => setTileError(true))
    return () => {
      controller.abort()
      map.remove()
    }
  }, [panelWidth])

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
    if (!selected || !city) return
    reveal(city, [selected.lat, selected.lon], panelWidth(), mobile() ? Math.min(360, city.getSize().y * .52) : 50)
  }, [selected, city, panelWidth])

  function openGroup(map: Map, group: Group<Report>) {
    const bounds = latLngBounds(group.items.map(r => [r.lat, r.lon]))
    const coincident = bounds.getNorthEast().equals(bounds.getSouthWest())
    // The local list always works, even for points no amount of zoom can separate.
    const target = coincident ? map.getZoom() : Math.min(map.getMaxZoom(), map.getZoom() + 2)
    if (mobile() || target !== map.getZoom()) {
      focusPoint(map, bounds.getCenter(), target, panelWidth(), false, map.getSize().y * .25 - 30)
    }
    onGroup(group.items)
  }

  return <section aria-label="Карта Майкопа">
    <div ref={container} className="map"/>
    {city && groups.map(group => {
      const chosen = selected && group.items.includes(selected) ? selected : undefined
      if (!chosen && !viewport?.contains(city.unproject(point(group.x, group.y), zoom))) return null
      const active = !!chosen || (hovered !== undefined && group.items.some(item => item.id === hovered))
      return <Pin key={group.items[0].id} {...{ group, city, zoom, panel, active, chosen, highlight }}
        onOpen={() => {
          highlight()
          if (group.items.length === 1) onPick(group.items[0])
          else openGroup(city, group)
        }}/>
    })}
    {city && <div className="controls">
      <div>
        <button aria-label="Приблизить" disabled={zoom >= city.getMaxZoom()} onClick={() => city.zoomIn()}><Plus/></button>
        <button aria-label="Отдалить" disabled={zoom <= city.getMinZoom()} onClick={() => city.zoomOut()}><Minus/></button>
      </div>
      <button aria-label="Вернуться к центру Майкопа" title="В центр Майкопа" onClick={() => {
        onClear()
        resetView(city, panelWidth())
      }}><LocateFixed/></button>
    </div>}
    {!loaded && !tileError && <p className="loading-map" role="status">Загружаем карту…</p>}
    {tileError && <p className="warning">Не удалось загрузить часть карты</p>}
  </section>
}
