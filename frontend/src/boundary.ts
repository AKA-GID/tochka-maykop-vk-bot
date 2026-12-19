import boundary from '../../maykop_vk/maykop.json' with { type: 'json' }

// The same closed OSM ring is checked by the worker and the public API.
export const ring = boundary as [number, number][]

export function inCity(lat: number, lon: number) {
  let inside = false
  for (let i = 1; i < ring.length; i++) {
    const [x, y] = ring[i - 1], [u, v] = ring[i]
    if (Math.min(y, v) <= lat && lat <= Math.max(y, v) && Math.min(x, u) <= lon && lon <= Math.max(x, u)
      && Math.abs((lon - x) * (v - y) - (lat - y) * (u - x)) <= 1e-14) return true
    if ((y > lat) !== (v > lat) && lon < x + (u - x) * (lat - y) / (v - y)) inside = !inside
  }
  return inside
}

// Snap a camera dragged into a concavity to the nearest point of the perimeter.
export function nearestEdge(lat: number, lon: number): [number, number] {
  let best: [number, number] = [lat, lon]
  let distance = Infinity
  for (let i = 1; i < ring.length; i++) {
    const [x, y] = ring[i - 1], [u, v] = ring[i]
    const dx = (u - x) * .712, dy = v - y
    if (!dx && !dy) continue
    const t = Math.max(0, Math.min(1, ((lon - x) * .712 * dx + (lat - y) * dy) / (dx * dx + dy * dy)))
    const a = y + t * dy, b = x + t * (u - x)
    const d = Math.hypot(a - lat, (b - lon) * .712)
    if (d < distance) {
      best = [a, b]
      distance = d
    }
  }
  return best
}
