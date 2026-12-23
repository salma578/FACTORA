import { useState } from 'react'
import { submitFeedback } from '../services/historyApi'

function FeedbackForm({ verificationId, onSaved }) {
  const [category, setCategory] = useState('helpful')
  const [comment, setComment] = useState('')
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    setError('')
    try {
      await submitFeedback(verificationId, category, comment)
      onSaved?.()
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  return (
    <form className="feedback-form" onSubmit={submit}>
      <label htmlFor="feedback-category">Feedback category</label>
      <select
        id="feedback-category"
        value={category}
        onChange={(event) => setCategory(event.target.value)}
      >
        <option value="helpful">Helpful</option>
        <option value="not_helpful">Not helpful</option>
        <option value="incorrect_prediction">Incorrect prediction</option>
        <option value="insufficient_evidence">Insufficient evidence</option>
      </select>
      <textarea
        value={comment}
        onChange={(event) => setComment(event.target.value)}
        maxLength="1000"
        placeholder="Optional comment"
      />
      {error && <p className="error">{error}</p>}
      <button type="submit">Submit feedback</button>
    </form>
  )
}

export default FeedbackForm
