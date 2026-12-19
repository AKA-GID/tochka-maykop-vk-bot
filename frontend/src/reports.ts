import { CITY_BOUNDS } from './cityMap'
import labels from '../../maykop_vk/labels.json'

export type Category = keyof typeof labels
export { labels }
export interface Report {
  title: string
  category: Category
  id: number
  lat: number
  lon: number
}

export async function loadReports(signal: AbortSignal): Promise<Report[]> {
  const response = await fetch(import.meta.env.VITE_REPORTS_URL || '/api/reports', { signal })
  if (!response.ok) throw new Error('API недоступен')
  const data: unknown = await response.json()
  if (!Array.isArray(data)) throw new Error('Неверный формат')
  return data.filter(item =>
    item?.status === 'approved' && Number.isSafeInteger(item.id) &&
    Number.isFinite(item.lat) && Number.isFinite(item.lon) &&
    CITY_BOUNDS.contains([item.lat, item.lon])
  ).map(item => ({
    id: item.id, lat: item.lat, lon: item.lon,
    title: typeof item.title === 'string' ? item.title : 'Проблема на карте',
    category: Object.hasOwn(labels, item.category) ? item.category : 'other',
  }))
}

export const categories = Object.keys(labels) as Category[]

export function quantity(count: number) {
  const end = count % 10, last = count % 100
  const word = last >= 11 && last <= 14 ? 'заявок'
    : end === 1 ? 'заявка' : end >= 2 && end <= 4 ? 'заявки' : 'заявок'
  return count + ' ' + word
}
