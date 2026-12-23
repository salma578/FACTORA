# FACTORA Analytics API

All endpoints are under `/api/analytics`.

| Endpoint | Purpose |
|---|---|
| `/overview` | Saved verification totals and classifications |
| `/trends` | Verification trends |
| `/classifications` | Classification counts |
| `/model-usage` | Actual model usage and timing |
| `/model-performance` | Saved Phase 4/Phase 5 report metrics |
| `/confidence` | Confidence distribution and range |
| `/news-sources` | Stored News API source references |
| `/processing-time` | Recorded processing duration summaries |
| `/explanations` | Stored explanation counts and methods |
| `/feedback` | Stored feedback categories |
| `/system-status` | Local service status |
| `/dashboard` | Combined dashboard payload |
| `/export` | Filtered CSV download |

Supported query parameters: `range=today|7d|30d|90d|all`,
`from=ISO-8601`, `to=ISO-8601`, `model`, `classification`,
`bookmarked=true|false`, `confidence_min`, `confidence_max`, and
`interval=daily|weekly|monthly`.

Invalid parameters return structured 400 responses. MongoDB failures return
structured 503 responses.
