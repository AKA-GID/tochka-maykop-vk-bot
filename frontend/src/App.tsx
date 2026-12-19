import { useEffect, useMemo, useRef, useState } from 'react'
import { ArrowUpRight, CheckCheck, ChevronDown, ChevronRight, Crosshair, Layers, Lightbulb,
  List, MapPin, Milestone, Minus, Plus, Trash2, Trees, X } from 'lucide-react'
import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import '@fontsource-variable/manrope'
import Panorama from './Panorama'
import { control, divIcon, featureGroup, marker, tileLayer, type Map } from 'leaflet'
import { labels, loadReports, type Category, type Report } from './reports'
import { CITY_BOUNDS, CITY_ZOOM, MAYKOP, clipBoundaryTile, createCityMap } from './cityMap'
import 'leaflet/dist/leaflet.css'
import './App.css'

const icons = { roads: Milestone, lighting: Lightbulb, trash: Trash2, trees: Trees, other: MapPin }
const categories = Object.keys(labels) as Category[]
const mobile = () => window.matchMedia('(max-width: 760px)').matches
const duration = .22

function Summary({ item }: { item: Report }) {
  const Icon = icons[item.category]
  return <>
    <span className="symbol"><Icon size={23}/></span>
    <span className="copy">
      <span className="label">{labels[item.category]}</span>
      <strong>{item.title}</strong>
      <span className="meta"><CheckCheck size={16}/> Проверено <span>·</span> № {item.id}</span>
    </span>
  </>
}

function Details({ item }: { item: Report }) {
  return <a className="coords" href={`https://yandex.ru/maps/?pt=${item.lon},${item.lat}&z=18`}
    target="_blank" rel="noreferrer" aria-label={'Открыть на Яндекс Картах: ' + item.lat + ', ' + item.lon}><MapPin size={17}/>{item.lat.toFixed(5)}, {item.lon.toFixed(5)}
    <ArrowUpRight size={16}/></a>
}

