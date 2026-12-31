"""Model-specific explanations for the existing classical ML pipelines."""

from typing import Any

import numpy as np

from backend.errors import APIError


CLASS_NAMES = {0: "potentially_fake", 1: "potentially_real"}


def _pipeline_parts(pipeline):
    vectorizer = pipeline.steps[0][1]
    estimator = pipeline.steps[-1][1]
    return vectorizer, estimator


def _feature_rows(
    vectorizer,
    matrix,
    contributions: np.ndarray,
    target_class: int,
    top_features: int,
) -> list[dict[str, Any]]:
    row = matrix.tocsr()[0]
    rows = []
    for index, value, contribution in zip(
        row.indices,
        row.data,
        contributions,
        strict=True,
    ):
        if abs(float(contribution)) < 1e-12:
            continue
        rows.append(
            {
                "index": int(index),
                "feature_value": float(value),
                "contribution": float(contribution),
                "direction": (
                    "toward_target"
                    if contribution >= 0
                    else "toward_opposite"
                ),
                "target_class": CLASS_NAMES[target_class],
                "opposite_class": CLASS_NAMES[1 - target_class],
            }
        )
    rows = sorted(
        rows,
        key=lambda item: abs(item["contribution"]),
        reverse=True,
    )
    rows = rows[:top_features]
    unresolved = {item["index"] for item in rows}
    feature_names = {}
    for feature, index in vectorizer.vocabulary_.items():
        if index in unresolved:
            feature_names[index] = str(feature)
            unresolved.remove(index)
            if not unresolved:
                break
    for item in rows:
        item["feature"] = feature_names.pop(item.pop("index"))
    return rows


def explain_direct(
    pipeline,
    text: str,
    target_class: int,
    top_features: int = 15,
) -> dict[str, Any]:
    vectorizer, estimator = _pipeline_parts(pipeline)
    matrix = vectorizer.transform([text])
    classes = np.asarray(estimator.classes_)
    if target_class not in classes:
        raise APIError(400, "invalid_target_class", "Target class is unavailable.")
    target_index = int(np.where(classes == target_class)[0][0])

    if hasattr(estimator, "coef_"):
        coefficients = np.asarray(estimator.coef_)
        if coefficients.shape[0] == 1:
            coefficient = coefficients[0]
            intercept = float(np.asarray(estimator.intercept_)[0])
            if target_class == int(classes[1]):
                signed_coefficient = coefficient
                signed_intercept = intercept
            else:
                signed_coefficient = -coefficient
                signed_intercept = -intercept
        else:
            signed_coefficient = coefficients[target_index]
            signed_intercept = float(np.asarray(estimator.intercept_)[target_index])
        row = matrix.tocsr()[0]
        contributions = row.data * signed_coefficient[row.indices]
        baseline = signed_intercept
        score = baseline + float(contributions.sum())
        method = "linear_coefficient_contribution"
        reconstruction = {
            "score": score,
            "baseline": baseline,
            "feature_sum": float(contributions.sum()),
            "reconstructed": True,
        }
    elif hasattr(estimator, "feature_log_prob_"):
        feature_log_prob = np.asarray(estimator.feature_log_prob_)
        class_log_prior = np.asarray(estimator.class_log_prior_)
        opposite_index = 1 - target_index
        signed_coefficient = (
            feature_log_prob[target_index]
            - feature_log_prob[opposite_index]
        )
        row = matrix.tocsr()[0]
        contributions = row.data * signed_coefficient[row.indices]
        baseline = float(
            class_log_prior[target_index] - class_log_prior[opposite_index]
        )
        score = baseline + float(contributions.sum())
        method = "naive_bayes_log_probability_difference"
        reconstruction = {
            "score": score,
            "baseline": baseline,
            "feature_sum": float(contributions.sum()),
            "reconstructed": True,
        }
    else:
        raise APIError(
            503,
            "explanation_unavailable",
            "This classical estimator does not expose a supported direct explanation.",
        )

    features = _feature_rows(
        vectorizer,
        matrix,
        contributions,
        target_class,
        top_features,
    )
    return {
        "method": method,
        "target_class": CLASS_NAMES[target_class],
        "opposite_class": CLASS_NAMES[1 - target_class],
        "baseline": baseline,
        "score": score,
        "reconstruction": reconstruction,
        "features": features,
        "limitations": [
            "TF-IDF feature contributions describe learned model behavior.",
            "Repeated occurrences share a feature-level contribution.",
            "Feature contributions are not factual evidence.",
        ],
    }


