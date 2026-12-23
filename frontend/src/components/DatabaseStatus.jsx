function DatabaseStatus({ status }) {
  if (!status) {
    return null
  }
  return (
    <p className={status.available ? 'db-ok' : 'db-warning'}>
      Database: {status.available ? 'available' : 'unavailable'} ·{' '}
      {status.database_name}
    </p>
  )
}

export default DatabaseStatus
