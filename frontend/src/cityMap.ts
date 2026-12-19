import { latLngBounds, map, tileLayer, type GridLayer, type Map, type LatLngExpression } from 'leaflet'

export const MAYKOP: [number, number] = [44.606, 40.1]
export const CITY_BOUNDS = latLngBounds([44.545, 39.97], [44.68, 40.205])
export const mobile = () => window.matchMedia('(max-width: 760px)').matches
export const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

export function createCityMap(container: HTMLElement) {
  const city = map(container, {
    zoomControl: false, zoomAnimation: !reduced(), fadeAnimation: !reduced(),
    // Leave room to move boundary pins clear of the list and the bottom sheet.
    maxBounds: CITY_BOUNDS.pad(.4), maxBoundsViscosity: 1, minZoom: 12, maxZoom: 19,
    bounceAtZoomLimits: false, zoomSnap: .25,
  })
  city.attributionControl.setPrefix(false)
  return city
}

// Keep the point in the unobstructed part of the map, including after zoom.
export function focusPoint(city: Map, point: LatLngExpression, zoom: number, panel: number, instant = false, lift = 48) {
  const target = city.project(point, zoom).subtract([panel / 2, mobile() ? -lift : 0])
  city.setView(city.unproject(target, zoom), zoom, { animate: !instant && !reduced(), duration: .24 })
}

export function resetView(city: Map, panel: number, instant = false) {
  focusPoint(city, MAYKOP, mobile() ? 13 : 13.25, panel, instant)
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
