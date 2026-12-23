# FACTORA Phase 8 Explainable AI report

## Status

Phase 8 is complete.

## Implemented

- Direct Logistic Regression coefficient explanations.
- Direct Multinomial Naive Bayes log-probability explanations.
- Average underlying LinearSVC explanations for Calibrated Linear SVM.
- Actual DistilBERT token-occlusion attribution.
- Lightweight reproducible LIME-style local perturbation.
- Safe character-offset highlighting.
- Human-readable explanation summaries.
- Descriptive linguistic analysis.
- Explanation status, explanation, comparison, and text-analysis APIs.
- Optional explanation inside `/api/verify`.
- React explanation panel, feature chart, highlighted text, linguistic analysis,
  and model comparison components.
- Configurable feature count, LIME sample count, and occlusion batch size.

## Actual verification

The full project test suite passed:

```text
Ran 46 tests
OK
```

The explainability test suite included:

- Actual Logistic Regression score reconstruction.
- Actual Naive Bayes feature contributions.
- Actual Calibrated Linear SVM coefficients.
- Actual DistilBERT token occlusion.
- Reproducible LIME-style fidelity.
- Repeated-word highlighting.
- Explanation APIs.
- Optional verification explanation.

The React frontend build and lint passed.

An actual `/api/verify` request with `include_explanation=true` returned:

- `evidence_status: related_coverage_only`
- `explanation_method: linear_coefficient_contribution`
- 15 important features

An actual short DistilBERT occlusion request returned:

- `prediction: potentially_real`
- `explanation_method: token_occlusion`
- 11 analyzed tokens
- 5 returned features

A separate actual long-input request confirmed truncation:

- 606 full WordPieces
- 254 analyzed non-special tokens
- `input_truncated: true`
- 39.9 seconds processing time on the local CPU

## Unsupported optional method

SHAP is not implemented. Generic SHAP explainers are not practical for this
local DistilBERT configuration, and ordinary coefficients are not labeled as
SHAP values. The API returns a clear unsupported-method error.

## Limitations

- Explanations describe model behavior, not factual truth.
- Token occlusion is approximate and CPU-intensive.
- LIME-style explanations are local approximations.
- DistilBERT input is truncated to 256 WordPieces.
- Raw feature magnitudes are not compared across methods.
- News API evidence and AI explanations remain separate.
