function ModelExplanationComparison({ comparison }) {
  if (!comparison) {
    return null
  }
  return (
    <section className="model-comparison">
      <h3>Model explanation comparison</h3>
      {comparison.models?.map((item) => (
        <div className="comparison-row" key={item.actual_model}>
          <strong>{item.model_display_name}</strong>
          <span>{item.prediction}</span>
          <span>{item.explanation_method}</span>
          <span>
            {item.important_features
              ?.slice(0, 5)
              .map((feature) => feature.feature)
              .join(', ') || 'No features'}
          </span>
        </div>
      ))}
      <p>
        Common influential features: {' '}
        {comparison.common_influential_features?.join(', ') || 'none'}
      </p>
      <small>
        Raw contribution magnitudes are not compared across explanation methods.
      </small>
    </section>
  )
}

export default ModelExplanationComparison
