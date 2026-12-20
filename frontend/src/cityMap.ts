import { latLng, map, polyline, tileLayer, type GridLayer, type Map, type LatLngExpression } from 'leaflet'

import { ring } from './boundary'
import { MAYKOP, overviewZoom } from './overview'

const perimeter = ring.map(([lon, lat]) => latLng(lat, lon))
export const mobile = () => window.matchMedia('(max-width: 760px)').matches
export const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

export function createCityMap(container: HTMLElement) {
  const city = map(container, {
    zoomControl: false, zoomAnimation: !reduced(), fadeAnimation: !reduced(),
    minZoom: overviewZoom(container.clientWidth), maxZoom: 19,
    bounceAtZoomLimits: false, zoomSnap: 0, trackResize: false,
  })
  // Keep the credits outside the circular crop on both basemaps.
  city.attributionControl.setPrefix(false)
  container.parentElement!.append(city.attributionControl.getContainer()!)
  polyline(perimeter, { interactive: false, color: '#719084', weight: 1.5, opacity: .8, smoothFactor: 0 }).addTo(city)

  const observer = new ResizeObserver(() => {
    const overview = city.getZoom() <= city.getMinZoom() + .001
    city.invalidateSize({ pan: true, animate: false })
    city.setMinZoom(overviewZoom(container.clientWidth))
    if (overview) resetView(city, true)
  })
  observer.observe(container)
  city.on('unload', () => observer.disconnect())

  // Keep the visible disk inside the original 6.2 km radius after a pan.
  city.on('moveend', () => {
    const origin = city.project(MAYKOP)
    const offset = city.project(city.getCenter()).subtract(origin)
    const distance = Math.hypot(offset.x, offset.y)
    const limit = city.getSize().x / 2 * (city.getZoomScale(city.getZoom(), city.getMinZoom()) - 1)
    if (distance > limit + 1) {
      city.panTo(city.unproject(origin.add(offset.multiplyBy(limit / distance))), { animate: false })
    }
  })
  return city
}

export function focusPoint(city: Map, point: LatLngExpression, zoom: number, instant = false) {
  city.setView(point, zoom, { animate: !instant && !reduced(), duration: .24 })
}

export function resetView(city: Map, instant = false) {
  focusPoint(city, MAYKOP, city.getMinZoom(), instant)
}

export async function addBasemap(city: Map, signal: AbortSignal, ready: () => void, failed: () => void) {
  let vector: GridLayer | undefined
  let fallback = false
  function showRaster() {
    if (signal.aborted || fallback) return
    fallback = true
    vector?.remove()
    tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, noWrap: true, className: 'raster',
      attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).once('load', ready).on('tileerror', failed).addTo(city)
  }
  try {
    const [response, style] = await Promise.all([
      fetch('https://tiles.openfreemap.org/planet', { signal: AbortSignal.any([signal, AbortSignal.timeout(6000)]) }),
      import('./basemap'),
    ])
    const url = (await response.json()).tiles?.[0]
    if (!response.ok || !url?.startsWith('https://tiles.openfreemap.org/planet/')) throw new Error()
    if (!signal.aborted) {
      vector = style.cityTiles(url, showRaster)
      vector.once('load', ready).addTo(city)
    }
  } catch {
    showRaster()
  }
}
