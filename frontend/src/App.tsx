import { useEffect, useMemo, useRef, useState } from 'react'
import { ArrowLeft, ArrowUpRight, BadgeCheck, ChevronDown, ChevronLeft, ChevronRight,
  ChevronUp, List, MapPin, PanelLeftClose, Plus, RefreshCw, Snowflake, X } from 'lucide-react'
import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import '@fontsource-variable/manrope'
import 'leaflet/dist/leaflet.css'
import City from './City'
import { mobile } from './cityMap'
import { categories, labels, loadReports, quantity, winterTitles, type Category, type Report } from './reports'
import './App.css'

type Filter = Category | 'winter' | null

function Details({ item }: { item: Report }) {
  return <a className="directions" href={`https://yandex.ru/maps/?pt=${item.lon},${item.lat}&z=18`}
    target="_blank" rel="noreferrer" aria-label={'Открыть на Яндекс Картах, ' + item.place}>
    Открыть в Яндекс Картах<ArrowUpRight size={17}/>
  </a>
}

function ReportLink() {
  return <a className="report" href="https://vk.me/tochka_maykop" rel="noreferrer" target="_blank">
    <Plus size={22} strokeWidth={2.5}/>Сообщить в ВК<ArrowUpRight size={20}/>
  </a>
}

function Summary({ item }: { item: Report }) {
  return <>
    <span className="symbol"><i className="object"/></span>
    <span className="copy">
      <strong>{item.title}</strong>
      <span className="place"><MapPin size={14}/>{item.place.replace(' / ', '\u00a0/ ')}</span>
      <span className="meta">{labels[item.category]}<span>·</span><BadgeCheck size={16}/>Проверено</span>
    </span>
  </>
}

const pageSize = 40

