import { Link } from 'react-router-dom'

export function Brand() {
  return <Link className="rx-brand" to="/" aria-label="RetailX home">
    <img src="/favicon.svg" width="28" height="28" alt="" />RetailX
  </Link>
}
