import { CITY_BOUNDS } from './cityMap'

export interface Report {
  title?: string
  category?: string
  id: number
  place: string
  description: string
  lat: number
  lon: number
}

const endpoint = import.meta.env.VITE_REPORTS_URL
export const demo = !endpoint && import.meta.env.DEV

const examples: Report[] = [
  { id: 126, title: 'Просела плитка', category: 'Тротуары', place: 'Соборная площадь', description: 'На пешеходной дорожке возле сквера просела плитка.', lat: 44.6098, lon: 40.0982 },
  { id: 125, title: 'Не горят фонари', category: 'Освещение', place: 'Городской парк', description: 'На аллее у набережной вечером не горят два фонаря.', lat: 44.5994, lon: 40.0994 },
  { id: 124, title: 'Вода на тротуаре', category: 'Водоотведение', place: 'Западный', description: 'После дождя на тротуаре у остановки скапливается вода.', lat: 44.627, lon: 40.064 },
  { id: 123, title: 'Повреждён знак', category: 'Дорожные знаки', place: 'Северный', description: 'У въезда в посёлок повреждён дорожный знак.', lat: 44.653, lon: 40.119 },
  { id: 122, title: 'Стёрлась разметка', category: 'Разметка', place: 'Восточная часть Майкопа', description: 'У пешеходного перехода стёрлась разметка.', lat: 44.613, lon: 40.131 },
]

export async function loadReports(signal: AbortSignal): Promise<Report[]> {
  if (demo) return examples
  if (!endpoint) throw new Error('Источник заявок пока не подключён.')
  const response = await fetch(endpoint, { signal, headers: { Accept: 'application/json' } })
  if (!response.ok) throw new Error('Не удалось загрузить заявки.')
  const data: unknown = await response.json()
  if (!Array.isArray(data)) throw new Error('Неверный формат списка заявок.')

  return data.filter(item =>
    item?.status === 'approved' && Number.isSafeInteger(item.id) &&
    typeof item.place === 'string' && typeof item.description === 'string' &&
    Number.isFinite(item.lat) && Number.isFinite(item.lon) &&
    CITY_BOUNDS.contains([item.lat, item.lon])
  ).map(item => ({
    ...item,
    title: typeof item.title === 'string' ? item.title : undefined,
    category: typeof item.category === 'string' ? item.category : undefined,
  }))
}
