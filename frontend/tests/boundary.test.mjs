import assert from 'node:assert/strict'
import { test } from 'node:test'
import { inCity, nearestEdge, ring } from '../src/boundary.ts'

test('Maykop includes the boundary, excludes points inside the old bounding box', () => {
  assert.deepEqual(ring[0], ring.at(-1))
  assert.ok(ring.every(([lon, lat]) => inCity(lat, lon)))
  assert.ok(inCity(44.611629, 40.098489))
  assert.ok(!inCity(44.645, 40.16))
  assert.ok(!inCity(44.58, 40.08))
})

test('camera snaps to the city edge from all directions', () => {
  for (const [lat, lon] of [[44.645, 40.16], [44.61, 40], [44.56, 40.05], [44.7, 40.11]]) {
    assert.ok(!inCity(lat, lon))
    assert.ok(inCity(...nearestEdge(lat, lon)))
  }
})
