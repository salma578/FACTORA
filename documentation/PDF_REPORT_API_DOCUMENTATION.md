# FACTORA PDF Report API

## GET /api/reports/status

Returns PDF generator availability.

## POST /api/reports/generate

Generate an individual or detailed report from a temporary verification snapshot
or a saved verification ID.

```json
{
  "snapshot_id": "server-issued-snapshot-id",
  "verification_id": null,
  "report_type": "detailed",
  "options": {
    "include_article": true,
    "include_prediction": true,
    "include_confidence_chart": true,
    "include_model_info": true,
    "include_model_metrics": true,
    "include_news_evidence": true,
    "include_explanation": true,
    "include_metadata": true
  }
}
```

## GET /api/reports/verification/<verification_id>

Downloads a report using the original saved MongoDB record.

## POST /api/reports/analytics

Downloads an analytics summary PDF for selected dashboard filters.

Successful responses use `Content-Type: application/pdf` and
`Content-Disposition: attachment`.
