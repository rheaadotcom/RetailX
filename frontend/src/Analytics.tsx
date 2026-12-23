import { useId, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, ArrowUpRight, ArrowDown, ArrowUp, ArrowUpDown, Wallet, ShoppingBag, Package, Users, Search } from 'lucide-react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { UseQueryResult } from '@tanstack/react-query'
import { useData } from './api'
import './analytics.css'

const palette = ['#3788F8', '#79BCFF', '#AEC9E9', '#739FCF', '#425C84']
const fmt = (n: number) => n.toLocaleString('en-US', {maximumFractionDigits: 2})
const compact = (n: number) => n.toLocaleString('en-US', {notation:'compact', maximumFractionDigits:2})
const share = (n: number, total?: number) => total ? (n / total * 100).toFixed(2)+'%' : '—'
const label = (s: string) => s.replaceAll('_',' ').replace(/^./, x => x.toUpperCase())
const date = (s: string, month = false) => new Date(s.slice(0,10)+'T00:00:00').toLocaleDateString('en-US', month ? {month:'short',year:'numeric'} : {month:'short',day:'numeric'})

function Result<T>({query, children}:{query:UseQueryResult<T>,children:(data:T)=>ReactNode}) {
  if (query.isError) return <div className="rx-state" role="alert">Unable to load data <button onClick={()=>query.refetch()}>Retry</button></div>
  if (query.isPending) return <div className="rx-state rx-loading" role="status">Loading…</div>
  if (!query.data || !Object.keys(query.data).length) return <div className="rx-state">No data available</div>
  return children(query.data)
}

function More({to, title}:{to:string,title:string}) {
  return <Link className="rx-more" to={to} aria-label={title}><ArrowUpRight size={16}/></Link>
}

function Metrics({sales=false}:{sales?:boolean}) {
  const kpis = useData('kpis')
  return <Result query={kpis}>{k=><div className="rx-tiles">
    {([
      ['Net revenue',k.net_revenue,'After discounts',Wallet,'/sales'],
      ['Sales records',k.total_transactions,'Total transactions',ShoppingBag,'/sales'],
      ['Units sold',k.total_units_sold,'Across all products',Package,'/products'],
      ['Unique customers',k.unique_customers,'Distinct buyers',Users,'/customers']
    ] as const).map(([name,value,caption,Icon,to],i)=>{
      const content = <>
        <span>{name}</span><i><Icon size={18} strokeWidth={1.7}/></i>
        <div><strong title={fmt(value)}>{i===0 ? compact(value) : fmt(value)}</strong><small>{caption}</small></div>
      </>
      if (sales && to==='/sales') return <div key={name} className="rx-card rx-tile">{content}</div>
      return <Link key={name} to={to} className="rx-card rx-tile">
        {content}<span className="rx-more"><ArrowRight size={16}/></span>
      </Link>
    })}
  </div>}</Result>
}

function Details(){
  const kpis = useData('kpis')
  const monthly = useData('monthly')
  return <div className="rx-card rx-details">
    <Result query={kpis}>{k=><>
      <div>Gross revenue<strong title={fmt(k.gross_revenue)}>{compact(k.gross_revenue)}</strong></div>
      <div>Average transaction value<strong>{fmt(k.avg_transaction_value)}</strong></div>
      <div>Total discounts<strong title={fmt(k.total_discount)}>{compact(k.total_discount)}</strong>{share(k.total_discount,k.gross_revenue)} of gross</div>
    </>}</Result>
    <Result query={monthly}>{m=>{
      const last=m[m.length-1]
      return <div>Monthly growth<strong>{last.growth_pct == null ? 'Unavailable' : last.growth_pct+'%'}</strong>{last.growth_pct==null ? 'No previous month' : date(last.sales_month,true)}</div>
    }}</Result>
  </div>
}