def explain_calibrated_svm(
    pipeline,
    text: str,
    target_class: int,
    top_features: int = 15,
) -> dict[str, Any]:
    vectorizer, estimator = _pipeline_parts(pipeline)
    matrix = vectorizer.transform([text])
    calibrated = getattr(estimator, "calibrated_classifiers_", [])
    if not calibrated:
        raise APIError(
            503,
            "explanation_unavailable",
            "Calibrated SVM estimators are unavailable.",
        )
    coefficients = []
    intercepts = []
    for item in calibrated:
        inner = item.estimator
        if not hasattr(inner, "coef_"):
            continue
        coefficient = np.asarray(inner.coef_)
        if coefficient.shape[0] == 1:
            coefficients.append(coefficient[0])
            intercepts.append(float(np.asarray(inner.intercept_)[0]))
    if not coefficients:
        raise APIError(
            503,
            "explanation_unavailable",
            "The calibrated SVM has no accessible linear coefficients.",
        )
    coefficient_mean = np.mean(np.asarray(coefficients), axis=0)
    intercept_mean = float(np.mean(intercepts))
    if target_class == 0:
        coefficient_mean = -coefficient_mean
        intercept_mean = -intercept_mean
    row = matrix.tocsr()[0]
    contributions = row.data * coefficient_mean[row.indices]
    baseline = intercept_mean
    score = baseline + float(contributions.sum())
    features = _feature_rows(
        vectorizer,
        matrix,
        contributions,
        target_class,
        top_features,
    )
    return {
        "method": "calibrated_svm_mean_linear_coefficients",
        "target_class": CLASS_NAMES[target_class],
        "opposite_class": CLASS_NAMES[1 - target_class],
        "baseline": baseline,
        "score": score,
        "reconstruction": {
            "score": score,
            "baseline": baseline,
            "feature_sum": float(contributions.sum()),
            "reconstructed": True,
            "scale": "average underlying LinearSVC decision score",
        },
        "features": features,
        "limitations": [
            "This explains the average underlying LinearSVC decision score.",
            "Calibrated probabilities are not direct linear feature contributions.",
            "TF-IDF feature contributions are not factual evidence.",
        ],
    }


def explain_lime(
    pipeline,
    text: str,
    target_class: int,
    top_features: int = 15,
    samples: int = 100,
    seed: int = 42,
) -> dict[str, Any]:
    from sklearn.linear_model import Ridge
    from sklearn.metrics import r2_score

    words = text.split()
    if not words:
        raise APIError(400, "empty_text", "No text is available for explanation.")
    rng = np.random.default_rng(seed)
    sample_count = max(20, min(500, int(samples)))
    presence = np.ones((sample_count, len(words)), dtype=np.float64)
    perturbed = []
    distances = []
    for index in range(sample_count):
        mask = rng.random(len(words)) > (0.15 if index else 0.0)
        if not mask.any():
            mask[0] = True
        presence[index] = mask
        perturbed.append(" ".join(np.asarray(words)[mask].tolist()))
        distances.append(float(np.mean(~mask)))
    probabilities = pipeline.predict_proba(perturbed)
    classes = np.asarray(pipeline.classes_)
    target_index = int(np.where(classes == target_class)[0][0])
    target_probabilities = probabilities[:, target_index]
    weights = np.exp(-np.square(np.asarray(distances)) / 0.25)
    ridge = Ridge(alpha=1.0, fit_intercept=True)
    ridge.fit(presence, target_probabilities, sample_weight=weights)
    fitted = ridge.predict(presence)
    feature_rows = []
    for index, coefficient in enumerate(ridge.coef_):
        feature_rows.append(
            {
                "feature": words[index],
                "feature_value": 1.0,
                "contribution": float(coefficient),
                "direction": (
                    "toward_target"
                    if coefficient >= 0
                    else "toward_opposite"
                ),
                "target_class": CLASS_NAMES[target_class],
                "opposite_class": CLASS_NAMES[1 - target_class],
            }
        )
    feature_rows.sort(key=lambda item: abs(item["contribution"]), reverse=True)
    return {
        "method": "lime_lite_weighted_local_perturbation",
        "target_class": CLASS_NAMES[target_class],
        "opposite_class": CLASS_NAMES[1 - target_class],
        "baseline": float(ridge.intercept_),
        "score": float(ridge.intercept_ + ridge.coef_.sum()),
        "reconstruction": {
            "score": float(ridge.intercept_ + ridge.coef_.sum()),
            "baseline": float(ridge.intercept_),
            "feature_sum": float(ridge.coef_.sum()),
            "reconstructed": False,
        },
        "features": feature_rows[:top_features],
        "fidelity": {
            "r2": float(r2_score(target_probabilities, fitted)),
            "sample_count": sample_count,
            "seed": seed,
        },
        "limitations": [
            "This is an approximate local perturbation explanation.",
            "The local model does not establish factual truth.",
            "The result depends on the configured random seed and sample count.",
        ],
    }
