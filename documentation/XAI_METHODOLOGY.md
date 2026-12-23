# FACTORA Explainable AI methodology

## Scope

FACTORA explanations describe model behavior. They do not establish factual
truth, publisher credibility, or whether a news claim is true or false.

## Classical ML models

### Logistic Regression

The existing TF-IDF vectorizer and trained `LogisticRegression` coefficients
are used. For binary classification, the target-class decision score is
reconstructed as:

```text
baseline intercept + sum(TF-IDF value * signed coefficient)
```

Positive values contribute toward the target class and negative values toward
the opposite class. The reconstruction is verified in tests.

### Multinomial Naive Bayes

The explanation uses class log priors and feature log probabilities. A feature
contribution is:

```text
TF-IDF value * (target-class feature log probability
                 - opposite-class feature log probability)
```

The baseline is the target-vs-opposite class log-prior difference. This
method is model-specific and does not treat feature frequencies as factual
evidence.

### Calibrated Linear SVM

The existing `CalibratedClassifierCV` contains three fitted `LinearSVC`
estimators. FACTORA averages their linear coefficients and intercepts to
explain the underlying decision score. The calibrated probabilities are not
treated as direct linear feature contributions.

## Lightweight LIME-style explanation

For supported ML models, a reproducible local perturbation method:

- Splits text into words.
- Generates random word-presence perturbations.
- Calls the actual fitted pipeline to obtain probabilities.
- Fits a weighted Ridge local model.
- Reports local feature coefficients and R-squared fidelity.

The default seed is 42 and the default sample count is 100. The method is
approximate and is clearly labeled `lime_lite_weighted_local_perturbation`.

## DistilBERT token occlusion

The existing fine-tuned DistilBERT model and tokenizer are loaded locally.
For each non-special token in the analyzed WordPiece sequence:

1. Replace the token with the tokenizer mask token.
2. Run a forward pass.
3. Calculate baseline target-class probability minus occluded probability.

Positive attribution means removal decreased target-class probability.
Negative attribution means removal increased target-class probability.
WordPiece subwords are merged into character spans. Special tokens are excluded.
The configured 256 WordPiece limit is preserved.

Token occlusion is approximate. It does not use attention weights and does not
prove factual truth.

## SHAP

SHAP is not implemented in this Phase 8 configuration. Generic SHAP explainers
are not practical for the local DistilBERT setup, and ordinary coefficients
must not be labeled as SHAP values. The API explicitly rejects `shap`.

## Highlighting

Feature spans are returned as character offsets. The frontend renders them
with React text nodes and never injects unsafe HTML.

- Blue: contribution toward the target class.
- Orange: contribution toward the opposite class.
- Intensity is not a probability or factual certainty.

TF-IDF repeated occurrences share a feature-level contribution.

## Linguistic analysis

The linguistic endpoint reports actual descriptive counts:

- Word count
- Sentence count
- Average sentence length
- Uppercase word count
- Exclamation mark count
- Question mark count
- Repeated word frequency
- Headline/article lengths

These values are not model attribution and do not classify misinformation.

## Limitations

- Explanations describe learned patterns, not factual evidence.
- Approximate methods depend on random seed and configuration.
- Truncated text is the only text analyzed by DistilBERT.
- Raw contribution magnitudes are not comparable across methods.
- A model may have several plausible explanations.
