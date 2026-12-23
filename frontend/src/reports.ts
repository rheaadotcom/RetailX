type Value = number | string | boolean | undefined
type Table = { name: string, exported: number | null, parquet: number | null, queried: number | null, matched: boolean | null }
declare const __REPORTS__: Record<'raw'|'checks'|'spark'|'bronze'|'sales'|'activity'|'gold'|'dimensions'|'bi', Record<string, Value>> & { tables: Table[] }
const {raw, checks, spark, bronze, sales, activity, gold, dimensions, bi, tables} = __REPORTS__

type Stage = { name: string, detail: string, metrics: Record<string, Value> }
export const stages: Stage[] = [
  {name:'Source files', detail:'CSV and JSONL files supply sales, customer activity and reference data.', metrics:{
    'Files':raw.total_files, 'Profiled rows':raw.total_profiled_rows, 'Files read':raw.successful_files, 'Failed files':raw.failed_files,
  }},
  {name:'Data quality', detail:'Validation rules flag duplicates, invalid timestamps and pricing errors before analysis.', metrics:{
    'Sales rows':checks.total_sales_rows, 'Rules checked':checks.rules_checked, 'Issue types':checks.issue_types_detected, 'Duplicate rows across files':raw.total_duplicate_rows,
  }},
  {name:'PySpark ETL', detail:'PySpark transforms customer activity into Parquet and isolates rejected events.', metrics:{
    'Source rows':spark.source_records, 'Accepted':spark.accepted_records, 'Quarantined':spark.quarantined_records, 'Reconciled':spark.reconciled,
  }},
  {name:'Oracle Bronze', detail:'Oracle records raw file batches. Counts refer to the reported ingestion run only.', metrics:{
    'Batch status':bronze.status, 'Rows loaded':bronze.records_loaded, 'Files loaded':bronze.files_loaded, 'Skipped':bronze.files_skipped, 'Unmapped':bronze.files_unmapped, 'Failed':bronze.files_failed,
  }},
  {name:'Silver', detail:'Silver separates accepted sales and activity from rejected records and checks each total against its source.', metrics:{
    'Sales accepted':sales.accepted_records, 'Sales rejected':sales.rejected_records, 'Sales reconciled':sales.reconciled, 'Sales duration (s)':sales.execution_seconds,
    'Events accepted':activity.accepted_records, 'Events rejected':activity.rejected_records, 'Events reconciled':activity.reconciled, 'Activity duration (s)':activity.execution_seconds,
  }},
  {name:'Gold', detail:'The dimensional model links sales and activity to shared dimensions. Type 2 history preserves changes to customer records.', metrics:{
    'Sales':gold.gold_sales, 'Customer activity':gold.gold_activity, 'Reconciled':gold.reconciled, 'Fact load (s)':gold.execution_seconds, 'SCD Type 2 valid':dimensions.scd_type_2_valid,
  }},
  {name:'Business intelligence', detail:'SQL views aggregate Gold facts for revenue analysis, customer segmentation and performance comparisons.', metrics:{
    'Analytics modules':bi.analytics_modules, 'Execution time (s)':bi.execution_seconds,
  }},
]

export const cloudRows = tables.map(({name,exported,parquet,queried,matched}) => ({
  table:name, exported:exported ?? 'Unavailable', parquet:parquet ?? 'Unavailable', athena:queried ?? 'Unavailable',
  status: matched === false || (parquet !== null && queried !== null && parquet !== queried) ||
    (exported !== null && parquet !== null && exported !== parquet) ? 'Mismatch'
    : exported === null ? 'Unavailable'
    : matched === null || parquet === null || queried === null ? 'Pending' : 'Verified',
}))

export function reportRows(page: string): Record<string, string|number>[] {
  if (page.includes('cloud')) return cloudRows
  if (!page.includes('pipeline')) return []
  return stages.flatMap(stage => Object.entries(stage.metrics).map(([metric,value]) => ({
    stage: stage.name, metric, value: typeof value === 'number' ? value : String(value ?? 'Unavailable'),
  })))
}
