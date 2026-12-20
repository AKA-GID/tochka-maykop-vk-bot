import test from 'node:test'
import assert from 'node:assert/strict'
import { civicLabel, numberLabels } from '../src/mapLabels.ts'

test('names only civic POIs, including Russian labels and locally mapped government offices', () => {
  for (const props of [
    { class: 'town_hall', subclass: 'townhall', name: 'Администрация г. Майкопа' },
    { class: 'town_hall', subclass: 'courthouse', name: 'Конституционный суд' },
    { class: 'office', subclass: 'government', 'name:ru': 'МФЦ' },
    { class: 'police', name: 'Отдел полиции' },
    { class: 'fire_station', name: 'Пожарная часть' },
  ]) assert.equal(civicLabel(props), true)
  for (const props of [
    { class: 'shop', name: 'Ozon' },
    { class: 'office', subclass: 'company', name: 'Управление недвижимостью' },
    { class: 'office', subclass: 'government', name: 'Правление СНТ' },
    { class: 'office', subclass: 'government', name: 'ООО Управление' },
    { class: 'bus', subclass: 'bus_stop', name: 'Администрация' },
    { class: 'town_hall', subclass: 'townhall' },
  ]) assert.equal(civicLabel(props), false)
})

test('places every occurrence of a repeated house number, even after an unplaceable point', () => {
  const points = Array.from({ length: 14 }, (_, x) => [{ x }])
  const labels = numberLabels(points, p => [{ ...p, text: '196' }])
  assert.deepEqual(labels, points.map(([{ x }]) => ({ x, text: '196' })))
  assert.deepEqual(numberLabels([[1, 2], [], [3]], p => p === 2 ? undefined : [p]), [1, 3])
  assert.deepEqual(numberLabels([], () => ['bad']), [])
})