const tip = {
  contentStyle:{background:'var(--card)', border:'1px solid var(--border)', color:'var(--text)', borderRadius:12, fontSize:12, boxShadow:'0 8px 28px #172a461c'},
  itemStyle:{color:'var(--text)'},
  formatter:(n:unknown) => fmt(Number(n)),
  isAnimationActive:false,
}
type Point = {time:string, value:number, second?:number}
function visibleRange(data:Point[], monthly:boolean) {
  const format=new Intl.DateTimeFormat('en-US',{month:'short',year:'numeric',day:monthly?undefined:'numeric'})
  const local=(p:Point)=>new Date(p.time.slice(0,10)+'T00:00:00')
  return format.formatRange(local(data[0]),local(data[data.length-1]))
}
function Trend({data,names,monthly=false}:{data:Point[],names:string[],monthly?:boolean}) {
  const id=useId()
  const single=monthly && data.length===1
  return <>
    <div className="rx-key">
      {names.map((name,i)=><span key={name}><i style={{background:palette[i]}}/>{name}{single && <b>{fmt(data[0].value)}</b>}</span>)}
      {names[0]==='Net revenue' && data.length>0 && <small>{visibleRange(data,monthly)}</small>}
    </div>
    <div className="rx-plot">
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <AreaChart data={data} margin={{right:12,bottom:0,top:6,left:0}}>
          <defs>{names.map((name,i)=><linearGradient key={name} id={id+i} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor={palette[i]} stopOpacity=".38"/>
            <stop offset="100%" stopColor={palette[i]} stopOpacity=".025"/>
          </linearGradient>)}</defs>
          <CartesianGrid vertical={false} strokeDasharray="4 4" stroke="var(--border)"/>
          <XAxis dataKey="time" tickFormatter={v=>date(v,monthly)} minTickGap={19} tickMargin={10} axisLine={false} tickLine={false} tick={{fill:'var(--muted)',fontSize:11}}/>
          <YAxis width={49} tickFormatter={compact} domain={single?[0,Math.max(1,data[0].value*1.25)]:['auto','auto']} tickCount={6} axisLine={false} tickLine={false} tick={{fill:'var(--muted)',fontSize:11}}/>
          <Tooltip {...tip} labelFormatter={v=>String(v).slice(0,monthly?7:10)} cursor={{stroke:'var(--blue)',strokeDasharray:'4 3'}}/>
          {names.map((name,i)=><Area key={name} type="linear" name={name} dataKey={i?'second':'value'} strokeWidth={2.2} stroke={palette[i]} fill={`url(#${id+i})`} dot={data.length===1 ? {r:6,fill:palette[i],stroke:'var(--card)'} : false} activeDot={{r:single?7:4}} isAnimationActive={false}/>).reverse()}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  </>
}

function Revenue({mode='Revenue trend'}:{mode?:string}) {
  const daily=useData('daily')
  const [period, setPeriod]=useState('daily')
  const monthly=useData('monthly', period==='monthly')
  const sales=mode==='Revenue trend'
  return <section className="rx-card">
    <div className="rx-heading"><h2>{mode}</h2>
      <select aria-label={mode+' period'} value={period} onChange={e=>setPeriod(e.target.value)}>
        <option value="daily">Daily</option><option value="7">Last 7 days</option><option value="14">Last 14 days</option>{sales && <option value="monthly">Monthly</option>}
      </select>
    </div>
    {period==='monthly' ? <Result query={monthly}>{rows=><Trend monthly names={['Net revenue']} data={rows.map(r=>({time:r.sales_month,value:r.revenue}))}/>}</Result> :
      <Result query={daily}>{rows=>{
        const end=Date.parse(rows[rows.length-1].sales_date.slice(0,10))
        const selected=period==='daily' ? rows : rows.filter(r=>end-Date.parse(r.sales_date.slice(0,10)) < Number(period)*86400000)
        return <Trend names={sales?['Net revenue','Gross revenue']:[mode]} data={selected.map(r=>({
          time:r.sales_date,value:sales?r.net_revenue:mode==='Transactions'?r.transactions:Number((r.gross_revenue-r.net_revenue).toFixed(2)), second:r.gross_revenue
        }))}/>
      }}</Result>}
  </section>
}

function Ranking({product=false,full=false}:{product?:boolean,full?:boolean}) {
  const query=useData(product?'products':'stores')
  const [metric,setMetric]=useState('revenue')
  return <section className="rx-card">
    <div className="rx-heading"><h2>{full?'Top '+(product?'products':'stores'):'Revenue by store'}</h2>
      {full?<select aria-label="Ranking metric" value={metric} onChange={e=>setMetric(e.target.value)}>
        <option value="revenue">Revenue</option><option value="units_sold">Units sold</option><option value="transactions">Transactions</option>
      </select>:<More to="/stores" title="View all stores"/>}
    </div>
    <Result query={query}>{rows=>{
      const bars = rows.map(r=>({id:'store_id' in r?r.store_id:r.product_id,value:r[metric as 'revenue'|'transactions'|'units_sold']}))
        .sort((a,b)=>b.value-a.value).slice(0,full?12:6).map((r,i)=>({...r,fill:i===0?palette[0]:i<3?'#87BEFF':'#C4DEFF'}))
      return <>
        <div className="rx-key">Top {bars.length} by {label(metric).toLowerCase()}{product && ' within the top '+rows.length+' by revenue'}</div>
        <div className="rx-plot">
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <BarChart data={bars} margin={{top:6,right:0,left:0,bottom:0}}>
              <CartesianGrid vertical={false} strokeDasharray="4 4" stroke="var(--border)"/>
              <XAxis dataKey="id" tickMargin={10} axisLine={false} tickLine={false} tick={{fill:'var(--muted)',fontSize:11}}/>
              <YAxis width={41} domain={[0,'auto']} tickFormatter={compact} tick={{fill:'var(--muted)',fontSize:11}} axisLine={false} tickLine={false}/>
              <Tooltip {...tip} cursor={{fill:'var(--bg)'}}/>
              <Bar dataKey="value" name={label(metric)} radius={[5,5,0,0]} maxBarSize={50} isAnimationActive={false}/>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </>
    }}</Result>
  </section>
}

