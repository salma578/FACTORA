# Analytics Data Definitions

- Saved verifications: MongoDB `verifications` documents.
- Potentially fake/real: `prediction.classification`.
- Confidence: `prediction.confidence`, the maximum binary class probability.
- Actual model: `prediction.actual_model`.
- Processing time: `processing_time_ms`, milliseconds for the verification flow.
- News source references: articles stored in `news_verification.related_articles`.
- Explanations: documents with a stored `explanation` object.
- Feedback: MongoDB `feedback` category values.
- Offline metrics: saved JSON evaluation reports, never live confidence.

Headline privacy follows `STORE_ARTICLE_CONTENT`; complete article content is
not required for dashboard analytics.
