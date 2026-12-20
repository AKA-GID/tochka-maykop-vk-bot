import assert from 'node:assert/strict'
import test from 'node:test'
import { ring } from '../src/boundary.ts'
import { labelFits, MAYKOP, overviewZoom, radiusAtZoom, RADIUS_METERS, tileClip } from '../src/overview.ts'

// Signed clearance from the rendered Web Mercator circle, in local metres.
function clearance(lat, lon) {
  const rad = Math.PI / 180
  const [y, x] = MAYKOP
  const east = (lon - x) * rad
  const north = Math.asinh(Math.tan(lat * rad)) - Math.asinh(Math.tan(y * rad))
  return RADIUS_METERS - 6378137 * Math.cos(y * rad) * Math.hypot(east, north)
}

test('the overview includes Maykop and the outermost streets of nearby settlements', () => {
  for (const [lon, lat] of ring) assert.ok(clearance(lat, lon) > 0)
  // OSM street endpoints on both sides of the gap between settlements.
  assert.ok(clearance(44.4437068, 40.1759714) > 90, 'Шунтук, ул. Дзержинского')
  assert.ok(clearance(44.6941037, 39.9322110) > 140, 'Ханская, Краснооктябрьская ул.')
  assert.ok(clearance(44.6358284, 39.8776583) < -90, 'Фадеевский, ул. Мира')
  assert.ok(clearance(44.7197351, 40.2004745) < -160, 'Ткачёв, Речная ул.')
})

test('the outer corner of a place label must fit inside the disk', () => {
  const center = { x: 100, y: 120 }
  const box = { minX: 60, minY: 100, maxX: 120, maxY: 130 }
  assert.ok(labelFits(center, 50, box))
  assert.ok(!labelFits(center, 50, { ...box, maxY: 155 }))
  assert.ok(!labelFits(center, 50, { ...box, minX: 54 }))
})

test('resizing keeps the same geographic diameter', () => {
  assert.ok(Math.abs(overviewZoom(860) - 11.431) < .01)
  assert.ok(Math.abs(overviewZoom(720) - overviewZoom(360) - 1) < 1e-10)
})

test('the map disk grows with zoom and stays aligned across tile edges', () => {
  const zoom = overviewZoom(800)
  assert.ok(Math.abs(radiusAtZoom(zoom) - 400) < 1e-8)
  assert.ok(Math.abs(radiusAtZoom(zoom + 1) - 800) < 1e-8)

  const center = { x: 1250, y: 1980 }
  assert.equal(tileClip(center, { x: 1024, y: 1792 }, 400), 'circle(400px at 226px 188px)')
  assert.equal(tileClip(center, { x: 1280, y: 1792 }, 400), 'circle(400px at -30px 188px)')
})
