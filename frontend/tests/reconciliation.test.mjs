import assert from 'node:assert/strict'
import { test } from 'node:test'

const origin = process.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

async function fetchApi(path) {
  const response = await fetch(new URL('/api/' + path, origin))
  assert.ok(response.ok, path + ' HTTP ' + response.status)
  return response.json()
}

test('warehouse matches the supplied reference snapshot', async () => {
  const [health, kpis, warehouse, daily, monthly, activity] = await Promise.all(
    ['health', 'dashboard/kpis', 'warehouse/status', 'sales/daily', 'sales/monthly', 'activity/summary'].map(fetchApi)
  )
  assert.equal(health.database_connected, true)
  assert.equal(kpis.total_transactions, 299056)
  assert.equal(kpis.total_units_sold, 896023)
  assert.equal(kpis.net_revenue, 2141355216.98)
  assert.equal(kpis.gross_revenue, 2266047335.27)
  assert.equal(kpis.total_discount, 124692118.29)
  assert.equal(Math.round((kpis.gross_revenue - kpis.net_revenue) * 100), Math.round(kpis.total_discount * 100))
  const counts = Object.fromEntries(warehouse.map(row => [row.dataset, row.records]))
  assert.equal(counts.Sales, kpis.total_transactions)
  assert.equal(counts['Customer Activity'], 20000)
  assert.equal(counts.Sales + counts['Customer Activity'], 319056)
  const total = (rows, field) => rows.reduce((sum, row) => sum + row[field], 0)
  assert.equal(total(activity, 'total_events'), counts['Customer Activity'])
  assert.equal(total(daily, 'units_sold'), kpis.total_units_sold)
  for (const rows of [daily, monthly]) {
    assert.equal(total(rows, 'transactions'), kpis.total_transactions)
  }
  const cents = n => Math.round(n * 100)
  assert.equal(cents(total(daily, 'gross_revenue')), cents(kpis.gross_revenue))
  assert.equal(cents(total(daily, 'net_revenue')), cents(kpis.net_revenue))
  assert.equal(cents(total(monthly, 'revenue')), cents(kpis.net_revenue))
})
