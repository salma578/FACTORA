# FACTORA Phase 15 Test Report

## Automated results

- Backend: 81 tests passed.
- Frontend: 4 tests passed.
- Frontend lint: passed.
- Frontend production build: passed.
- Python dependency audit: no known vulnerabilities.
- Frontend production dependency audit: zero vulnerabilities.

## Live integration results

- Live backend health: HTTP 200.
- MongoDB: connected.
- News API latest endpoint: HTTP 200 and one actual article.
- Classical ML: three pipelines produced valid probabilities.
- DistilBERT: Transformers 5.10.0 loaded the actual checkpoint and returned a
  valid prediction.
- History: browser verification saved and removed a temporary record.
- Bookmarks: browser bookmark and remove workflow passed.
- Analytics: browser page loaded actual statistics and charts.
- PDF: report options and PDF controls were available.
- Responsive verification: 375, 768, 1024 and 1440 px had no horizontal
  overflow.
