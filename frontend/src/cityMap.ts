import { CRS, latLngBounds, map, type TileEvent, type TileLayer } from 'leaflet'

export const MAYKOP: [number, number] = [44.609, 40.1]
export const CITY_ZOOM = 13
export const CITY_BOUNDS = latLngBounds([44.545, 39.97], [44.68, 40.205])
const ZOOM_STEP = 0.25

export function createCityMap(container: HTMLElement) {
  const cityMap = map(container, {
    zoomControl: false,
    zoomAnimation: !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    maxBounds: CITY_BOUNDS,
    maxBoundsViscosity: 1,
    bounceAtZoomLimits: false,
    zoomSnap: ZOOM_STEP,
  })

  const northWest = cityMap.project(CITY_BOUNDS.getNorthWest(), 0)
  const areaSize = cityMap.project(CITY_BOUNDS.getSouthEast(), 0).subtract(northWest)
  function updateMinimumZoom() {
    const size = cityMap.getSize()
    if (!size.x || !size.y) return
    // Both dimensions of the viewport must fit inside the permitted area.
    const scale = Math.max((size.x + 2) / areaSize.x, (size.y + 2) / areaSize.y)
    cityMap.setMinZoom(Math.ceil(cityMap.getScaleZoom(scale, 0) / ZOOM_STEP) * ZOOM_STEP)
  }

  updateMinimumZoom()
  cityMap.setView(MAYKOP, CITY_ZOOM)
  cityMap.on('resize', () => {
    updateMinimumZoom()
    cityMap.panInsideBounds(CITY_BOUNDS, { animate: false })
  })
  return cityMap
}

// Leaflet's bounds filter skips whole tiles. Trim boundary tiles as well so
// dragging or pinch-zooming cannot briefly reveal the rest of the map.
export function clipBoundaryTile(this: TileLayer, { tile, coords }: TileEvent) {
  const size = this.getTileSize()
  const origin = coords.scaleBy(size)
  const crs = CRS.EPSG3857
  const start = crs.latLngToPoint(CITY_BOUNDS.getNorthWest(), coords.z).subtract(origin)
  const end = crs.latLngToPoint(CITY_BOUNDS.getSouthEast(), coords.z).subtract(origin)
  const edges = [start.y, size.x - end.x, size.y - end.y, start.x]
  if (edges.some(inset => inset > 0)) {
    tile.style.clipPath = `inset(${edges.map(inset => Math.max(0, inset) + 'px').join(' ')})`
  }
}
