function AboutPage() {
  return (
    <div className="about-page">
      <header className="page-heading">
        <span className="eyebrow">About FACTORA</span>
        <h1>AI-assisted news investigation</h1>
        <p>
          FACTORA combines machine learning, deep learning, live news retrieval,
          explainability and verification history for informed review.
        </p>
      </header>
      <section className="about-grid">
        <article>
          <h2>Problem statement</h2>
          <p>News claims spread rapidly, while independent evidence is difficult to review quickly.</p>
        </article>
        <article>
          <h2>Project objective</h2>
          <p>Provide a transparent, evidence-aware interface for AI-assisted news analysis.</p>
        </article>
        <article>
          <h2>Current limitations</h2>
          <p>AI confidence is not factual certainty, and News API results may be delayed or truncated.</p>
        </article>
      </section>
      <section className="architecture-diagram">
        <h2>System architecture</h2>
        <div className="architecture-flow">
          <span>React frontend</span>
          <span>Flask REST API</span>
          <span>AI models</span>
          <span>News API</span>
          <span>MongoDB</span>
        </div>
      </section>
      <section>
        <h2>Technology stack</h2>
        <p>React, Vite, Flask, PyMongo, MongoDB, scikit-learn, PyTorch, Transformers and News API.</p>
      </section>
    </div>
  )
}

export default AboutPage
