export const MAYKOP: [number, number] = [44.600734, 40.106287]
export const RADIUS_METERS = 6200

// Leaflet's EPSG:3857 world is 256 CSS pixels wide at zoom zero.
export function overviewZoom(diameter: number) {
  const circumference = 2 * Math.PI * 6378137 * Math.cos(MAYKOP[0] * Math.PI / 180)
  return Math.log2(diameter * circumference / (256 * 2 * RADIUS_METERS))
}
