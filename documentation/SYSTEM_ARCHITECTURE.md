# FACTORA system architecture

```text
React frontend
  -> Flask REST API
     -> Unified verification service
        -> Classical ML pipelines
        -> DistilBERT tokenizer/model
        -> News API service
        -> Explainable AI service
        -> MongoDB verification repository
  <- Unified response
React results, evidence, explanations, and history
```

## Responsibilities

- React: routing, forms, loading/error states, themes, history UI.
- Flask: validation, CORS, health, API contracts, service orchestration.
- Unified verification: model selection, prediction, optional news retrieval,
  optional explanation, and optional history storage.
- Classical ML: saved TF-IDF pipelines and joblib inference.
- DistilBERT: local saved model/tokenizer and CPU/GPU inference.
- News API: query generation, retrieval, normalization, caching, and fallback.
- Explainable AI: direct coefficients, Naive Bayes scores, SVM coefficients,
  LIME-style approximation, and DistilBERT token occlusion.
- MongoDB: verification records, feedback, bookmarks, indexes, and statistics.

## Data flow

1. React validates and submits `/api/verify`.
2. Flask validates the request and calls `verify_news`.
3. The selected model produces probabilities and an actual model name.
4. News retrieval is optionally performed.
5. Explanation is optionally generated for the actual prediction model.
6. MongoDB optionally stores a privacy-limited record.
7. Flask returns legacy compatibility fields plus nested unified fields.
8. React renders the prediction, evidence, explanation, and history status.
