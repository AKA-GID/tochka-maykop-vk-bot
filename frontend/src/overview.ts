export const MAYKOP: [number, number] = [44.600734, 40.106287]
export const RADIUS_METERS = 6200

// Leaflet's EPSG:3857 world is 256 CSS pixels wide at zoom zero.
const circumference = 2 * Math.PI * 6378137 * Math.cos(MAYKOP[0] * Math.PI / 180)
const baseRadius = 256 * RADIUS_METERS / circumference

export function radiusAtZoom(zoom: number) {
  return baseRadius * 2 ** zoom
}

export function overviewZoom(diameter: number) {
  return Math.log2(diameter / (2 * baseRadius))
}

type Position = { x: number; y: number }

export function tileClip(center: Position, origin: Position, radius: number) {
  return `circle(${radius}px at ${center.x - origin.x}px ${center.y - origin.y}px)`
}
