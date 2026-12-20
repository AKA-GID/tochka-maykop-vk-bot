// OpenMapTiles features are painted locally, keeping the city quiet behind reports.
import { CenteredTextSymbolizer, OffsetTextSymbolizer, Padding, LineLabelPlacement, LineLabelSymbolizer, LineSymbolizer,
  PolygonSymbolizer, leafletLayer, linear, type Filter, type View, type LabelRule, type PaintRule } from 'protomaps-leaflet'
import { CRS, latLng, type GridLayer } from 'leaflet'
import { civicLabel, numberLabels } from './mapLabels'
import { labelFits, MAYKOP, radiusAtZoom } from './overview'

const is = (...types: string[]): Filter => (_, f) => types.includes(String(f.props.class))
const arterial = is('motorway', 'trunk', 'primary', 'secondary', 'tertiary')
const street = is('minor', 'residential', 'unclassified')
function area(dataLayer: string, fill: string, filter?: Filter): PaintRule {
  return { dataLayer, filter, symbolizer: new PolygonSymbolizer({ fill }) }
}

function road(filter: Filter, color: string, stops: number[][], minzoom = 12): PaintRule {
  return { dataLayer: 'transportation', filter, minzoom,
    symbolizer: new LineSymbolizer({ color, width: linear(stops), lineJoin: 'round', lineCap: 'round' }) }
}

const paintRules: PaintRule[] = [
  area('landuse', '#e7e5e3', is('industrial', 'railway', 'garages', 'military')),
  area('landuse', '#f4e3db', is('hospital', 'school', 'university', 'college')),
  area('landuse', '#e0edce', is('cemetery', 'allotments', 'pitch')),
  area('landcover', '#dfedcf', is('grass', 'grassland')),
  area('landcover', '#c4e4c4', is('wood', 'forest')),
  area('park', '#cce8c0'),
  area('water', '#9fd4f2'),
  { dataLayer: 'waterway', symbolizer: new LineSymbolizer({ color: '#9fd4f2', width: linear([[12, 1], [16, 3]]) }) },
  { ...area('building', '#e0ddd7'), minzoom: 15 },
  road(is('rail'), '#d0ccca', [[12, 1], [17, 4]]),
  road(is('path', 'service', 'track'), '#fffdf8', [[14, 1], [17, 4]], 14),
  road(street, '#ffffff', [[11, .8], [12, 1.5], [13, 2.8], [15, 5], [18, 19], [19, 34]], 11),
  road(arterial, '#ddd9d0', [[10, 1.7], [12, 4], [13, 6], [15, 11], [18, 32], [19, 56]], 10),
  road(arterial, '#fffefa', [[10, 1], [12, 3], [13, 5], [15, 9.5], [18, 30], [19, 54]], 10),
]

const text = { labelProps: ['name:ru', 'name'], stroke: '#ffffff', width: 2 }
const along = { ...text, font: '500 12px Arial, sans-serif', fill: '#777875', position: LineLabelPlacement.Center }
const houseNumber = new CenteredTextSymbolizer({ font: '600 11px Arial, sans-serif',
  labelProps: ['housenumber'], fill: '#525c61', stroke: '#fffefa', width: 1.6 })
const labelRules: LabelRule[] = [
  { dataLayer: 'place', filter: is('city'), minzoom: 12, maxzoom: 14, symbolizer:
    new CenteredTextSymbolizer({ ...text, font: 'bold 23px Arial, sans-serif', fill: '#485052', width: 3 }) },
  { dataLayer: 'place', filter: is('town', 'village'), maxzoom: 10,
    symbolizer: new CenteredTextSymbolizer({ ...text, font: 'bold 10px Arial, sans-serif', fill: '#667269' }) },
  { dataLayer: 'place', filter: is('town', 'village', 'suburb', 'neighbourhood', 'hamlet'), minzoom: 11,
    symbolizer: new CenteredTextSymbolizer({ ...text, font: 'bold 13px Arial, sans-serif', fill: '#777d76' }) },
  { dataLayer: 'waterway', symbolizer: new LineLabelSymbolizer({ ...along, fill: '#3683b0', stroke: '#dff4ff' }) },
  { dataLayer: 'transportation_name', minzoom: 12, filter: arterial,
    symbolizer: new LineLabelSymbolizer({ ...along, repeatDistance: 350 }) },
  { dataLayer: 'transportation_name', minzoom: 14, filter: street,
    symbolizer: new LineLabelSymbolizer({ ...along, font: '11px Arial, sans-serif' }) },
  { dataLayer: 'housenumber', minzoom: 16, maxzoom: 16, symbolizer: new Padding(6, houseNumber) },
  { dataLayer: 'housenumber', minzoom: 17, symbolizer: new Padding(1, houseNumber) },
  { dataLayer: 'poi', minzoom: 16, filter: (_, feature) => civicLabel(feature.props),
    symbolizer: new OffsetTextSymbolizer({ ...text, font: '600 12px Arial, sans-serif',
      fill: '#45647e', offsetY: 15, offsetX: 18 }) },
]

// Reject a label as a whole before collision detection. Clipping the tile
// alone can leave a few letters of the next village on the edge of the disk.
function insideDisk(rule: LabelRule): LabelRule {
  return { ...rule, symbolizer: {
    place(layout, geom, feature) {
      const labels = rule.dataLayer === 'housenumber'
        ? numberLabels(geom, point => rule.symbolizer.place(layout, [[point]], feature))
        : rule.symbolizer.place(layout, geom, feature)
      if (!labels?.length) return
      const center = CRS.EPSG3857.latLngToPoint(latLng(MAYKOP), layout.zoom)
      const radius = radiusAtZoom(layout.zoom)
      return labels.filter(label => label.bboxes.every(box => labelFits(center, radius, box)))
    },
  } }
}

export function cityTiles(url: string, unavailable: () => void) {
  const layer = leafletLayer({
    url, paintRules, labelRules: labelRules.map(insideDisk), maxDataZoom: 14, maxZoom: 19, noWrap: true,
    devicePixelRatio: Math.min(2, Math.max(1.5, window.devicePixelRatio)),
    backgroundColor: '#f0efea', lang: 'ru',
    attribution: '<a href="https://openfreemap.org/">OpenFreeMap</a> © <a href="https://openmaptiles.org/">OpenMapTiles</a> © <a href="https://openstreetmap.org/copyright">OpenStreetMap</a>'
  })
  // Protomaps paints failed vector requests as blank canvas without firing
  // Leaflet's tileerror. Observe the source before that error is swallowed.
  const view: View = layer.views.get('')
  const source = view.tileCache.source
  view.tileCache.source = {
    async get(coords, size) {
      try {
        const data = await source.get(coords, size)
        if (!data.size) unavailable()
        return data
      } catch (error) {
        if (!(error instanceof DOMException && error.name === 'AbortError')) unavailable()
        throw error
      }
    },
  }
  return layer as unknown as GridLayer
}
