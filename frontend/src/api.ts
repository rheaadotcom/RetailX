import axios from 'axios'
import { useQuery } from '@tanstack/react-query'
import { reportRows } from './reports'

export const baseURL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')
const client = axios.create({ baseURL, timeout: 20000 })

type Performance = { transactions: number; revenue: number }
type Ranked = Performance & { units_sold: number }
export interface Responses {
  health: { status: string; database: string; database_connected: boolean; timestamp: string }
  kpis: {
    total_transactions: number
    total_units_sold: number
    gross_revenue: number
    net_revenue: number
    total_discount: number
    avg_transaction_value: number
    unique_customers: number
  }
  daily: {
    sales_date: string
    transactions: number
    units_sold: number
    gross_revenue: number
    net_revenue: number
  }[]
  monthly: (Performance & {
    sales_month: string
    previous_revenue: number | null
    growth_pct: number | null
  })[]
  products: (Ranked & { product_id: string; row_num: number; revenue_rank: number })[]
  stores: (Ranked & { store_id: string; store_rank: number })[]
  channels: (Performance & { channel_name: string; revenue_share_pct: number })[]
  payments: (Performance & { payment_method: string; transaction_share_pct: number })[]
  segments: { customer_segment: string; customers: number; revenue: number; avg_frequency: number }[]
  activity: { event_type: string; total_events: number; unique_customers: number }[]
  events: { event_type: string; total_events: number; activity_date: string }[]
  warehouse: { dataset: string; records: number }[]
}

export type Dataset = keyof Responses
const paths: Record<Dataset, string> = {
  health: 'health',
  kpis: 'dashboard/kpis',
  daily: 'sales/daily',
  monthly: 'sales/monthly',
  products: 'products/top?limit=100',
  stores: 'stores/performance',
  channels: 'channels/performance',
  payments: 'payments/performance',
  segments: 'customers/segments',
  activity: 'activity/summary',
  events: 'activity/daily',
  warehouse: 'warehouse/status',
}

async function request<K extends Dataset>(key: K, signal?: AbortSignal): Promise<Responses[K]> {
  const { data } = await client.get<Responses[K]>('/api/' + paths[key], { signal })
  const list = key !== 'health' && key !== 'kpis'
  if (!data || typeof data !== 'object' || Array.isArray(data) !== list) {
    throw new Error('Unexpected response from the RetailX API')
  }
  return data
}

export function useData<K extends Dataset>(key: K) {
  return useQuery({
    queryKey: ['retailx', key],
    queryFn: ({ signal }) => request(key, signal),
    staleTime: key === 'health' ? 15000 : 60000,
    retry: 1,
  })
}

const exportsByPage: Record<string, Dataset[]> = {
  dashboard: ['kpis', 'daily', 'monthly', 'products', 'stores', 'channels', 'payments', 'segments', 'activity', 'events'],
  sales: ['kpis', 'daily', 'monthly'],
  products: ['products'],
  stores: ['stores'],
  channels: ['channels', 'payments'],
  customers: ['segments', 'activity', 'events'],
  pipeline: ['warehouse'],
  cloud: [],
}

function cell(value: unknown) {
  const raw = String(value ?? '')
  const safe = typeof value === 'string' && /^\s*[=+@-]/.test(raw) ? "'" + raw : raw
  return '"' + safe.replaceAll('"', '""') + '"'
}

// One header keeps multi-dataset downloads filterable in spreadsheets.
export async function exportCsv(page: string): Promise<boolean> {
  const keys = exportsByPage[page]
  if (!keys) return false
  const results = await Promise.allSettled(keys.map(key => request(key)))
  const rows: Record<string, unknown>[] = []
  results.forEach((result, i) => {
    if (result.status === 'rejected') return
    const data = result.value
    for (const row of Array.isArray(data) ? data : [data]) {
      rows.push({ source: keys[i], ...row })
    }
  })
  if (page === 'pipeline' || page === 'cloud') {
    for (const row of reportRows(page)) rows.push({ source: page, ...row })
  }
  if (!rows.length) return false
  const fields = [...new Set(rows.flatMap(row => Object.keys(row)))]
  const lines = [fields.map(cell).join(','), ...rows.map(row => fields.map(f => cell(row[f])).join(','))]
  const blob = new Blob(['\ufeff', lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const link = document.createElement('a')
  link.download = 'RetailX-' + page + (results.some(r => r.status === 'rejected') ? '-partial' : '') + '.csv'
  link.href = URL.createObjectURL(blob)
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 30000)
  return true
}
