import assert from 'node:assert/strict'
import test from 'node:test'
import { ring } from '../src/boundary.ts'
import { MAYKOP, overviewZoom, RADIUS_METERS } from '../src/overview.ts'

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
