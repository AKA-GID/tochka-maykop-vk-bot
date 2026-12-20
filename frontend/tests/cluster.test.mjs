import assert from 'node:assert/strict'
import { test } from 'node:test'
import { groupPoints } from '../src/cluster.ts'

const locate = ({ x, y }) => ({ x, y })

test('points across cell edges group together and split on zoom', () => {
  const items = [{ x: 64, y: 1 }, { x: 104, y: 1 }, { x: 322, y: 1 }]
  const groups = groupPoints(items, locate)
  assert.equal(groups.length, 2)
  assert.deepEqual(groups.find(g => g.items.length === 2), { x: 84, y: 1, items: items.slice(0, 2) })
  assert.equal(groupPoints(items, p => ({ x: 2 * p.x, y: p.y })).length, 3)
  assert.equal(groupPoints(items.slice(1), locate).length, 2)
  assert.equal(groupPoints([], locate).length, 0)
})

test('coincident points remain individually accessible in one group', () => {
  const items = Array.from({ length: 10_000 }, (_, id) => ({ id, x: 10, y: 37 }))
  const groups = groupPoints(items, locate)
  assert.equal(groups.length, 1)
  assert.equal(groups[0].x, 10)
  assert.equal(groups[0].y, 37)
  assert.deepEqual(groups[0].items, items)
})

test('moving centroids are reindexed; no reports lost, duplicates or overlapping badges', () => {
  const items = Array.from({ length: 2500 }, (_, id) => ({
    id, x: (id * 43) % 879 - 400, y: (id * 71) % 1042 - 501
  }))
  const groups = groupPoints(items, locate)
  const result = groups.flatMap(g => g.items)
  assert.equal(result.length, items.length)
  assert.deepEqual(new Set(result), new Set(items))
  for (const [i, a] of groups.entries()) {
    for (const b of groups.slice(i + 1)) assert.ok(Math.hypot(a.x - b.x, a.y - b.y) >= 65)
    const average = key => a.items.reduce((sum, p) => sum + p[key], 0) / a.items.length
    assert.ok(Math.abs(a.x - average('x')) < 1e-8)
    assert.ok(Math.abs(a.y - average('y')) < 1e-8)
  }
})
