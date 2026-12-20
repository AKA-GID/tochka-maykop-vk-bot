// Only public authorities and emergency services. "office" and even
// "government" alone also cover cooperatives and private operators in OSM.
const civicTypes = new Set(['townhall', 'courthouse', 'police', 'fire_station'])
const authority = /администраци|правительств|министерств|ведомств|управлени|казначейств|прокуратур|инспекци|пристав|пенсионн|социальный фонд|росреестр|военкомат|МФЦ|ЗАГС|ФНС|МВД|МЧС/iu

export function civicLabel(props: Record<string, unknown>) {
  const name = String(props['name:ru'] || props.name || '').trim()
  if (!name || /^(ООО|ИП|АО|ОАО|ПАО|СНТ|НКО)\s/iu.test(name)) return false
  const type = String(props.subclass || props.class)
  return civicTypes.has(type) || (type === 'government' && authority.test(name))
}

// OpenMapTiles can encode every occurrence of the same number in a tile
// as one MultiPoint. A centered symbolizer only looks at its first point.
export function numberLabels<P, L>(geometry: P[][], place: (point: P) => L[] | undefined): L[] {
  const result: L[] = []
  for (const part of geometry) {
    for (const point of part) {
      const labels = place(point)
      if (labels) result.push(...labels)
    }
  }
  return result
}
