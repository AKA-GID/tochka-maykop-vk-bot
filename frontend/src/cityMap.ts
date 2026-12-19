import { CRS, setOptions, latLng, latLngBounds, map, point, polyline, tileLayer, type GridLayer, type Map, type LatLngExpression, type TileEvent } from 'leaflet'

import { inCity, nearestEdge, ring } from './boundary'

export const MAYKOP: [number, number] = [44.606, 40.1]
const perimeter = ring.map(([lon, lat]) => latLng(lat, lon))
const CITY_BOUNDS = latLngBounds(perimeter)
export const mobile = () => window.matchMedia('(max-width: 760px)').matches
export const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

// Clip the tiles themselves, so the mask stays in place during animated zoom,
// including while Leaflet displays the previous zoom level.
function restrictTiles(layer: GridLayer) {
  const shapes = new globalThis.Map<number, [number, number][]>()
  setOptions(layer, { bounds: CITY_BOUNDS })
  layer.on('tileloadstart', ({ tile, coords }: TileEvent) => {
    const { z, x, y } = coords
    if (!shapes.has(z)) shapes.set(z, perimeter.map(p => {
      const px = CRS.EPSG3857.latLngToPoint(p, z)
      return [px.x, px.y]
    }))
    const path = shapes.get(z)!.map(([u, v]) => (u - 256 * x).toFixed(2) + 'px ' + (v - 256 * y).toFixed(2) + 'px')
    tile.style.clipPath = 'polygon(' + path.join(',') + ')'
  })
  return layer
}

export function createCityMap(container: HTMLElement, panelWidth: () => number) {
  const city = map(container, {
    zoomControl: false, zoomAnimation: !reduced(), fadeAnimation: !reduced(),
    maxBoundsViscosity: 1, minZoom: 11.5, maxZoom: 19,
    bounceAtZoomLimits: false, zoomSnap: .25,
  })
  city.attributionControl.setPrefix(false)
  polyline(perimeter, { interactive: false, color: '#81978d', weight: 1.5, opacity: .8, smoothFactor: 0 }).addTo(city)

  function fitCity() {
    // Limit zoom-out to an overview that fits between the controls.
    const size = city.getSize().subtract([panelWidth() + 42, mobile() ? 292 : 150])
    const span = city.project(CITY_BOUNDS.getSouthEast(), 0).subtract(city.project(CITY_BOUNDS.getNorthWest(), 0))
    const scale = Math.max(1, Math.min(size.x / span.x, size.y / span.y))
    city.setMinZoom(Math.max(11.5, Math.floor(4 * city.getScaleZoom(scale, 0)) / 4))
  }
  fitCity()
  city.on('resize', fitCity)

  function updateLimits() {
    // Only the space occupied by controls can extend past the bounding box.
    const nw = city.project(CITY_BOUNDS.getNorthWest()).subtract([panelWidth() + 65, 165])
    const se = city.project(CITY_BOUNDS.getSouthEast()).add([90, mobile() ? 365 : 60])
    city.setMaxBounds(latLngBounds(city.unproject(nw), city.unproject(se)))
  }
  city.on('zoomend resize', updateLimits)
  let limiting = false
  city.on('moveend', () => {
    if (limiting) return
    // Check the center of the usable map, accounting for the desktop sidebar.
    const offset = point(panelWidth() / 2, mobile() ? -96 : 0)
    const { lat, lng } = city.containerPointToLatLng(city.getSize().divideBy(2).add(offset))
    if (inCity(lat, lng)) return
    limiting = true
    city.panTo(city.unproject(city.project(nearestEdge(lat, lng)).subtract(offset)), { animate: false })
    limiting = false
  })

  // A drag starting on the mask can still generate a click on release in the city.
  let startedOutside = false
  function blockOutside(event: Event) {
    if ((event.target as Element).closest('button, a')) return
    const pointer = typeof TouchEvent !== 'undefined' && event instanceof TouchEvent ? event.touches[0] : event as MouseEvent
    if (!pointer) return
    const { lat, lng } = city.mouseEventToLatLng(pointer as MouseEvent)
    const outside = !inCity(lat, lng)
    if (event.type === 'mousedown' || event.type === 'touchstart') startedOutside = outside
    if (outside || (event.type === 'click' && startedOutside)) {
      event.preventDefault()
      event.stopImmediatePropagation()
    }
  }
  for (const type of ['mousedown', 'click', 'dblclick', 'touchstart', 'wheel']) {
    container.addEventListener(type, blockOutside, { capture: true, passive: false })
    city.on('unload', () => container.removeEventListener(type, blockOutside, true))
  }
  return city
}

// Keep the point in the unobstructed part of the map, including after zoom.
export function focusPoint(city: Map, point: LatLngExpression, zoom: number, panel: number, instant = false, lift = 48) {
  const target = city.project(point, zoom).subtract([panel / 2, mobile() ? -lift : 0])
  city.setView(city.unproject(target, zoom), zoom, { animate: !instant && !reduced(), duration: .24 })
}

export function resetView(city: Map, panel: number, instant = false) {
  const zoom = Math.max(city.getMinZoom(), mobile() ? 13 : 12.75)
  focusPoint(city, MAYKOP, zoom, panel, instant)
}

export async function addBasemap(city: Map, signal: AbortSignal, ready: () => void, failed: () => void) {
  let vector: GridLayer | undefined
  let fallback = false
  function showRaster() {
    if (signal.aborted || fallback) return
    fallback = true
    vector?.remove()
    restrictTiles(tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, noWrap: true, className: 'raster',
      attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    })).once('load', ready).on('tileerror', failed).addTo(city)
  }
  try {
    const [response, style] = await Promise.all([
      fetch('https://tiles.openfreemap.org/planet', { signal: AbortSignal.any([signal, AbortSignal.timeout(6000)]) }),
      import('./basemap'),
    ])
    const url = (await response.json()).tiles?.[0]
    if (!response.ok || !url?.startsWith('https://tiles.openfreemap.org/planet/')) throw new Error()
    if (!signal.aborted) {
      vector = restrictTiles(style.cityTiles(url, showRaster))
      vector.once('load', ready).addTo(city)
    }
  } catch {
    showRaster()
  }
}
