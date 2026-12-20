import { CRS, latLng, latLngBounds, map, point, polyline, setOptions,
  type GridLayer, type Map, type LatLngBounds, type LatLngExpression, type TileEvent } from 'leaflet'

import { ring } from './boundary'
import { MAYKOP, overviewZoom, radiusAtZoom, tileClip } from './overview'

const perimeter = ring.map(([lon, lat]) => latLng(lat, lon))
export const mobile = () => window.matchMedia('(max-width: 760px)').matches
export const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

// Clip in each tile's coordinate system so old and new levels stay aligned during zoom.
function cityDisk(layer: GridLayer) {
  const projection = CRS.EPSG3857
  const center = projection.latLngToPoint(latLng(MAYKOP), 0)
  const reach = point(radiusAtZoom(0), radiusAtZoom(0))
  const bounds = latLngBounds(projection.pointToLatLng(center.subtract(reach), 0),
    projection.pointToLatLng(center.add(reach), 0))
  setOptions(layer, { bounds })
  layer.on('tileloadstart', ({ tile, coords }: TileEvent) => {
    const origin = coords.scaleBy(layer.getTileSize())
    tile.style.clipPath = tileClip(center.multiplyBy(2 ** coords.z), origin, radiusAtZoom(coords.z))
  })
  return layer
}

export function createCityMap(container: HTMLElement, area: HTMLElement) {
  // The area measures the room between controls. The map always covers the entire screen.
  const fitZoom = () => overviewZoom(.96 * Math.max(1, Math.min(area.clientWidth, area.clientHeight)))
  const city = map(container, {
    zoomControl: false, zoomAnimation: !reduced(), fadeAnimation: !reduced(),
    minZoom: fitZoom(), maxZoom: 19, bounceAtZoomLimits: false, zoomSnap: 0, trackResize: false,
  })
  city.attributionControl.setPrefix(false)
  polyline(perimeter, { interactive: false, color: '#719084', weight: 1.5, opacity: .8, smoothFactor: 0 }).addTo(city)

  function areaCenter() {
    return point(area.offsetLeft + area.clientWidth / 2, area.offsetTop + area.clientHeight / 2)
  }

  function offset() {
    return areaCenter().subtract(city.getSize().divideBy(2))
  }

  function zoomBy(step: number) {
    const zoom = Math.max(city.getMinZoom(), Math.min(city.getMaxZoom(), city.getZoom() + step))
    city.setZoomAround(areaCenter(), zoom, { animate: !reduced() })
  }

  function reset(instant = false) {
    const zoom = city.getMinZoom()
    const target = city.project(MAYKOP, zoom).subtract(offset())
    city.setView(city.unproject(target, zoom), zoom, { animate: !instant && !reduced(), duration: .24 })
  }

  function focusGroup(bounds: LatLngBounds, maxZoom: number) {
    const height = city.getSize().y
    // Keep the entire group above the expanded "nearby" sheet on phones.
    const sheet = mobile() ? Math.min(height * (height <= 640 ? .47 : .52), 470) : 0
    city.fitBounds(bounds, {
      maxZoom, animate: !reduced(), duration: .24,
      paddingTopLeft: [area.offsetLeft + 36, Math.min(120, height * .27)],
      paddingBottomRight: [90, sheet + 56],
    })
  }

  function focusReport(location: LatLngExpression) {
    const zoom = Math.max(18, city.getZoom())
    const center = areaCenter()
    if (mobile()) center.y = (area.offsetTop + city.getSize().y - Math.min(316, city.getSize().y * .55 + 20)) / 2
    const target = city.project(location, zoom).subtract(center.subtract(city.getSize().divideBy(2)))
    city.flyTo(city.unproject(target, zoom), zoom, { animate: !reduced(), duration: .32 })
  }

  function reveal(location: LatLngExpression) {
    const size = city.getSize()
    const bottom = mobile() ? Math.min(330, size.y * .55) : 50
    city.panInside(location, {
      paddingTopLeft: [area.offsetLeft + 44, mobile() ? 116 : 156],
      paddingBottomRight: [90, bottom], duration: .24, animate: !reduced(),
    })
  }

  let previousOffset = offset()
  const observer = new ResizeObserver(() => {
    const overview = city.getZoom() <= city.getMinZoom() + .001
    city.invalidateSize({ pan: true, animate: false })
    city.setMinZoom(fitZoom())
    const nextOffset = offset()
    if (overview) reset(true)
    else if (!previousOffset.equals(nextOffset)) city.panBy(previousOffset.subtract(nextOffset), { animate: false })
    previousOffset = nextOffset
  })
  observer.observe(container)
  observer.observe(area)
  city.on('unload', () => observer.disconnect())

  // Only constrain the center. The edge of the disk can move freely across the viewport.
  city.on('moveend', () => {
    const origin = city.project(MAYKOP).subtract(offset())
    const delta = city.project(city.getCenter()).subtract(origin)
    const distance = Math.hypot(delta.x, delta.y)
    const radius = radiusAtZoom(city.getZoom())
    if (distance > radius + 1) {
      city.panTo(city.unproject(origin.add(delta.multiplyBy(radius / distance))), { animate: false })
    }
  })
  return { city, focusGroup, focusReport, reset, reveal, zoomBy }
}

export async function addBasemap(city: Map, signal: AbortSignal, ready: () => void, failed: () => void) {
  // Raster tiles embed commercial POIs and cannot respect our label rules.
  // Keep the loaded vector tiles visible on failure. Retry only the basemap.
  try {
    const { cityTiles } = await import('./basemap')
    if (signal.aborted) return
    const layer = cityDisk(cityTiles('https://tiles.openfreemap.org/planet/latest/{z}/{x}/{y}.pbf', () => {
      if (!signal.aborted) failed()
    }))
    signal.addEventListener('abort', () => layer.remove(), { once: true })
    layer.once('load', ready).addTo(city)
  } catch {
    if (!signal.aborted) failed()
  }
}
