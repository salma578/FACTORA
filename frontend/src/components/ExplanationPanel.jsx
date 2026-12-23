import FeatureContributionChart from './FeatureContributionChart'
import HighlightedArticle from './HighlightedArticle'

function ExplanationPanel({ explanation }) {
  if (!explanation) {
    return null
  }
  return (
    <section className="explanation-panel">
      <h2>Prediction explanation</h2>
      <p>{explanation.explanation_summary}</p>
      <div className="explanation-meta">
        <span>Method: {explanation.explanation_method}</span>
        <span>Model: {explanation.model_display_name}</span>
        <span>Target: {explanation.explanation_target_class}</span>
      </div>
      <h3>Important features</h3>
      <FeatureContributionChart features={explanation.important_features} />
      <h3>Highlighted analyzed text</h3>
      <HighlightedArticle
        text={explanation.analyzed_text || ''}
        spans={explanation.highlighted_text_spans}
      />
      <div className="highlight-legend">
        <span className="target-highlight">Target-class contribution</span>
        <span className="opposite-highlight">Opposite-class contribution</span>
      </div>
      <h3>Explanation limitations</h3>
      <ul>
        {explanation.limitations?.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </section>
  )
}

export default ExplanationPanel
