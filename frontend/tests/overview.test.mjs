import assert from 'node:assert/strict'
import test from 'node:test'
import { ring } from '../src/boundary.ts'
import { MAYKOP, overviewZoom, radiusAtZoom, RADIUS_METERS, tileClip } from '../src/overview.ts'

test('the 12.4 km overview contains the city boundary', () => {
  const rad = Math.PI / 180
  const [lat, lon] = MAYKOP
  assert.equal(2 * RADIUS_METERS, 12400)
  for (const [x, y] of ring) {
    const east = (x - lon) * rad * Math.cos(lat * rad)
    const north = Math.asinh(Math.tan(y * rad)) - Math.asinh(Math.tan(lat * rad))
    assert.ok(6378137 * Math.hypot(east, north * Math.cos(lat * rad)) < RADIUS_METERS)
  }
})

test('resizing keeps the same geographic diameter', () => {
  assert.ok(Math.abs(overviewZoom(860) - 12.916) < .01)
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
