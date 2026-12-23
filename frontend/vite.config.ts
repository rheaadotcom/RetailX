import { readFileSync } from 'node:fs'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

// Only expose aggregate counters. Source reports also contain local paths and S3 URIs.
function readReport(name: string) {
  try {
    return JSON.parse(readFileSync(new URL('../reports/' + name + '.json', import.meta.url), 'utf8')) ?? {}
  } catch {
    return {}
  }
}

function counters(name: string, fields: string) {
  const report = readReport(name)
  return Object.fromEntries(fields.split(' ').flatMap<[string, number | boolean | string]>(key => {
    const value = report[key]
    if (typeof value === 'number' || typeof value === 'boolean') return [[key, value]]
    if (key === 'status' && typeof value === 'string' && /^[A-Z_]+$/.test(value)) return [[key, value]]
    return []
  }))
}

const exportsReport = readReport('cloud_export_report').tables ?? {}
const athena = readReport('athena_report').tables ?? {}
const names = new Set([...Object.keys(exportsReport), ...Object.keys(athena)])
const count = (n: unknown) => Number.isSafeInteger(n) ? n : null
const reports = {
  raw: counters('data_quality_report', 'total_files total_profiled_rows successful_files failed_files total_duplicate_rows'),
  checks: counters('advanced_quality_report', 'total_sales_rows rules_checked issue_types_detected'),
  spark: counters('spark_transformation_report', 'source_records accepted_records quarantined_records reconciled'),
  bronze: counters('bronze_ingestion_report', 'files_discovered files_loaded files_skipped files_failed files_unmapped records_loaded status'),
  sales: counters('silver_sales_report', 'accepted_records rejected_records execution_seconds reconciled'),
  activity: counters('silver_activity_report', 'accepted_records rejected_records execution_seconds reconciled'),
  gold: counters('gold_facts_report', 'gold_sales gold_activity reconciled execution_seconds'),
  dimensions: counters('gold_dimensions_report', 'scd_type_2_valid'),
  bi: counters('business_analytics', 'analytics_modules execution_seconds'),
  tables: [...names].filter(name => /^(fact|dim)_[a-z_]+$/.test(name)).map(name => ({
    name, exported: count(exportsReport[name]?.records),
    parquet: count(athena[name]?.parquet_records),
    queried: count(athena[name]?.athena_records),
    matched: typeof athena[name]?.reconciled === 'boolean' ? athena[name].reconciled : null,
  })),
}

export default defineConfig({
  plugins: [react(), tailwindcss()],
  define: { __REPORTS__: JSON.stringify(reports) },
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: 'charts', test: /node_modules[\\/](recharts|victory-vendor|d3-[^\\/]+)[\\/]/ },
            { name: 'motion', test: /node_modules[\\/](framer-motion|motion-dom|motion-utils)[\\/]/ },
          ],
        },
      },
    },
  },
})
