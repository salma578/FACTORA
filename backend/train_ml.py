"""Train, tune, evaluate, and persist FACTORA's classical ML models."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import joblib
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from scipy.sparse import load_npz
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    classification_report,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
)
from sklearn.model_selection import ParameterGrid, StratifiedKFold
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
RANDOM_SEED = 42
CLASS_NAMES = {0: "potentially_fake", 1: "potentially_real"}
MODEL_NAMES = {
    "logistic_regression": "Logistic Regression",
    "multinomial_naive_bayes": "Multinomial Naive Bayes",
    "linear_svm_calibrated": "Calibrated Linear SVM",
}


def _model_candidates() -> dict[str, list[dict[str, Any]]]:
    return {
        "logistic_regression": list(
            ParameterGrid(
                {
                    "C": [0.1, 1.0],
                    "solver": ["liblinear"],
                    "max_iter": [1000],
                }
            )
        ),
        "multinomial_naive_bayes": list(
            ParameterGrid({"alpha": [0.1, 1.0, 2.0]})
        ),
        "linear_svm_calibrated": list(
            ParameterGrid(
                {
                    "C": [0.1, 1.0],
                    "max_iter": [3000],
                }
            )
        ),
    }


def _make_estimator(model_key: str, params: dict[str, Any]):
    if model_key == "logistic_regression":
        return LogisticRegression(
            C=params["C"],
            solver=params["solver"],
            max_iter=params["max_iter"],
            random_state=RANDOM_SEED,
        )
    if model_key == "multinomial_naive_bayes":
        return MultinomialNB(alpha=params["alpha"])
    if model_key == "linear_svm_calibrated":
        return LinearSVC(
            C=params["C"],
            max_iter=params["max_iter"],
            random_state=RANDOM_SEED,
        )
    raise ValueError(f"Unknown model: {model_key}")


def _fit_candidate(
    model_key: str,
    params: dict[str, Any],
    X_train,
    y_train: np.ndarray,
):
    estimator = _make_estimator(model_key, params)
    if model_key != "linear_svm_calibrated":
        return estimator.fit(X_train, y_train)

    calibration_cv = StratifiedKFold(
        n_splits=3,
        shuffle=True,
        random_state=RANDOM_SEED,
    )
    calibrated = CalibratedClassifierCV(
        estimator=estimator,
        method="sigmoid",
        cv=calibration_cv,
        ensemble=True,
    )
    return calibrated.fit(X_train, y_train)


def _expected_calibration_error(
    y_true: np.ndarray,
    probabilities: np.ndarray,
    number_of_bins: int = 10,
) -> float:
    confidence = np.max(probabilities, axis=1)
    predicted = np.argmax(probabilities, axis=1)
    correct = predicted == y_true
    bin_edges = np.linspace(0.0, 1.0, number_of_bins + 1)
    error = 0.0
    for bin_index in range(number_of_bins):
        if bin_index == number_of_bins - 1:
            in_bin = (confidence >= bin_edges[bin_index]) & (
                confidence <= bin_edges[bin_index + 1]
            )
        else:
            in_bin = (confidence >= bin_edges[bin_index]) & (
                confidence < bin_edges[bin_index + 1]
            )
        if in_bin.any():
            error += float(in_bin.mean()) * abs(
                float(correct[in_bin].mean()) - float(confidence[in_bin].mean())
            )
    return error


def _evaluate(
    estimator,
    X,
    y_true: np.ndarray,
    include_report: bool = True,
) -> dict[str, Any]:
    predictions = estimator.predict(X)
    probabilities = estimator.predict_proba(X)
    metrics: dict[str, Any] = {
        "accuracy": float(accuracy_score(y_true, predictions)),
        "precision_real": float(
            precision_score(y_true, predictions, pos_label=1, zero_division=0)
        ),
        "recall_real": float(
            recall_score(y_true, predictions, pos_label=1, zero_division=0)
        ),
        "f1_real": float(f1_score(y_true, predictions, pos_label=1, zero_division=0)),
        "precision_macro": float(
            precision_score(y_true, predictions, average="macro", zero_division=0)
        ),
        "recall_macro": float(
            recall_score(y_true, predictions, average="macro", zero_division=0)
        ),
        "f1_macro": float(
            f1_score(y_true, predictions, average="macro", zero_division=0)
        ),
        "confusion_matrix": confusion_matrix(y_true, predictions, labels=[0, 1]).tolist(),
        "calibration": {
            "brier_score": float(brier_score_loss(y_true, probabilities[:, 1])),
            "log_loss": float(log_loss(y_true, probabilities, labels=[0, 1])),
            "expected_calibration_error": _expected_calibration_error(
                y_true, probabilities
            ),
        },
    }
    if include_report:
        metrics["classification_report"] = classification_report(
            y_true,
            predictions,
            labels=[0, 1],
            target_names=[CLASS_NAMES[0], CLASS_NAMES[1]],
            output_dict=True,
            zero_division=0,
        )
    return metrics


def _plot_validation_comparison(
    validation_metrics: dict[str, dict[str, Any]],
    output_dir: Path,
) -> None:
    model_keys = list(validation_metrics)
    labels = [MODEL_NAMES[key] for key in model_keys]
    metrics_to_plot = (
        ("accuracy", "Accuracy"),
        ("precision_macro", "Macro precision"),
        ("recall_macro", "Macro recall"),
        ("f1_macro", "Macro F1"),
    )
    x = np.arange(len(labels))
    width = 0.19
    figure, axis = plt.subplots(figsize=(11, 6))
    for index, (key, title) in enumerate(metrics_to_plot):
        values = [validation_metrics[model][key] for model in model_keys]
        axis.bar(x + (index - 1.5) * width, values, width, label=title)
    axis.set_xticks(x, labels)
    axis.set_ylim(0, 1)
    axis.set_ylabel("Validation score")
    axis.set_title("Validation model comparison")
    axis.legend()
    axis.grid(axis="y", alpha=0.25)
    figure.tight_layout()
    figure.savefig(output_dir / "validation_model_comparison.png", dpi=160)
    plt.close(figure)


def _plot_confusion_matrices(
    validation_metrics: dict[str, dict[str, Any]],
    output_dir: Path,
) -> None:
    model_keys = list(validation_metrics)
    figure, axes = plt.subplots(1, len(model_keys), figsize=(15, 4.8))
    for axis, key in zip(axes, model_keys):
        matrix = np.asarray(validation_metrics[key]["confusion_matrix"])
        image = axis.imshow(matrix, cmap="Blues")
        axis.set_title(MODEL_NAMES[key])
        axis.set_xlabel("Predicted")
        axis.set_ylabel("Actual")
        axis.set_xticks([0, 1], ["Fake", "Real"])
        axis.set_yticks([0, 1], ["Fake", "Real"])
        midpoint = matrix.max() / 2 if matrix.size else 0
        for row in range(2):
            for column in range(2):
                axis.text(
                    column,
                    row,
                    str(matrix[row, column]),
                    ha="center",
                    va="center",
                    color="white" if matrix[row, column] > midpoint else "black",
                )
    figure.colorbar(
        image,
        ax=axes,
        shrink=0.8,
        label="Article count",
        location="right",
        pad=0.04,
    )
    figure.suptitle("Validation confusion matrices")
    figure.subplots_adjust(right=0.88, wspace=0.35, top=0.82)
    figure.savefig(output_dir / "validation_confusion_matrices.png", dpi=160)
    plt.close(figure)


def _plot_calibration(
    validation_estimators: dict[str, Any],
    X_validation,
    y_validation: np.ndarray,
    output_dir: Path,
) -> None:
    figure, axis = plt.subplots(figsize=(8, 7))
    for key, estimator in validation_estimators.items():
        probabilities = estimator.predict_proba(X_validation)[:, 1]
        observed, predicted = calibration_curve(
            y_validation,
            probabilities,
            n_bins=10,
            strategy="uniform",
        )
        axis.plot(
            predicted,
            observed,
            marker="o",
            label=MODEL_NAMES[key],
        )
    axis.plot([0, 1], [0, 1], linestyle="--", color="black", label="Perfect calibration")
    axis.set(
        xlabel="Mean predicted probability (real)",
        ylabel="Fraction actually real",
        title="Validation probability calibration",
        xlim=(0, 1),
        ylim=(0, 1),
    )
    axis.grid(alpha=0.25)
    axis.legend()
    figure.tight_layout()
    figure.savefig(output_dir / "validation_calibration.png", dpi=160)
    plt.close(figure)


def run_training(
    processed_dir: Path = PROJECT_ROOT / "data" / "processed",
    model_dir: Path = PROJECT_ROOT / "models",
) -> dict[str, Any]:
    processed_dir = Path(processed_dir).resolve()
    model_dir = Path(model_dir).resolve()
    model_dir.mkdir(parents=True, exist_ok=True)

    required = (
        "train.csv",
        "validation.csv",
        "test.csv",
        "X_train_tfidf.npz",
        "X_validation_tfidf.npz",
        "X_test_tfidf.npz",
        "tfidf_pipeline.joblib",
    )
    missing = [name for name in required if not (processed_dir / name).is_file()]
    if missing:
        raise FileNotFoundError(
            f"Missing Phase 3 artifacts in {processed_dir}: {', '.join(missing)}"
        )

    import pandas as pd

    train_frame = pd.read_csv(processed_dir / "train.csv")
    validation_frame = pd.read_csv(processed_dir / "validation.csv")
    test_frame = pd.read_csv(processed_dir / "test.csv")
    X_train = load_npz(processed_dir / "X_train_tfidf.npz").tocsr()
    X_validation = load_npz(processed_dir / "X_validation_tfidf.npz").tocsr()
    X_test = load_npz(processed_dir / "X_test_tfidf.npz").tocsr()
    y_train = train_frame["label"].to_numpy(dtype=np.int8)
    y_validation = validation_frame["label"].to_numpy(dtype=np.int8)
    y_test = test_frame["label"].to_numpy(dtype=np.int8)

    for split_name, frame, matrix, labels in (
        ("train", train_frame, X_train, y_train),
        ("validation", validation_frame, X_validation, y_validation),
        ("test", test_frame, X_test, y_test),
    ):
        if len(frame) != matrix.shape[0] or len(frame) != len(labels):
            raise ValueError(f"{split_name} data and TF-IDF rows do not align.")
        if not set(np.unique(labels)).issubset({0, 1}) or len(np.unique(labels)) != 2:
            raise ValueError(f"{split_name} must contain both labels 0 and 1.")

    groups = {
        name: set(frame["group_id"])
        for name, frame in (
            ("train", train_frame),
            ("validation", validation_frame),
            ("test", test_frame),
        )
    }
    if (
        groups["train"] & groups["validation"]
        or groups["train"] & groups["test"]
        or groups["validation"] & groups["test"]
    ):
        raise ValueError("Phase 3 group IDs overlap across splits.")

    preprocessing_summary_path = processed_dir / "preprocessing_summary.json"
    preprocessing_summary = json.loads(
        preprocessing_summary_path.read_text(encoding="utf-8")
    )
    if preprocessing_summary.get("tfidf", {}).get("fitted_on") != "train split only":
        raise ValueError("TF-IDF pipeline is not documented as train-only fitted.")

    candidate_results: dict[str, list[dict[str, Any]]] = {}
    selected_estimators: dict[str, Any] = {}
    train_metrics: dict[str, dict[str, Any]] = {}
    validation_metrics: dict[str, dict[str, Any]] = {}
    selected_params: dict[str, dict[str, Any]] = {}
    tuning_candidates = _model_candidates()
    for model_key, candidates in tuning_candidates.items():
        results = []
        fitted_candidates = []
        for params in candidates:
            estimator = _fit_candidate(model_key, params, X_train, y_train)
            metrics = _evaluate(estimator, X_validation, y_validation)
            results.append(
                {
                    "params": params,
                    "validation_metrics": metrics,
                }
            )
            fitted_candidates.append(estimator)
        candidate_results[model_key] = results
        best_index = max(
            range(len(results)),
            key=lambda index: (
                results[index]["validation_metrics"]["f1_macro"],
                results[index]["validation_metrics"]["accuracy"],
            ),
        )
        best = results[best_index]
        selected_params[model_key] = best["params"]
        selected_estimators[model_key] = fitted_candidates[best_index]
        validation_metrics[model_key] = best["validation_metrics"]
        train_metrics[model_key] = _evaluate(
            fitted_candidates[best_index], X_train, y_train
        )

    selected_model = max(
        validation_metrics,
        key=lambda key: (
            validation_metrics[key]["f1_macro"],
            validation_metrics[key]["accuracy"],
        ),
    )
    test_metrics = _evaluate(
        selected_estimators[selected_model],
        X_test,
        y_test,
    )

    # Each persisted sklearn Pipeline owns the train-fitted TF-IDF transform,
    # ensuring the predictor can accept raw headline/body text reproducibly.
    fitted_tfidf = joblib.load(processed_dir / "tfidf_pipeline.joblib").named_steps[
        "tfidf"
    ]
    for model_key, estimator in selected_estimators.items():
        inference_pipeline = Pipeline(
            [
                ("tfidf", fitted_tfidf),
                ("classifier", estimator),
            ]
        )
        joblib.dump(
            inference_pipeline,
            model_dir / f"{model_key}.joblib",
            compress=3,
        )

    _plot_validation_comparison(validation_metrics, model_dir)
    _plot_confusion_matrices(validation_metrics, model_dir)
    _plot_calibration(
        selected_estimators,
        X_validation,
        y_validation,
        model_dir,
    )

    metrics_report: dict[str, Any] = {
        "selection_rule": (
            "Highest validation macro F1; validation accuracy breaks ties. "
            "Test data was not used for model selection or hyperparameter tuning."
        ),
        "class_labels": {"0": CLASS_NAMES[0], "1": CLASS_NAMES[1]},
        "split_sizes": {
            "train": int(len(y_train)),
            "validation": int(len(y_validation)),
            "test": int(len(y_test)),
        },
        "tuning": {
            "hyperparameters_selected_using": "validation split",
            "test_used_for_tuning": False,
            "candidate_validation_metrics": candidate_results,
            "selected_parameters": selected_params,
            "svm_probability_calibration": {
                "method": "sigmoid (Platt scaling)",
                "folds": 3,
                "fit_data": "training split only",
            },
        },
        "validation_metrics": validation_metrics,
        "training_metrics_for_overfit_check": train_metrics,
        "overfit_check": {
            model_key: {
                "train_minus_validation_macro_f1": float(
                    train_metrics[model_key]["f1_macro"]
                    - validation_metrics[model_key]["f1_macro"]
                ),
                "interpretation": (
                    "In-sample training and validation gap; a positive gap indicates "
                    "training performance exceeds validation performance."
                ),
            }
            for model_key in validation_metrics
        },
        "selected_model": selected_model,
        "selected_model_display_name": MODEL_NAMES[selected_model],
        "held_out_test_metrics": {
            "evaluated_model": selected_model,
            "metrics": test_metrics,
        },
        "test_evaluation_policy": (
            "Only the validation-selected model was evaluated on the held-out test split."
        ),
        "artifacts": {
            "models": [
                f"{model_key}.joblib" for model_key in selected_estimators
            ],
            "validation_model_comparison": "validation_model_comparison.png",
            "validation_confusion_matrices": "validation_confusion_matrices.png",
            "validation_calibration": "validation_calibration.png",
            "metrics": "ml_metrics.json",
        },
    }
    (model_dir / "ml_metrics.json").write_text(
        json.dumps(metrics_report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(json.dumps(metrics_report, indent=2))
    print(f"\nModels, charts, and measured metrics saved to: {model_dir}")
    return metrics_report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Tune and evaluate FACTORA classical ML models."
    )
    parser.add_argument(
        "--processed-dir",
        type=Path,
        default=PROJECT_ROOT / "data" / "processed",
    )
    parser.add_argument(
        "--model-dir",
        type=Path,
        default=PROJECT_ROOT / "models",
    )
    args = parser.parse_args()
    try:
        run_training(args.processed_dir, args.model_dir)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as error:
        print(f"ML training failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
