import axios from 'axios'
import { useQuery } from '@tanstack/react-query'
import { reportRows } from './reports'

export const baseURL = (import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.DEV ? 'http://127.0.0.1:8000' : window.location.origin)).replace(/\/+$/, '')
export const cloudMode = (import.meta.env.VITE_DATA_MODE || (import.meta.env.DEV ? 'local' : 'cloud')) === 'cloud'
const client = axios.create({ baseURL, timeout: 20000 })

type Performance = { transactions: number; revenue: number }
type Ranked = Performance & { units_sold: number }
export interface Responses {
  health: { status: string; database: string; database_connected: boolean; timestamp: string
    published_at?: string; stale?: boolean; version?: string }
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

// Check fields before they reach charts or downloads. Only export declared columns.
type FieldKind<T> = null extends T ? 'nullable' :
  T extends boolean ? 'boolean' : T extends number ? 'number' : 'text' | 'date'
type Row<T> = T extends (infer R)[] ? R : T
type Schema<T> = { [P in keyof T]: FieldKind<T[P]> }
const performanceFields = { transactions: 'number', revenue: 'number' } as const
const fields: { [K in Dataset]: Schema<Row<Responses[K]>> } = {
  health: { status: 'text', database: 'text', database_connected: 'boolean', timestamp: 'date' },
  kpis: {
    total_transactions: 'number', total_units_sold: 'number', gross_revenue: 'number',
    net_revenue: 'number', total_discount: 'number', avg_transaction_value: 'number', unique_customers: 'number',
  },
  daily: { sales_date: 'date', transactions: 'number', units_sold: 'number', gross_revenue: 'number', net_revenue: 'number' },
  monthly: { ...performanceFields, sales_month: 'date', previous_revenue: 'nullable', growth_pct: 'nullable' },
  products: { ...performanceFields, product_id: 'text', units_sold: 'number', revenue_rank: 'number', row_num: 'number' },
  stores: { ...performanceFields, store_id: 'text', units_sold: 'number', store_rank: 'number' },
  channels: { ...performanceFields, channel_name: 'text', revenue_share_pct: 'number' },
  payments: { ...performanceFields, payment_method: 'text', transaction_share_pct: 'number' },
  segments: { customer_segment: 'text', customers: 'number', revenue: 'number', avg_frequency: 'number' },
  activity: { event_type: 'text', total_events: 'number', unique_customers: 'number' },
  events: { event_type: 'text', total_events: 'number', activity_date: 'date' },
  warehouse: { dataset: 'text', records: 'number' },
}

function parseRow(key: Dataset, row: unknown) {
  if (!row || typeof row !== 'object' || Array.isArray(row)) throw new Error('Invalid API row')
  const result: Record<string, unknown> = {}
  if (key === 'health' && 'database' in row && row.database === 'S3') {
    const { published_at, stale, version } = row as Record<string, unknown>
    if (typeof published_at !== 'string' || !Number.isFinite(Date.parse(published_at)) ||
        typeof stale !== 'boolean' || typeof version !== 'string') throw new Error('Invalid publication metadata')
    Object.assign(result, { published_at, stale, version })
  }
  for (const [name, kind] of Object.entries(fields[key])) {
    const value = (row as Record<string, unknown>)[name]
    const valid = kind === 'text' ? typeof value === 'string' && value.trim().length > 0
      : kind === 'date' ? typeof value === 'string' && /^\d{4}-\d{2}-\d{2}/.test(value) && Number.isFinite(Date.parse(value))
      : kind === 'boolean' ? typeof value === 'boolean'
      : Number.isFinite(value) || (kind === 'nullable' && value === null)
    if (!valid) throw new Error('Invalid API field: ' + name)
    result[name] = value
  }
  return result
}

async function request<K extends Dataset>(key: K): Promise<Responses[K]> {
  const { data } = await client.get<unknown>('/api/' + paths[key])
  const list = key !== 'health' && key !== 'kpis'
  if (!data || typeof data !== 'object' || Array.isArray(data) !== list) {
    throw new Error('Unexpected response from the RetailX API')
  }
  return (Array.isArray(data) ? data.map(row => parseRow(key, row)) : parseRow(key, data)) as Responses[K]
}

export function useData<K extends Dataset>(key: K, enabled = true) {
  return useQuery({
    queryKey: ['retailx', key],
    // Keep short, read-only requests in the cache across observer remounts.
    queryFn: () => request(key),
    enabled,
    staleTime: key === 'health' ? 15000 : 60000,
    refetchInterval: key === 'health' && cloudMode ? 60000 : false,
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
export async function exportCsv(page: string) {
  const keys = exportsByPage[page]
  if (!keys) return 'No data available for export'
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
  const incomplete = results.some(r => r.status === 'rejected')
  if (!rows.length) return incomplete ? 'Export failed. Please try again.' : 'No data available for export'
  const fields = [...new Set(rows.flatMap(row => Object.keys(row)))]
  const lines = [fields.map(cell).join(','), ...rows.map(row => fields.map(f => cell(row[f])).join(','))]
  const blob = new Blob(['\ufeff', lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const link = document.createElement('a')
  link.download = 'RetailX-' + page + (incomplete ? '-partial' : '') + '.csv'
  link.href = URL.createObjectURL(blob)
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 30000)
  return incomplete ? 'Partial CSV downloaded. Some data could not be loaded.' : 'CSV downloaded'
}