function Ring({title,rows,to,unit}:{title:string,rows:{name:string,value:number}[],to?:string,unit:string}) {
  const sum=rows.reduce((s,r)=>s+r.value,0)
  return <section className="rx-card">
    <div className="rx-heading"><h2>{title}</h2>{to&&<More to={to} title={'Explore '+title.toLowerCase()}/>}</div>
    <div className="rx-ring">
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <PieChart>
          <Pie dataKey="value" data={rows.map((r,i)=>({...r,fill:palette[i%palette.length]}))} innerRadius={58} outerRadius={78} stroke="none" startAngle={90} endAngle={-270} paddingAngle={2} cornerRadius={3} isAnimationActive={false}/>
          <Tooltip {...tip}/>
        </PieChart>
      </ResponsiveContainer>
      <div className="rx-center"><b>{compact(sum)}</b>{unit}</div>
    </div>
    {rows.map((r,i)=><div key={r.name} className="rx-row"><i style={{background:palette[i%palette.length]}}/>{r.name}<b title={fmt(r.value)}>{share(r.value,sum)}</b></div>)}
  </section>
}

type Value=string|number|null
function Table({title,headers,rows,search,to}:{title:string,headers:string[],rows:Value[][],search?:string,to?:string}){
  const [term,setTerm]=useState('')
  const [sort,setSort]=useState({column:-1,direction:1})
  const data=rows.filter(r=>!term||String(r[1]).toLowerCase().includes(term.trim().toLowerCase()))
  if(sort.column>=0) data.sort((a,b)=>{
    const numericPercent = (v:Value) => typeof v==='string' && /^-?\d+(\.\d+)?%$/.test(v) ? Number(v.slice(0,-1)) : v
    const x=numericPercent(a[sort.column]), y=numericPercent(b[sort.column])
    return sort.direction*(typeof x==='number'&&typeof y==='number'?x-y:String(x).localeCompare(String(y),'en',{numeric:true}))
  })
  return <section className="rx-card rx-table">
    <div className="rx-heading"><h2>{title}</h2>
      {search&&<label><Search size={15}/><input type="search" aria-label={search} placeholder={search} value={term} onChange={e=>setTerm(e.target.value)}/></label>}
      {to&&<More to={to} title={'View '+title.toLowerCase()}/>}
    </div>
    <div className="rx-scroll">
      <table>
        <thead><tr>{headers.map((h,i)=>{
          const Icon=sort.column!==i?ArrowUpDown:sort.direction===1?ArrowUp:ArrowDown
          return <th key={h} aria-sort={sort.column!==i?'none':sort.direction===1?'ascending':'descending'}><button onClick={()=>setSort({column:i,direction:sort.column===i?-sort.direction:1})}>{h}<Icon size={12}/></button></th>
        })}</tr></thead>
        <tbody>{data.map((r,j)=><tr key={j}>{r.map((v,i)=><td key={i}>
          {typeof v==='number'?fmt(v):v??'Unavailable'}
        </td>)}</tr>)}</tbody>
      </table>
      {!data.length&&<div className="rx-state">No matching records</div>}
    </div>
  </section>
}

function Leaders({product=false,summary=false}:{product?:boolean,summary?:boolean}){
  const query=useData(product?'products':'stores')
  const kpis=useData('kpis')
  const entity=product?'Product':'Store'
  return <Result query={query}>{rows=>
    <Table title={summary?'Top products':entity+' rankings'} to={summary?'/products':undefined}
      search={summary?undefined:'Search '+entity.toLowerCase()+' ID'}
      headers={summary?['Product ID','Units sold','Revenue']:['Rank',entity+' ID','Transactions','Units sold','Revenue','Share of net']}
      rows={rows.slice(0,summary?5:rows.length).map(r=>{
        const [id,rank]='product_id' in r?[r.product_id,r.revenue_rank]:[r.store_id,r.store_rank]
        return summary?[id,r.units_sold,r.revenue]:[rank,id,r.transactions,r.units_sold,r.revenue,share(r.revenue,kpis.data?.net_revenue)]
      })}/>
  }</Result>
}

