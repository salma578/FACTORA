# Phase 14: System Testing

Phase 14 verified the complete local FACTORA application without retraining
models or changing normal user history.

## Final results

- Backend: 78 tests passed.
- Frontend: 4 tests passed.
- Frontend lint: passed.
- Frontend production build: passed.
- Live News API: limited retrieval returned one article and HTTP 200.
- MongoDB: ping and application integration available.
- Classical ML: all pipelines and the TF-IDF pipeline available.
- DistilBERT: local checkpoint loaded and CPU inference passed.
- Explainable AI: direct and occlusion paths covered by existing tests.
- Analytics: live dashboard and PDF/CSV export passed.
- PDF: individual, analytics, saved, privacy and DistilBERT reports passed.
- Responsive widths: 320, 375, 425, 768, 1024, 1440 and 1920 px passed.
