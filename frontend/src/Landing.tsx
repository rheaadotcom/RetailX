import { ArrowRight, ArrowUpRight, ChartSpline, CreditCard, Package, Store, Users } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Brand } from './Brand'
import { Preview } from './Analytics'
import { Architecture } from './Platform'
import './landing.css'

const modules = [
  [ChartSpline, 'Sales', 'Compare gross and net revenue and track discounts.', '/sales'],
  [Package, 'Products', 'Rank products by revenue, transactions and volume.', '/products'],
  [Users, 'Customers', 'Explore purchase frequency, value and recent activity.', '/customers'],
  [Store, 'Stores', 'Compare each store’s contribution to total sales.', '/stores'],
  [CreditCard, 'Channels & payments', 'See where customers shop and how they pay.', '/channels'],
] as const

export function Landing() {
  return <div className="rx-home">
    <header><Brand/><nav>
      <a href="#preview">Overview</a><a href="#modules">Analytics</a><a href="#architecture">Data pipeline</a>
    </nav><Link className="rx-launch" to="/dashboard">Launch Dashboard <ArrowUpRight size={17}/></Link></header>
    <div className="rx-hero">
      <h1>Turn Retail Data Into<br/><span>Powerful Business Decisions.</span></h1>
      <p>Track revenue, compare stores and understand customer behavior with a single view of retail performance.</p>
      <Link className="rx-launch" to="/dashboard">Launch Dashboard <ArrowRight size={18}/></Link>
    </div>
    <div id="preview" className="rx-preview">
      <div className="rx-preview-title">Executive overview <Link to="/dashboard">Open dashboard <ArrowUpRight size={16}/></Link></div>
      <Preview/>
    </div>
    <div id="modules" className="rx-capabilities">
      <div><small>Business intelligence</small><h2>What drives your revenue?</h2></div>
      <div>{modules.map(([Icon,label,detail,path]) => <Link to={path} key={path}>
        <Icon/><div><strong>{label}</strong><p>{detail}</p></div><ArrowUpRight size={18}/>
      </Link>)}</div>
    </div>
    <div id="architecture" className="rx-tech">
      <small>Data architecture</small><h2>From source files to sales reports</h2>
      <p>Explore the pipeline and inspect the saved quality checks and reconciliation results at each stage.</p>
      <Architecture/>
      <div className="rx-links">
        <Link to="/pipeline">Oracle warehouse <ArrowUpRight size={17}/></Link>
        <Link to="/cloud">AWS S3, Parquet &amp; Athena <ArrowUpRight size={17}/></Link>
      </div>
    </div>
    <footer><Brand/><span>© {new Date().getFullYear()} RetailX</span><Link to="/dashboard">Dashboard <ArrowUpRight size={16}/></Link></footer>
  </div>
}
