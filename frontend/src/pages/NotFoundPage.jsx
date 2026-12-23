import { Link } from 'react-router-dom'

function NotFoundPage() {
  return (
    <div className="not-found">
      <h1>404</h1>
      <p>The requested FACTORA page does not exist.</p>
      <Link to="/">Return to home</Link>
    </div>
  )
}

export default NotFoundPage
