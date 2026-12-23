# Analytics Test Report

## Results

- 66 backend tests passed, 0 failed.
- 3 frontend tests passed, 0 failed.
- Frontend lint passed with no reported warnings.
- Frontend production build passed.
- Live MongoDB dashboard endpoint returned 10 saved verification records.
- Live model-performance endpoint returned all classical reports and DistilBERT
  held-out metrics.
- Browser `/analytics` loaded, displayed charts and recent activity, and opened
  through the React router.
- Custom date-range and confidence controls are included.
- Confusion matrices render from saved held-out test or validation reports.
- Processing-time and explanation summaries are available.
- Representative viewport verification passed at 1920px, 1440px, 1024px,
  768px and 375px with no horizontal page overflow.
- Live browser interactions verified period, model, classification, confidence,
  custom-range, reset and theme controls.
- Filtered CSV export returned HTTP 200 and contained the selected model,
  classification and trend data.
- MongoDB empty-database and database-failure scenarios passed structured tests.
