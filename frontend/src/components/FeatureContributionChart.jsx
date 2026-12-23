function FeatureContributionChart({ features = [] }) {
  const maximum = Math.max(
    1,
    ...features.map((feature) => Math.abs(feature.contribution || 0)),
  )

  return (
    <div className="feature-chart" aria-label="Feature contribution chart">
      {features.map((feature, index) => {
        const magnitude = Math.abs(feature.contribution || 0)
        const width = `${Math.max(2, (magnitude / maximum) * 100)}%`
        const direction = feature.contribution >= 0 ? 'target' : 'opposite'
        return (
          <div className="feature-row" key={`${feature.feature}-${index}`}>
            <span className="feature-name">{feature.feature}</span>
            <div className="bar-track">
              <span
                className={`bar ${direction}`}
                style={{ width }}
                title={`${feature.contribution.toFixed(6)} contribution`}
              />
            </div>
            <span className="feature-value">
              {feature.contribution.toFixed(6)}
            </span>
          </div>
        )
      })}
      <p className="chart-legend">
        Bars show signed model contribution magnitude. They are not fake-news
        percentages.
      </p>
    </div>
  )
}

export default FeatureContributionChart