export default function App() {
  const container = useRef<HTMLDivElement>(null)
  const filters = useRef<HTMLElement>(null)
  const browse = useRef<HTMLButtonElement>(null)
  const collapse = useRef<HTMLButtonElement>(null)
  const restoreFocus = useRef(false)
  const map = useRef<Map | null>(null)
  const [tileError, setTileError] = useState(false)
  const [reports, setReports] = useState<Report[]>([])
  const [state, setState] = useState<'loading' | 'error' | 'ready'>('loading')
  const [attempt, retry] = useState(0)
  const [filter, setFilter] = useState<Category | null>(null)
  const [list, setList] = useState(false)
  const [selected, select] = useState<Report | null>(null)
  const [hover, highlight] = useState<number>()
  const reduced = useReducedMotion()
  const transition = { duration: reduced ? 0 : duration }
  const visible = useMemo(() => reports.filter(r => !filter || r.category === filter), [reports, filter])
  const active = hover ?? selected?.id
  const message = state === 'loading' ? 'Загрузка заявок…' : state === 'error' ?
    'Не удалось загрузить заявки' : !visible.length ? 'По этому фильтру заявок пока нет' : ''

  useEffect(() => {
    const refresh = () => retry(count => count + 1)
    window.addEventListener('focus', refresh)
    return () => window.removeEventListener('focus', refresh)
  }, [])

  useEffect(() => {
    const request = new AbortController()
    loadReports(request.signal).then(items => {
      if (!request.signal.aborted) {
        setReports(items)
        select(current => items.find(item => item.id === current?.id) ?? null)
        setState('ready')
      }
    }).catch(() => {
      if (!request.signal.aborted) {
        setReports([])
        select(null)
        setList(false)
        setState('error')
      }
    })
    return () => request.abort()
  }, [attempt])

  useEffect(() => {
    const city = createCityMap(container.current!)
    map.current = city
    const tiles = tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, bounds: CITY_BOUNDS, noWrap: true,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    })
    tiles.on('tileloadstart', clipBoundaryTile)
    tiles.on('loading', () => setTileError(false))
    tiles.on('tileerror', () => setTileError(true))
    tiles.addTo(city)
    city.attributionControl.setPrefix(false)
    control.scale({ imperial: false }).addTo(city)
    city.on('click', () => { select(null); setList(false) })
    return () => {
      city.remove()
      map.current = null
    }
  }, [])

  useEffect(() => {
    const points = featureGroup().addTo(map.current!)
    for (const item of visible) {
      const badge = document.createElement('span')
      const icon = filters.current?.querySelector('.' + item.category + ' svg')
      if (icon) badge.append(icon.cloneNode(true))
      const pin = marker([item.lat, item.lon], {
        title: labels[item.category] + ' · ' + item.title + ' №' + item.id,
        icon: divIcon({ className: 'pin ' + item.category, iconSize: [44, 50], iconAnchor: [22, 48],
          html: badge })
      }).addTo(points)
      const element = pin.getElement()!
      element.dataset.id = String(item.id)
      element.setAttribute('aria-label', pin.options.title!)
      function open() {
        select(item)
        setList(false)
        highlight(undefined)
      }
      pin.on('click', open)
      element.onkeydown = event => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault()
          event.stopPropagation()
          open()
        }
      }
      pin.on('mouseover', () => { if (window.matchMedia('(hover:hover)').matches) highlight(item.id) })
      pin.on('mouseout', () => highlight(undefined))
    }
    return () => { points.remove() }
  }, [visible])

  useEffect(() => {
    container.current?.querySelectorAll<HTMLElement>('.pin').forEach(pin => {
      pin.classList.toggle('active', pin.dataset.id === String(active))
      pin.setAttribute('aria-pressed', String(pin.dataset.id === String(selected?.id)))
    })
  }, [active, selected, visible])

  useEffect(() => {
    if (!selected) return
    map.current?.panInside([selected.lat, selected.lon], {
      paddingTopLeft: [50, 120], paddingBottomRight: [50, mobile() ? 215 : 45],
      animate: !reduced, duration
    })
    if (!mobile()) {
      const timer = window.setTimeout(() => {
        document.getElementById('card-' + selected.id)?.scrollIntoView({
          block: 'nearest', behavior: reduced ? 'instant' : 'smooth'
        })
      }, reduced ? 0 : duration * 1000)
      return () => window.clearTimeout(timer)
    }
  }, [selected, reduced])

  useEffect(() => {
    if (!mobile()) return
    if (list) collapse.current?.focus({ preventScroll: true })
    else if (selected) document.getElementById('close-' + selected.id)?.focus({ preventScroll: true })
    else if (restoreFocus.current) browse.current?.focus({ preventScroll: true })
    restoreFocus.current = false
  }, [list, selected])

  function dismiss() {
    restoreFocus.current = true
    select(null)
    highlight(undefined)
    setList(false)
  }

  function apply(category: Category | null) {
    setFilter(category)
    select(null)
    highlight(undefined)
    setList(false)
  }

  return <main onKeyDown={event => {
    if (event.key === 'Escape' && (list || selected)) dismiss()
  }}>
    <header>
      <h1><MapPin size={35} strokeWidth={2.6}/>Точка Майкоп</h1>
      <Panorama/>
      <a className="report" href="https://vk.me/tochka_maykop" rel="noreferrer" target="_blank">
        Сообщить в ВК <ArrowUpRight size={18}/>
      </a>
    </header>
    <section aria-label="Карта Майкопа">
      <div className="map" ref={container}/>
      <nav ref={filters} aria-label="Категории">
        <button aria-pressed={!filter} onClick={() => apply(null)}><Layers size={17}/>Все</button>
        {categories.map(category => {
          const Icon = icons[category]
          return <button key={category} className={category} aria-pressed={category === filter}
            onClick={() => apply(category)}><Icon size={18}/>{labels[category]}</button>
        })}
      </nav>
      <div className="controls">
        <button aria-label="Приблизить" onClick={() => map.current?.zoomIn()}><Plus/></button>
        <button aria-label="Отдалить" onClick={() => map.current?.zoomOut()}><Minus/></button>
        <button aria-label="Центр Майкопа" onClick={() => map.current?.setView(MAYKOP, CITY_ZOOM, { animate: !reduced })}><Crosshair size={20}/></button>
      </div>
      {tileError && <span className="warning">Часть карты не загрузилась</span>}
    </section>
    <aside className={list || message ? 'open' : ''} aria-label="Список заявок">
      <h2>Заявки на карте <span>{visible.length}</span>
        {!message && <button ref={collapse} className="small" aria-label="Свернуть" onClick={dismiss}><ChevronDown/></button>}
      </h2>
      {message && <div className="message" role="status">{message}
        {state === 'error' && <button onClick={() => { setState('loading'); retry(attempt + 1) }}>Повторить</button>}
        {filter && state === 'ready' && <button onClick={() => apply(null)}>Сбросить фильтр</button>}
      </div>}
      <motion.div className="cards" key={filter} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={transition}>
        {visible.map(item => {
          const current = item === selected
          return <article id={'card-' + item.id} key={item.id}
            onPointerEnter={e => { if (e.pointerType === 'mouse') highlight(item.id) }} onPointerLeave={() => highlight(undefined)}
            className={item.category + (active === item.id ? ' active' : '')}>
            <button aria-expanded={current} onClick={() => {
              select(current ? null : item)
              setList(false)
            }}><Summary item={item}/><ChevronRight size={18}/></button>
            <AnimatePresence>{current && <motion.div initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={transition}>
              <Details item={item}/>
            </motion.div>}</AnimatePresence>
          </article>
        })}
      </motion.div>
    </aside>
    {!message && !list && !selected && <button ref={browse} className="small browse" onClick={() => setList(true)}>
      <List size={19}/>Список · {visible.length}</button>}
    <AnimatePresence>
      {selected && <motion.div className={'small sheet ' + selected.category} key={selected.id}
        initial={{ y: 36, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 24, opacity: 0 }}
        transition={transition} aria-live="polite">
        <Summary item={selected}/><button id={'close-' + selected.id} aria-label="Закрыть" onClick={dismiss}><X size={20}/></button>
        <Details item={selected}/>
      </motion.div>}
    </AnimatePresence>
  </main>
}
