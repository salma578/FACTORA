function HistoryFilters({ filters, onChange }) {
  return (
    <div className="history-filters">
      <input
        aria-label="Search history"
        value={filters.query}
        onChange={(event) => onChange({ query: event.target.value })}
        placeholder="Search headline or verification ID"
      />
      <select
        aria-label="Prediction filter"
        value={filters.prediction}
        onChange={(event) => onChange({ prediction: event.target.value })}
      >
        <option value="">All predictions</option>
        <option value="potentially_fake">Potentially fake</option>
        <option value="potentially_real">Potentially real</option>
      </select>
      <select
        aria-label="Model filter"
        value={filters.model}
        onChange={(event) => onChange({ model: event.target.value })}
      >
        <option value="">All models</option>
        <option value="logistic_regression">Logistic Regression</option>
        <option value="multinomial_naive_bayes">Naive Bayes</option>
        <option value="linear_svm_calibrated">Calibrated Linear SVM</option>
        <option value="distilbert">DistilBERT</option>
      </select>
      <select
        aria-label="Sort history"
        value={filters.sort}
        onChange={(event) => onChange({ sort: event.target.value })}
      >
        <option value="newest">Newest</option>
        <option value="oldest">Oldest</option>
        <option value="confidence">Highest confidence</option>
      </select>
      <select
        aria-label="Bookmark filter"
        value={filters.bookmarked}
        onChange={(event) => onChange({ bookmarked: event.target.value })}
      >
        <option value="">All records</option>
        <option value="true">Bookmarked</option>
        <option value="false">Not bookmarked</option>
      </select>
      <label>
        From
        <input
          type="date"
          value={filters.date_from || ''}
          onChange={(event) => onChange({ date_from: event.target.value })}
        />
      </label>
      <label>
        To
        <input
          type="date"
          value={filters.date_to || ''}
          onChange={(event) => onChange({ date_to: event.target.value })}
        />
      </label>
    </div>
  )
}

export default HistoryFilters