export default function App() {
  const panel = useRef<HTMLElement>(null)
  const restore = useRef<HTMLButtonElement>(null)
  const hide = useRef<HTMLButtonElement>(null)
  const listButton = useRef<HTMLButtonElement>(null)
  const closeButton = useRef<HTMLButtonElement>(null)
  const listHeading = useRef<HTMLButtonElement>(null)
  const back = useRef<HTMLButtonElement>(null)
  const [reports, setReports] = useState<Report[]>([])
  const [state, setState] = useState<'loading' | 'error' | 'ready'>('loading')
  const [attempt, retry] = useState(0)
  const [filter, setFilter] = useState<Filter>(null)
  const [list, setList] = useState(false)
  const [collapsed, setCollapsed] = useState(false)
  const [group, setGroup] = useState<Set<number>>()
  const [selectedId, select] = useState<number>()
  const [hovered, highlight] = useState<number>()
  const [limit, setLimit] = useState(pageSize)
  const reduced = useReducedMotion()
  const transition = { duration: reduced ? 0 : .22, ease: 'easeOut' as const }
  const winterReports = useMemo(() => reports.filter(r => winterTitles.has(r.title)), [reports])
  const filters: Filter[] = [null, ...categories]
  if (winterReports.length || filter === 'winter') filters.push('winter')
  const visible = useMemo(() => filter === 'winter' ? winterReports : reports.filter(r => !filter || r.category === filter),
    [reports, winterReports, filter])
  const nearby = useMemo(() => group && visible.filter(r => group.has(r.id)), [visible, group])
  const items = nearby?.length ? nearby : visible
  const index = items.findIndex(item => item.id === selectedId)
  const selected = items[index]
  const page = items.slice(0, limit)
  // Opening a distant pin shouldn't force a render of every preceding row.
  if (selected && index >= limit) page.unshift(selected)
  const message = state === 'loading' ? 'Загрузка заявок…' : state === 'error' ?
    'Не удалось загрузить заявки' : !items.length ? filter ? 'В этой категории пока нет заявок' : 'Пока нет проверенных заявок' : ''

  useEffect(() => {
    const refresh = () => retry(count => count + 1)
    window.addEventListener('focus', refresh)
    return () => window.removeEventListener('focus', refresh)
  }, [])

  useEffect(() => {
    const request = new AbortController()
    loadReports(request.signal).then(data => {
      if (request.signal.aborted) return
      const ids = new Set(data.map(item => item.id))
      select(id => id && ids.has(id) ? id : undefined)
      setGroup(previous => previous && data.some(item => previous.has(item.id)) ? previous : undefined)
      setReports(previous => JSON.stringify(previous) === JSON.stringify(data) ? previous : data)
      setState('ready')
    }).catch(() => {
      if (request.signal.aborted) return
      setReports([])
      setGroup(undefined)
      select(undefined)
      setList(false)
      setState('error')
    })
    return () => request.abort()
  }, [attempt])

  useEffect(() => {
    if (mobile()) {
      if (selectedId !== undefined) {
        if (!document.activeElement?.closest('.sheet')) closeButton.current?.focus({ preventScroll: true })
      }
      else if (list) listHeading.current?.focus({ preventScroll: true })
    } else if (selectedId !== undefined) {
      const row = document.getElementById('card-' + selectedId)
      const timer = setTimeout(() => {
        row?.scrollIntoView({ block: 'nearest', behavior: reduced ? 'instant' : 'smooth' })
      }, reduced ? 0 : 225)
      return () => clearTimeout(timer)
    } else if (group) {
      back.current?.focus({ preventScroll: true })
    }
  }, [selectedId, list, reduced, group])

  function clear() {
    setList(false)
    setGroup(undefined)
    select(undefined)
    highlight(undefined)
    setLimit(pageSize)
  }

  function minimize() {
    clear()
    requestAnimationFrame(() => listButton.current?.focus({ preventScroll: true }))
  }

  function dismiss() {
    if (selected) {
      select(undefined)
      highlight(undefined)
      if (group || list) setList(true)
      else if (mobile()) minimize()
    } else if (mobile()) minimize()
    else clear()
  }

  const [slide, setSlide] = useState(0)
  function step(direction: number) {
    const next = items[index + direction]
    if (next) pick(next, direction)
  }

  function pick(item: Report, direction = 0) {
    setSlide(direction)
    if (group && !group.has(item.id)) {
      setGroup(undefined)
      setList(false)
    }
    setCollapsed(false)
    select(item.id)
    highlight(undefined)
  }

  function openGroup(members: Report[]) {
    setGroup(new Set(members.map(item => item.id)))
    select(undefined)
    setLimit(pageSize)
    setCollapsed(false)
    setList(true)
  }

  function apply(category: Filter) {
    clear()
    setFilter(category)
    setCollapsed(false)
  }

  const sheet = selected ? 'detail' : list ? 'expanded' : 'peek'
  const showList = !collapsed || !!message
  return <main className={showList ? '' : 'wide'} onKeyDown={e => {
    if (e.key === 'Escape' && (list || selected || group)) dismiss()
  }}>
    <City items={visible} {...{ selected, hovered, highlight }} onPick={pick} onGroup={openGroup} onClear={clear}/>
    <nav aria-label="Категории">
      {filters.map(category => {
        const active = category === filter
        return <button key={category ?? 'all'} className={category ?? 'all'} aria-pressed={active}
          onClick={e => {
            apply(category)
            e.currentTarget.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: reduced ? 'instant' : 'smooth' })
          }}>
          {active && <motion.span className="tab" layoutId="filter" transition={transition}/>}
          {category === 'winter' ? <Snowflake aria-hidden="true"/> : <i className="object"/>}
          <span>{category === 'winter' ? 'Зима' : category ? labels[category] : 'Все'}</span>
        </button>
      })}
    </nav>

    {!showList && <>
      <button className="restore" ref={restore} onClick={() => {
        setCollapsed(false)
        requestAnimationFrame(() => hide.current?.focus({ preventScroll: true }))
      }}><List size={20}/>Заявки · {items.length}</button>
      <ReportLink/>
    </>}
    <aside ref={panel} className={sheet + (message ? ' notice' : '') + (group ? ' nearby' : '')} aria-label="Заявки на карте">
      <motion.div className="grip"
        onPointerDown={event => {
          event.preventDefault()
          event.currentTarget.setPointerCapture(event.pointerId)
        }}
        onPan={(_, info) => {
          if (reduced || !panel.current) return
          panel.current.classList.add('dragging')
          panel.current.style.setProperty('--drag', Math.min(90, Math.max(-35, info.offset.y * .6)) + 'px')
        }}
        onPanEnd={(_, info) => {
          panel.current?.classList.remove('dragging')
          panel.current?.style.removeProperty('--drag')
          if (info.offset.y > 30) dismiss()
          if (info.offset.y < -30 && !selected && !message) setList(true)
        }}/>
      <header>
        <h1>Точка Майкоп<span>.</span></h1>
        {!message && <button ref={listButton} className="browse" onClick={() => setList(true)}>
          {quantity(visible.length)} на карте <ChevronUp size={17}/>
        </button>}
      </header>

      <div className="heading">
        {group && <button ref={back} aria-label="Ко всем заявкам" onClick={() => {
          clear()
          if (mobile()) {
            setList(true)
            listHeading.current?.focus({ preventScroll: true })
          }
        }}><ArrowLeft size={20}/></button>}
        <h2>{group ? 'Заявки рядом' : 'Заявки на карте'}</h2>
        {state === 'ready' && <span className="count">{items.length}</span>}
        {!message && <>
          <button ref={listHeading} className="down" aria-label="Свернуть" onClick={minimize}><ChevronDown/></button>
          <button ref={hide} className="hide" aria-label="Свернуть панель" title="Свернуть панель"
            onClick={() => {
              clear()
              setCollapsed(true)
              requestAnimationFrame(() => restore.current?.focus({ preventScroll: true }))
            }}><PanelLeftClose size={20}/></button>
        </>}
      </div>
      {message && <div className="message" role="status">{message}
        {state === 'error' && <button onClick={() => { setState('loading'); retry(attempt + 1) }}>
          <RefreshCw size={17}/>Повторить</button>}
        {filter && state === 'ready' && <button onClick={() => apply(null)}>Показать все</button>}
      </div>}

      <motion.div className="cards" key={String(filter) + (group ? items[0]?.id + '-' + items.length : '')}
        initial={{ opacity: 0, y: 7 }} animate={{ opacity: 1, y: 0 }} transition={transition}>
        {page.map(item => {
          const current = item === selected
          return <article id={'card-' + item.id} key={item.id}
            onPointerEnter={e => { if (e.pointerType === 'mouse') highlight(item.id) }} onPointerLeave={() => highlight(undefined)}
            className={item.category + (current ? ' selected' : '') + (hovered === item.id ? ' active' : '')}>
            <button aria-expanded={current} onClick={() => current ? dismiss() : pick(item)}>
              <Summary item={item}/><ChevronRight size={18}/>
            </button>
            <AnimatePresence>{current && <motion.div className="extra" initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={transition}>
              <span>№ {item.id}</span><Details item={item}/>
            </motion.div>}</AnimatePresence>
          </article>
        })}
        {limit < items.length &&
          <button className="more" onClick={() => setLimit(limit + pageSize)}>Показать ещё</button>}
      </motion.div>

      {selected && <div className={'sheet ' + selected.category}>
          <motion.div key={selected.id} initial={reduced ? false : { x: slide * 34, y: slide ? 0 : 15, opacity: 0 }}
            animate={{ x: 0, y: 0, opacity: 1 }}
            transition={transition} aria-live="polite">
            <motion.div className="issue" onPanEnd={(_, { offset }) => {
              if (Math.abs(offset.x) > Math.max(42, Math.abs(offset.y) * 1.5)) step(offset.x < 0 ? 1 : -1)
            }}><Summary item={selected}/></motion.div>
            <div className="extra"><span>№ {selected.id}</span><Details item={selected}/></div>
          </motion.div>
          <button ref={closeButton} className="close" aria-label="Закрыть" onClick={dismiss}><X size={20}/></button>
          <div className="pager">
            <button aria-label="Предыдущая заявка" disabled={index === 0} onClick={() => step(-1)}><ChevronLeft/></button>
            <button onClick={() => { select(undefined); setList(true) }}><List size={17}/>{index + 1} из {items.length}</button>
            <button aria-label="Следующая заявка" disabled={index === items.length-1} onClick={() => step(1)}><ChevronRight/></button>
          </div>
        </div>}
      <footer>
        <ReportLink/>
      </footer>
    </aside>
  </main>
}
