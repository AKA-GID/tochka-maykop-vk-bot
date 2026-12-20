// Basemap only. The city polygon for reports is deliberately independent.
// This center leaves the streets of Khanskaya and Shuntuk inside, while
// the nearest streets of Fadeevsky and Tkachev stay entirely outside.
export const MAYKOP: [number, number] = [44.5851, 40.08603]
export const RADIUS_METERS = 17_360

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

// Label boxes and the clip circle are both in global CSS pixels.
export function labelFits(center: Position, radius: number,
  box: { minX: number; minY: number; maxX: number; maxY: number }) {
  const x = Math.max(Math.abs(box.minX - center.x), Math.abs(box.maxX - center.x))
  const y = Math.max(Math.abs(box.minY - center.y), Math.abs(box.maxY - center.y))
  return Math.hypot(x, y) + 4 <= radius
}
