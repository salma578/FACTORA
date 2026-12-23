function LinguisticAnalysis({ analysis }) {
  if (!analysis) {
    return null
  }
  return (
    <section className="linguistic-analysis">
      <h3>Linguistic characteristics</h3>
      <dl>
        <dt>Words</dt><dd>{analysis.word_count}</dd>
        <dt>Sentences</dt><dd>{analysis.sentence_count}</dd>
        <dt>Average sentence length</dt>
        <dd>{analysis.average_sentence_length}</dd>
        <dt>Uppercase words</dt><dd>{analysis.uppercase_word_count}</dd>
        <dt>Exclamation marks</dt>
        <dd>{analysis.exclamation_mark_count}</dd>
        <dt>Question marks</dt><dd>{analysis.question_mark_count}</dd>
      </dl>
      <p>
        These are descriptive statistics, not evidence of misinformation.
      </p>
    </section>
  )
}

export default LinguisticAnalysis