function Channels({summary=false}:{summary?:boolean}){
  const channels=useData('channels')
  const payments=useData('payments')
  const to=summary?'/channels':undefined
  return <>
    <Result query={channels}>{rows=><Ring title="Channel revenue" unit="Net revenue" to={to} rows={rows.map(r=>({name:r.channel_name,value:r.revenue}))}/>}</Result>
    <Result query={payments}>{rows=><Ring title="Payment methods" unit="Transactions" to={to} rows={rows.map(r=>({name:r.payment_method,value:r.transactions}))}/>}</Result>
    {!summary&&<>
      <Result query={channels}>{rows=><Table title="Sales channels" headers={['Channel','Transactions','Transaction share','Revenue','Revenue share']} rows={rows.map(r=>[r.channel_name,r.transactions,share(r.transactions,rows.reduce((sum,x)=>sum+x.transactions,0)),r.revenue,r.revenue_share_pct+'%'])}/>}</Result>
      <Result query={payments}>{rows=><Table title="Payment performance" headers={['Method','Transactions','Transaction share','Revenue','Revenue share']} rows={rows.map(r=>[r.payment_method,r.transactions,r.transaction_share_pct+'%',r.revenue,share(r.revenue,rows.reduce((sum,x)=>sum+x.revenue,0))])}/>}</Result>
    </>}
  </>
}

function Customers({summary=false}:{summary?:boolean}){
  const segments=useData('segments')
  const activity=useData('activity', !summary)
  const events=useData('events')
  const [type,setType]=useState('')
  return <>
    <div className="rx-grid rx-split">
      <section className="rx-card">
        <div className="rx-heading"><h2>Customer activity</h2>
          <select aria-label="Event type" value={type} onChange={e=>setType(e.target.value)}>
            <option value="">All events</option>
            {[...new Set(events.data?.map(r=>r.event_type))].map(t=><option key={t} value={t}>{label(t)}</option>)}
          </select>
        </div>
        <Result query={events}>{rows=>{
          const days=new Map<string,number>()
          for(const r of rows) if(!type||r.event_type===type) days.set(r.activity_date,(days.get(r.activity_date)??0)+r.total_events)
          return <Trend names={['Events']} data={Array.from(days,([time,value])=>({time,value}))}/>
        }}</Result>
      </section>
      <Result query={segments}>{rows=><Ring title="RFM segments" unit="Customers" to={summary?'/customers':undefined} rows={rows.map(r=>({name:r.customer_segment,value:r.customers}))}/>}</Result>
    </div>
    {!summary&&<>
      <p className="text-sm text-[var(--muted)]">Segment revenue excludes sales without an assigned customer.</p>
      <Result query={segments}>{rows=><Table title="Customer segments" headers={['Segment','Customers','Revenue','Avg. purchase frequency']} rows={rows.map(r=>[r.customer_segment,r.customers,r.revenue,r.avg_frequency])}/>}</Result>
      <Result query={activity}>{rows=><Table title="Activity summary" headers={['Event','Events','Unique customers']} rows={rows.map(r=>[label(r.event_type),r.total_events,r.unique_customers])}/>}</Result>
    </>}
  </>
}

function Sales(){
  const daily=useData('daily')
  const monthly=useData('monthly')
  return <>
    <Metrics sales/>
    <Details/>
    <Revenue/>
    <div className="rx-grid"><Revenue mode="Transactions"/><Revenue mode="Discounts"/></div>
    <Result query={monthly}>{rows=><Table title="Monthly performance" headers={['Month','Transactions','Net revenue','Previous revenue','Growth']} rows={rows.map(r=>[r.sales_month.slice(0,7),r.transactions,r.revenue,r.previous_revenue,r.growth_pct==null?null:r.growth_pct+'%'])}/>}</Result>
    <Result query={daily}>{rows=><Table title="Daily sales" headers={['Date','Transactions','Units sold','Gross revenue','Net revenue','Discounts','Discount rate']} rows={rows.map(r=>[r.sales_date.slice(0,10),r.transactions,r.units_sold,r.gross_revenue,r.net_revenue,r.gross_revenue-r.net_revenue,share(r.gross_revenue-r.net_revenue,r.gross_revenue)])}/>}</Result>
  </>
}

function Overview(){
  return <>
    <Metrics/>
    <div className="rx-grid rx-split"><Revenue/><Ranking/></div>
  </>
}

export function Preview(){
  return <div className="rx-analytics"><Overview/></div>
}

export function Analytics({page}:{page:string}){
  return <div className="rx-analytics">
    {page==='dashboard'&&<>
      <Overview/>
      <div className="rx-grid rx-lower"><Channels summary/><Leaders product summary/></div>
      <Details/>
      <Customers summary/>
    </>}
    {page==='sales'&&<Sales/>}
    {(page==='products'||page==='stores')&&<>
      <Ranking product={page==='products'} full/>
      <Leaders product={page==='products'}/>
    </>}
    {page==='channels'&&<><div className="rx-grid rx-distribution"><Channels/></div></>}
    {page==='customers'&&<Customers/>}
  </div>
}
