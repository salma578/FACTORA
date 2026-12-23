import { Link } from 'react-router-dom'

function Logo({ compact = false }) {
  return (
    <Link className="brand" to="/" aria-label="FACTORA home">
      <svg viewBox="0 0 40 40" aria-hidden="true">
        <path d="M20 2 34 8v10c0 9.2-5.5 17-14 20C11.5 35 6 27.2 6 18V8z" />
        <path d="m12.5 20 5 5 10-11" />
      </svg>
      {!compact && (
        <span>
          <strong>FACTORA</strong>
          <small>Verify Before You Believe.</small>
        </span>
      )}
    </Link>
  )
}

export default Logo
