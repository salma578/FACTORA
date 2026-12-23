function HighlightedArticle({ text, spans = [] }) {
  const sorted = [...spans].sort((a, b) => a.start - b.start)
  const parts = []
  let cursor = 0

  sorted.forEach((span, index) => {
    if (span.start < cursor || span.end > text.length) {
      return
    }
    if (span.start > cursor) {
      parts.push(text.slice(cursor, span.start))
    }
    parts.push(
      <mark
        key={`${span.start}-${span.end}-${index}`}
        className={span.contribution >= 0 ? 'target-highlight' : 'opposite-highlight'}
        title={`${span.feature}: ${span.contribution.toFixed(6)}`}
      >
        {text.slice(span.start, span.end)}
      </mark>,
    )
    cursor = span.end
  })
  if (cursor < text.length) {
    parts.push(text.slice(cursor))
  }

  return (
    <div className="highlighted-text" aria-label="Highlighted analyzed text">
      {parts}
    </div>
  )
}

export default HighlightedArticle
