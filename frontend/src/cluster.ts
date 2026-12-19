// A screen-space grid independent of panning. A group is reindexed whenever
// its centroid moves, so two final badges cannot cover each other.
type Position = { x: number; y: number }
export type Group<T> = Position & { items: T[] }

export function groupPoints<T>(items: T[], project: (item: T) => Position, radius = 65) {
  const cells = new Map<string, Set<Group<T>>>()
  const key = (x: number, y: number) => x + ':' + y
  const cell = (value: number) => Math.floor(value / radius)
  const threshold = radius ** 2

  function insert(group: Group<T>) {
    const x = cell(group.x), y = cell(group.y)
    let neighbor: Group<T> | undefined
    let nearest = threshold
    for (let dx = -1; dx <= 1; dx++) {
      for (let dy = -1; dy <= 1; dy++) {
        const bucket = cells.get(key(x + dx, y + dy))
        if (!bucket) continue
        for (const candidate of bucket) {
          const distance = (group.x - candidate.x) ** 2 + (group.y - candidate.y) ** 2
          if (distance < nearest) {
            nearest = distance
            neighbor = candidate
          }
        }
      }
    }
    if (!neighbor) {
      const index = key(x, y)
      if (!cells.has(index)) cells.set(index, new Set())
      cells.get(index)!.add(group)
      return
    }
    cells.get(key(cell(neighbor.x), cell(neighbor.y)))!.delete(neighbor)
    // Move the smaller list to keep dense, coincident reports inexpensive.
    const [large, small] = neighbor.items.length >= group.items.length ? [neighbor, group] : [group, neighbor]
    const fraction = small.items.length / (small.items.length + large.items.length)
    large.x += (small.x - large.x) * fraction
    large.y += (small.y - large.y) * fraction
    for (const item of small.items) large.items.push(item)
    insert(large)
  }

  for (const item of items) insert({ ...project(item), items: [item] })
  return Array.from(cells.values()).flatMap(bucket => Array.from(bucket))
}
