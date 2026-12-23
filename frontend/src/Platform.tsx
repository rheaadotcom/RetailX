import { useState } from 'react'
import { ChartNoAxesCombined, CloudCog, Database, FileStack, Layers, SearchCheck, Server, ShieldCheck, Workflow, Zap } from 'lucide-react'
import { useData } from './api'
import { cloudRows, stages } from './reports'
import './platform.css'

const icons = [FileStack, ShieldCheck, Zap, Server, Layers, Database, ChartNoAxesCombined]
const display = (v?: number | boolean | string) => typeof v === 'boolean' ? v ? 'Yes' : 'No' : v?.toLocaleString('en-US') ?? 'Unavailable'

export function Architecture({initial = 0}: {initial?: number}) {
  const [index, select] = useState(initial)
  const stage = stages[index]
  return <div className="rx-architecture">
    <div className="rx-stages">
      {stages.map(({name}, i) => {
        const Icon = icons[i]
        return <button key={name} aria-pressed={index === i} onClick={() => select(i)}>
          <span><Icon size={19}/></span>{name}
        </button>
      })}
    </div>
    <div className="rx-stage" aria-live="polite">
      <div><small>Stage 0{index + 1}</small><h3>{stage.name}</h3><p>{stage.detail}</p></div>
      <dl>{Object.entries(stage.metrics).map(([label,value]) =>
        <div key={label}><dt>{label}</dt><dd>{display(value)}</dd></div>)}</dl>
    </div>
  </div>
}

export function Pipeline() {
  const {data, isPending, isError, refetch} = useData('warehouse')
  return <div className="rx-platform">
    <section>
      <h2><Workflow/>Processing stages</h2>
      <p>Select a stage to inspect its saved report. Each report reflects its own run.</p>
      <Architecture initial={5}/>
    </section>
    <section>
      <h2><Database/>Warehouse facts</h2>
      {isPending ? <p className="animate-pulse">Reading warehouse totals…</p> :
        isError ? <p>Warehouse unavailable. <button onClick={() => refetch()}>Retry</button></p> :
        data?.length ? <dl>{data.map(row => <div key={row.dataset}><dt>{row.dataset}</dt><dd>{display(row.records)}</dd></div>)}
          <div><dt>Total Gold facts</dt><dd>{display(data.reduce((sum,row) => sum + row.records, 0))}</dd></div></dl>
        : <p>No warehouse totals available.</p>}
    </section>
  </div>
}

export function Cloud() {
  return <div className="rx-platform">
    <section>
      <h2><CloudCog/>AWS data lake</h2>
      <p>Saved S3 export and Athena reports. These counts reflect the last reported runs.</p>
      <dl>{[
        ['S3 exports',cloudRows.filter(r => typeof r.exported === 'number').length],
        ['Athena tables',cloudRows.filter(r => typeof r.athena === 'number').length],
        ['Verified tables',cloudRows.filter(r => r.status === 'Verified').length],
      ].map(([label,count]) => <div key={label}><dt>{label}</dt><dd>{cloudRows.length ? count : 'Unavailable'}</dd></div>)}</dl>
    </section>
    <section>
      <h2><SearchCheck/>Table reconciliation</h2>
      <p>Verified tables have matching counts across the export, Parquet files and Athena query. Pending tables await a complete check.</p>
      {!cloudRows.length ? <p>No cloud reports available.</p> :
        <div className="rx-scroll" tabIndex={0}>
          <table><thead><tr><th>Table</th><th>S3 export</th><th>Parquet</th><th>Athena</th><th>Status</th></tr></thead>
            <tbody>{cloudRows.map(r => <tr key={r.table}>
              <td>{r.table}</td><td>{display(r.exported)}</td><td>{display(r.parquet)}</td><td>{display(r.athena)}</td>
              <td><span data-status={r.status}>{r.status}</span></td>
            </tr>)}</tbody>
          </table>
        </div>}
    </section>
  </div>
}
