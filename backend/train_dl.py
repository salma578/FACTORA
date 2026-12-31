"""Fine-tune DistilBERT on the shared leakage-controlled FACTORA splits."""

import argparse
import csv
import hashlib
import json
import math
import os
import random
import sys
import time
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    roc_auc_score,
    roc_curve,
    precision_score,
    recall_score,
)
from sklearn.metrics import brier_score_loss, log_loss


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RANDOM_SEED = 42
DEFAULT_MODEL_NAME = "distilbert/distilbert-base-uncased"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from backend.model_constants import CLASS_NAMES


REQUIRED_SPLIT_COLUMNS = {"bert_text", "label", "group_id"}
MAX_INPUT_LENGTH_DEFAULT = 256


def _read_split(path: Path, split_name: str) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"{split_name} split not found: {path}")
    frame = pd.read_csv(path, encoding="utf-8-sig", low_memory=False)
    missing_columns = REQUIRED_SPLIT_COLUMNS - set(frame.columns)
    if missing_columns:
        raise ValueError(
            f"{split_name} split is missing required columns: "
            f"{', '.join(sorted(missing_columns))}"
        )
    frame = frame.loc[:, ["bert_text", "label", "group_id"]].copy()
    frame["bert_text"] = frame["bert_text"].fillna("").astype(str).str.strip()
    frame["label"] = pd.to_numeric(frame["label"], errors="raise").astype("int64")
    frame["group_id"] = frame["group_id"].fillna("").astype(str)
    frame = frame.loc[frame["bert_text"].ne("")].reset_index(drop=True)
    if frame.empty:
        raise ValueError(f"{split_name} split has no usable text.")
    if set(frame["label"].unique()) != {0, 1}:
        raise ValueError(f"{split_name} split must contain labels 0 and 1.")
    if frame["group_id"].eq("").any():
        raise ValueError(f"{split_name} split contains empty group IDs.")
    return frame


def load_and_validate_splits(
    processed_dir: Path,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    splits = {
        name: _read_split(processed_dir / f"{name}.csv", name)
        for name in ("train", "validation", "test")
    }
    group_sets = {name: set(frame["group_id"]) for name, frame in splits.items()}
    if (
        group_sets["train"] & group_sets["validation"]
        or group_sets["train"] & group_sets["test"]
        or group_sets["validation"] & group_sets["test"]
    ):
        raise ValueError("Phase 3 group IDs overlap across splits.")
    return splits["train"], splits["validation"], splits["test"]


def _expected_calibration_error(y_true: np.ndarray, probabilities: np.ndarray) -> float:
    confidence = probabilities.max(axis=1)
    correct = probabilities.argmax(axis=1) == y_true
    boundaries = np.linspace(0.0, 1.0, 11)
    error = 0.0
    for lower, upper in zip(boundaries[:-1], boundaries[1:]):
        in_bin = (confidence >= lower) & (
            confidence <= upper if upper == 1.0 else confidence < upper
        )
        if in_bin.any():
            error += float(in_bin.mean()) * abs(
                float(correct[in_bin].mean()) - float(confidence[in_bin].mean())
            )
    return error


def _metrics(
    y_true: list[int] | np.ndarray,
    y_pred: list[int],
    probabilities: list[list[float]],
) -> dict[str, Any]:
    y_true_array = np.asarray(y_true, dtype=np.int64)
    y_pred_array = np.asarray(y_pred, dtype=np.int64)
    probability_array = np.asarray(probabilities, dtype=np.float64)
    if probability_array.ndim != 2 or probability_array.shape[1] != 2:
        raise ValueError("Expected a two-column probability array for labels 0 and 1.")
    real_probabilities = probability_array[:, 1]
    return {
        "accuracy": float(accuracy_score(y_true_array, y_pred_array)),
        "precision_real": float(
            precision_score(y_true_array, y_pred_array, pos_label=1, zero_division=0)
        ),
        "recall_real": float(
            recall_score(y_true_array, y_pred_array, pos_label=1, zero_division=0)
        ),
        "f1_real": float(
            f1_score(y_true_array, y_pred_array, pos_label=1, zero_division=0)
        ),
        "precision_macro": float(
            precision_score(y_true_array, y_pred_array, average="macro", zero_division=0)
        ),
        "recall_macro": float(
            recall_score(y_true_array, y_pred_array, average="macro", zero_division=0)
        ),
        "f1_macro": float(
            f1_score(y_true_array, y_pred_array, average="macro", zero_division=0)
        ),
        "confusion_matrix": confusion_matrix(
            y_true_array, y_pred_array, labels=[0, 1]
        ).tolist(),
        "classification_report": classification_report(
            y_true_array,
            y_pred_array,
            labels=[0, 1],
            target_names=[CLASS_NAMES[0], CLASS_NAMES[1]],
            output_dict=True,
            zero_division=0,
        ),
        "probability_mean": {
            CLASS_NAMES[0]: float(probability_array[:, 0].mean()),
            CLASS_NAMES[1]: float(probability_array[:, 1].mean()),
        },
        "roc_auc": float(roc_auc_score(y_true_array, real_probabilities)),
        "calibration": {
            "brier_score": float(brier_score_loss(y_true_array, real_probabilities)),
            "log_loss": float(log_loss(y_true_array, probability_array, labels=[0, 1])),
            "expected_calibration_error": _expected_calibration_error(
                y_true_array, probability_array
            ),
        },
    }


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    temporary_path.replace(path)


def _save_training_history(output_dir: Path, history: list[dict[str, Any]]) -> None:
    _write_json(output_dir / "training_history.json", {"epochs": history})
    if not history:
        return
    with (output_dir / "training_history.csv").open(
        "w", encoding="utf-8", newline=""
    ) as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=[
                "epoch",
                "training_loss",
                "validation_loss",
                "validation_accuracy",
                "validation_f1_macro",
                "learning_rate",
                "epoch_duration_seconds",
            ],
        )
        writer.writeheader()
        for item in history:
            metrics = item["validation_metrics"]
            writer.writerow(
                {
                    "epoch": item["epoch"],
                    "training_loss": item["training_loss"],
                    "validation_loss": metrics["loss"],
                    "validation_accuracy": metrics["accuracy"],
                    "validation_f1_macro": metrics["f1_macro"],
                    "learning_rate": item["learning_rate"],
                    "epoch_duration_seconds": item["epoch_duration_seconds"],
                }
            )


def _save_evaluation_charts(
    output_dir: Path,
    history: list[dict[str, Any]],
    test_metrics: dict[str, Any],
    test_labels: list[int],
    test_probabilities: list[list[float]],
    comparison: dict[str, Any],
) -> list[str]:
    charts_dir = output_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    paths: list[str] = []
    epochs = [item["epoch"] for item in history]

    figure, axis = plt.subplots(figsize=(8, 5))
    axis.plot(epochs, [item["training_loss"] for item in history], marker="o", label="Training loss")
    axis.plot(
        epochs,
        [item["validation_metrics"]["loss"] for item in history],
        marker="o",
        label="Validation loss",
    )
    axis.set(title="DistilBERT loss by epoch", xlabel="Epoch", ylabel="Loss")
    axis.legend()
    axis.grid(alpha=0.25)
    figure.tight_layout()
    path = charts_dir / "loss_curves.png"
    figure.savefig(path, dpi=150)
    plt.close(figure)
    paths.append(str(path.name))

    figure, axis = plt.subplots(figsize=(8, 5))
    axis.plot(
        epochs,
        [item["validation_metrics"]["f1_macro"] for item in history],
        marker="o",
        label="Macro F1",
    )
    axis.plot(
        epochs,
        [item["validation_metrics"]["accuracy"] for item in history],
        marker="o",
        label="Accuracy",
    )
    axis.set(title="Validation metrics by epoch", xlabel="Epoch", ylabel="Score")
    axis.set_ylim(0, 1.02)
    axis.legend()
    axis.grid(alpha=0.25)
    figure.tight_layout()
    path = charts_dir / "validation_metrics.png"
    figure.savefig(path, dpi=150)
    plt.close(figure)
    paths.append(str(path.name))

    matrix = np.asarray(test_metrics["confusion_matrix"])
    figure, axis = plt.subplots(figsize=(6, 5))
    image = axis.imshow(matrix, cmap="Blues")
    axis.set(
        title="DistilBERT held-out test confusion matrix",
        xlabel="Predicted label",
        ylabel="Actual label",
        xticks=[0, 1],
        yticks=[0, 1],
        xticklabels=[CLASS_NAMES[0], CLASS_NAMES[1]],
        yticklabels=[CLASS_NAMES[0], CLASS_NAMES[1]],
    )
    for row in range(2):
        for column in range(2):
            axis.text(column, row, str(matrix[row, column]), ha="center", va="center")
    figure.colorbar(image, ax=axis)
    figure.tight_layout()
    path = charts_dir / "test_confusion_matrix.png"
    figure.savefig(path, dpi=150)
    plt.close(figure)
    paths.append(str(path.name))

    false_positive_rate, true_positive_rate, _ = roc_curve(
        test_labels, np.asarray(test_probabilities)[:, 1]
    )
    figure, axis = plt.subplots(figsize=(6, 5))
    axis.plot(
        false_positive_rate,
        true_positive_rate,
        label=f"DistilBERT (AUC={test_metrics['roc_auc']:.4f})",
    )
    axis.plot([0, 1], [0, 1], linestyle="--", color="gray", label="Chance")
    axis.set(title="DistilBERT held-out test ROC curve", xlabel="False positive rate", ylabel="True positive rate")
    axis.legend()
    axis.grid(alpha=0.25)
    figure.tight_layout()
    path = charts_dir / "test_roc_curve.png"
    figure.savefig(path, dpi=150)
    plt.close(figure)
    paths.append(str(path.name))

    model_names = list(comparison.get("validation_models", {}))
    if model_names:
        validation_f1 = [
            comparison["validation_models"][name]["f1_macro"] for name in model_names
        ]
        figure, axis = plt.subplots(figsize=(10, 5))
        axis.bar(model_names, validation_f1, color="#4472C4")
        axis.set(title="Validation macro F1: classical ML vs DistilBERT", ylabel="Macro F1")
        axis.set_ylim(0, 1.02)
        axis.tick_params(axis="x", labelrotation=20)
        axis.grid(axis="y", alpha=0.25)
        figure.tight_layout()
        path = charts_dir / "validation_model_comparison.png"
        figure.savefig(path, dpi=150)
        plt.close(figure)
        paths.append(str(path.name))

    classical_test = comparison.get("classical_test_metrics")
    if classical_test:
        test_models = {
            "Selected ML": classical_test,
            "DistilBERT": test_metrics,
        }
        metric_names = ("accuracy", "precision_real", "recall_real", "f1_real")
        x_positions = np.arange(len(metric_names))
        width = 0.36
        figure, axis = plt.subplots(figsize=(9, 5))
        for offset, (name, metrics) in enumerate(test_models.items()):
            axis.bar(
                x_positions + (offset - 0.5) * width,
                [metrics[metric] for metric in metric_names],
                width,
                label=name,
            )
        axis.set(
            title="Held-out test metrics: selected ML vs DistilBERT",
            ylabel="Score",
            xticks=x_positions,
            xticklabels=metric_names,
        )
        axis.set_ylim(0, 1.02)
        axis.legend()
        axis.grid(axis="y", alpha=0.25)
        figure.tight_layout()
        path = charts_dir / "held_out_test_comparison.png"
        figure.savefig(path, dpi=150)
        plt.close(figure)
        paths.append(str(path.name))
    return paths


def _write_markdown_report(output_dir: Path, report: dict[str, Any]) -> None:
    validation = report["validation_metrics_best_checkpoint"]
    test = report["test_metrics"]
    configuration = report["training_configuration"]
    comparison = report["classical_ml_comparison"]
    overfit = report["overfit_diagnostics"]
    lines = [
        "# FACTORA DistilBERT evaluation",
        "",
        "Generated from the completed training run; all scores below are measured, not preset.",
        "",
        "## Run details",
        "",
        f"- Base model: `{report['model_name']}`",
        f"- Device: `{report['hardware']['device']}`",
        f"- Split sizes: {report['split_sizes']}",
        f"- Best epoch: {configuration['best_epoch']} of {configuration['epochs_completed']} completed",
        f"- Training time: {configuration['training_duration_seconds']:.1f} seconds",
        f"- Model weights: {report['model_weight_size_bytes']:,} bytes",
        f"- Label mapping: 0 = `{CLASS_NAMES[0]}`, 1 = `{CLASS_NAMES[1]}`",
        f"- Truncation: {configuration['long_article_policy']}",
        "",
        "## Validation (selected checkpoint)",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Accuracy | {validation['accuracy']:.6f} |",
        f"| Macro F1 | {validation['f1_macro']:.6f} |",
        f"| ROC AUC | {validation['roc_auc']:.6f} |",
        f"| Validation loss | {validation['loss']:.6f} |",
        "",
        "## Held-out test (evaluated after checkpoint selection)",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Accuracy | {test['accuracy']:.6f} |",
        f"| Precision (real) | {test['precision_real']:.6f} |",
        f"| Recall (real) | {test['recall_real']:.6f} |",
        f"| F1 (real) | {test['f1_real']:.6f} |",
        f"| Macro F1 | {test['f1_macro']:.6f} |",
        f"| ROC AUC | {test['roc_auc']:.6f} |",
        f"| Brier score | {test['calibration']['brier_score']:.6f} |",
        f"| Log loss | {test['calibration']['log_loss']:.6f} |",
        f"| ECE (10 bins) | {test['calibration']['expected_calibration_error']:.6f} |",
        f"| Mean model forward throughput time/article | {test['inference_timing']['mean_milliseconds_per_article']:.3f} ms |",
        "",
        "The reported per-article time divides batched forward-pass time by the number of examples; it is not single-item latency.",
        "",
        "## Overfitting check",
        "",
        f"- Best-checkpoint validation macro-F1 minus final-epoch validation macro-F1: {overfit['best_vs_final_validation_macro_f1']:.6f}",
        f"- Best-epoch validation loss minus training loss: {overfit['best_epoch_validation_minus_training_loss']:.6f}",
        "",
        f"Confusion matrix in label order `{CLASS_NAMES[0]}`, `{CLASS_NAMES[1]}`: "
        f"`{test['confusion_matrix']}`.",
        "",
        "## Classical ML comparison",
        "",
    ]
    if comparison.get("available"):
        lines.extend(
            [
                f"Selected classical baseline: **{comparison['classical_model']}**.",
                f"Comparison: {comparison['comparison_split']}.",
                f"Metric differences (DistilBERT minus ML): `{comparison['distilbert_minus_ml']}`.",
            ]
        )
    else:
        lines.append(f"Not available: {comparison.get('reason', 'no metrics supplied')}")
    recommendation = report["default_model_recommendation"]
    lines.extend(
        [
            "",
            "## Validation-based recommendation",
            "",
            f"Recommended default: `{recommendation['model']}`.",
            recommendation["selection_rule"],
            "The test results were not used to select this recommendation.",
            "",
            "## Charts",
            "",
            *[f"- `charts/{chart}`" for chart in report["charts"]],
            "",
            "Predictions are model outputs, not fact-checks or guarantees of truth.",
        ]
    )
    (output_dir / "distilbert_report.md").write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )


def _hardware_profile(torch: Any) -> dict[str, Any]:
    profile: dict[str, Any] = {
        "logical_cpu_count": os.cpu_count(),
        "cuda_available": bool(torch.cuda.is_available()),
        "device": "cuda" if torch.cuda.is_available() else "cpu",
    }
    if torch.cuda.is_available():
        properties = torch.cuda.get_device_properties(0)
        profile.update(
            {
                "gpu_name": properties.name,
                "gpu_memory_gb": round(properties.total_memory / (1024**3), 2),
            }
        )
    return profile


def _default_batch_size(hardware: dict[str, Any]) -> int:
    if hardware["device"] == "cpu":
        return 2
    gpu_memory = hardware.get("gpu_memory_gb", 0)
    if gpu_memory >= 12:
        return 8
    if gpu_memory >= 6:
        return 4
    return 2


def _select_training_subset(
    train_frame: pd.DataFrame,
    subset_rows: int,
) -> pd.DataFrame:
    if subset_rows < 2:
        raise ValueError("Training subset size must be at least 2 rows.")
    if subset_rows >= len(train_frame):
        return train_frame.copy()

    group_labels = train_frame.groupby("group_id", sort=True)["label"].nunique()
    if (group_labels > 1).any():
        raise ValueError("Training groups contain conflicting labels.")
    group_frame = (
        train_frame.groupby("group_id", sort=True)
        .agg(label=("label", "first"), row_count=("label", "size"))
        .reset_index()
    )
    if len(group_frame) < 2:
        raise ValueError("Training data has too few groups for a subset.")

    rng = np.random.default_rng(RANDOM_SEED)
    selected_groups: list[str] = []
    for label in (0, 1):
        label_groups = group_frame.loc[group_frame["label"].eq(label)].copy()
        if label_groups.empty:
            continue
        label_groups = label_groups.iloc[
            rng.permutation(len(label_groups))
        ].reset_index(drop=True)
        label_target = subset_rows // 2
        selected_label_rows = 0
        for _, group in label_groups.iterrows():
            selected_groups.append(str(group["group_id"]))
            selected_label_rows += int(group["row_count"])
            if selected_label_rows >= label_target:
                break

    if not selected_groups:
        raise ValueError("Training subset selection produced no groups.")
    subset = train_frame.loc[
        train_frame["group_id"].isin(selected_groups)
    ].copy()
    if set(subset["label"].unique()) != {0, 1}:
        raise ValueError("Training subset must contain labels 0 and 1.")
    return subset.reset_index(drop=True)


def run_training(
    processed_dir: Path = PROJECT_ROOT / "data" / "processed",
    output_dir: Path = PROJECT_ROOT / "models" / "distilbert",
    ml_metrics_path: Path = PROJECT_ROOT / "models" / "ml_metrics.json",
    model_name: str = DEFAULT_MODEL_NAME,
    epochs: int = 4,
    max_length: int = MAX_INPUT_LENGTH_DEFAULT,
    batch_size: int | None = None,
    gradient_accumulation_steps: int | None = None,
    patience: int = 2,
    allow_cpu: bool = False,
    require_gpu: bool = False,
    resume: bool = False,
    train_subset_rows: int | None = None,
    freeze_transformer_layers: int = 0,
) -> dict[str, Any]:
    try:
        import torch
        from torch.utils.data import DataLoader, Dataset
        from transformers import (
            AutoModelForSequenceClassification,
            AutoTokenizer,
            get_linear_schedule_with_warmup,
        )
    except ImportError as error:
        raise RuntimeError(
            "DistilBERT training dependencies are optional and are not installed. "
            "Install them with: python -m pip install -r backend\\requirements-dl.txt"
        ) from error

    processed_dir = Path(processed_dir).resolve()
    output_dir = Path(output_dir).resolve()
    ml_metrics_path = Path(ml_metrics_path).resolve()
    if epochs < 1 or max_length < 8 or patience < 1:
        raise ValueError("epochs and patience must be positive; max_length must be >= 8.")
    if freeze_transformer_layers < 0 or freeze_transformer_layers > 6:
        raise ValueError("freeze_transformer_layers must be between 0 and 6.")

    train_frame, validation_frame, test_frame = load_and_validate_splits(processed_dir)
    if train_subset_rows is not None:
        train_frame = _select_training_subset(train_frame, train_subset_rows)
        print(
            f"Using deterministic group-level training subset: "
            f"{len(train_frame):,} rows "
            f"(requested {train_subset_rows:,})."
        )
    hardware = _hardware_profile(torch)
    if require_gpu and not hardware["cuda_available"]:
        raise RuntimeError(
            "A CUDA GPU is required for this run, but PyTorch cannot see one. "
            "In Colab, choose Runtime > Change runtime type > T4 GPU."
        )
    if not hardware["cuda_available"] and not allow_cpu:
        raise RuntimeError(
            "No supported CUDA GPU is available. Full DistilBERT training on this CPU "
            "may take many hours. Use the provided Colab GPU notebook, or pass "
            "--allow-cpu to opt into slow local CPU training."
        )
    device = torch.device(hardware["device"])
    if batch_size is None:
        batch_size = _default_batch_size(hardware)
    if gradient_accumulation_steps is None:
        gradient_accumulation_steps = 2 if hardware["cuda_available"] else 4
    if batch_size < 1 or gradient_accumulation_steps < 1:
        raise ValueError("batch_size and gradient_accumulation_steps must be positive.")

    random.seed(RANDOM_SEED)
    np.random.seed(RANDOM_SEED)
    torch.manual_seed(RANDOM_SEED)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(RANDOM_SEED)
        torch.backends.cudnn.benchmark = False
    output_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = output_dir / "training_checkpoint.pt"
    run_config = {
        "model_name": model_name,
        "epochs": epochs,
        "max_length": max_length,
        "batch_size": batch_size,
        "gradient_accumulation_steps": gradient_accumulation_steps,
        "patience": patience,
        "seed": RANDOM_SEED,
        "train_rows": len(train_frame),
        "train_subset_requested_rows": train_subset_rows,
        "validation_rows": len(validation_frame),
        "test_rows": len(test_frame),
        "split_sha256": {
            name: hashlib.sha256(
                (processed_dir / f"{name}.csv").read_bytes()
            ).hexdigest()
            for name in ("train", "validation", "test")
        },
    }
    resume_checkpoint_data = None
    if resume and checkpoint_path.is_file():
        resume_checkpoint_data = torch.load(
            checkpoint_path,
            map_location="cpu",
            weights_only=False,
        )
        if resume_checkpoint_data.get("run_config") != run_config:
            raise ValueError(
                "The saved resume checkpoint uses different training settings or splits. "
                "Use the same settings or choose a new output directory."
            )
        if resume_checkpoint_data.get("evaluation_complete"):
            metrics_path = output_dir / "dl_metrics.json"
            if not metrics_path.is_file():
                raise RuntimeError(
                    "Checkpoint says evaluation completed, but dl_metrics.json is missing."
                )
            return json.loads(metrics_path.read_text(encoding="utf-8"))

    label2id = {CLASS_NAMES[label]: label for label in CLASS_NAMES}
    id2label = {label: CLASS_NAMES[label] for label in CLASS_NAMES}
    tokenizer = AutoTokenizer.from_pretrained(model_name, use_fast=True)
    model = AutoModelForSequenceClassification.from_pretrained(
        model_name,
        num_labels=2,
        id2label=id2label,
        label2id=label2id,
    )
    model.config.factora_max_length = max_length
    model.config.factora_truncation_strategy = "keep_headline_and_article_prefix"
    model.to(device)

    frozen_parameter_count = 0
    for name, parameter in model.named_parameters():
        layer_match = name.startswith("distilbert.transformer.layer.")
        layer_number = int(name.split(".")[3]) if layer_match else None
        should_freeze = (
            name.startswith("distilbert.embeddings")
            or (layer_number is not None and layer_number < freeze_transformer_layers)
        )
        if should_freeze:
            parameter.requires_grad_(False)
            frozen_parameter_count += 1
    if frozen_parameter_count:
        print(
            f"Frozen {frozen_parameter_count} parameter tensors "
            f"(embeddings and first {freeze_transformer_layers} transformer layers)."
        )

    class EncodedNewsDataset(Dataset):
        def __init__(self, frame: pd.DataFrame):
            self.encodings = tokenizer(
                frame["bert_text"].tolist(),
                truncation=True,
                max_length=max_length,
                padding=False,
                add_special_tokens=True,
            )
            self.labels = frame["label"].astype("int64").tolist()

        def __len__(self) -> int:
            return len(self.labels)

        def __getitem__(self, index: int) -> dict[str, Any]:
            item = {
                key: value[index]
                for key, value in self.encodings.items()
            }
            item["labels"] = self.labels[index]
            return item

    def collate_batch(features: list[dict[str, Any]]) -> dict[str, Any]:
        labels = torch.tensor([item["labels"] for item in features], dtype=torch.long)
        token_features = [
            {key: value for key, value in item.items() if key != "labels"}
            for item in features
        ]
        batch = tokenizer.pad(
            token_features,
            padding=True,
            return_tensors="pt",
        )
        batch["labels"] = labels
        return batch

    train_dataset = EncodedNewsDataset(train_frame)
    validation_dataset = EncodedNewsDataset(validation_frame)
    test_dataset = EncodedNewsDataset(test_frame)
    train_generator = torch.Generator()
    train_generator.manual_seed(RANDOM_SEED)
    pin_memory = hardware["cuda_available"]
    train_loader = DataLoader(
        train_dataset,
        batch_size=batch_size,
        shuffle=True,
        collate_fn=collate_batch,
        generator=train_generator,
        num_workers=0,
        pin_memory=pin_memory,
    )
    validation_loader = DataLoader(
        validation_dataset,
        batch_size=batch_size,
        shuffle=False,
        collate_fn=collate_batch,
        num_workers=0,
        pin_memory=pin_memory,
    )
    test_loader = DataLoader(
        test_dataset,
        batch_size=batch_size,
        shuffle=False,
        collate_fn=collate_batch,
        num_workers=0,
        pin_memory=pin_memory,
    )

    no_decay = ("bias", "LayerNorm.weight")
    optimizer_groups = [
        {
            "params": [
                parameter
                for name, parameter in model.named_parameters()
                if parameter.requires_grad and not any(term in name for term in no_decay)
            ],
            "weight_decay": 0.01,
        },
        {
            "params": [
                parameter
                for name, parameter in model.named_parameters()
                if parameter.requires_grad and any(term in name for term in no_decay)
            ],
            "weight_decay": 0.0,
        },
    ]
    optimizer = torch.optim.AdamW(optimizer_groups, lr=2e-5, eps=1e-8)
    updates_per_epoch = math.ceil(len(train_loader) / gradient_accumulation_steps)
    total_updates = updates_per_epoch * epochs
    scheduler = get_linear_schedule_with_warmup(
        optimizer,
        num_warmup_steps=max(1, int(total_updates * 0.1)),
        num_training_steps=total_updates,
    )
    use_amp = hardware["cuda_available"]
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    def evaluate(
        loader: DataLoader,
    ) -> tuple[dict[str, Any], list[int], list[list[float]]]:
        model.eval()
        all_labels: list[int] = []
        all_predictions: list[int] = []
        all_probabilities: list[list[float]] = []
        total_loss = 0.0
        total_examples = 0
        forward_seconds = 0.0
        with torch.inference_mode():
            for batch in loader:
                labels = batch.pop("labels")
                batch = {
                    key: value.to(device, non_blocking=pin_memory)
                    for key, value in batch.items()
                }
                labels = labels.to(device, non_blocking=pin_memory)
                if hardware["cuda_available"]:
                    torch.cuda.synchronize(device)
                started = time.perf_counter()
                outputs = model(**batch, labels=labels)
                if hardware["cuda_available"]:
                    torch.cuda.synchronize(device)
                forward_seconds += time.perf_counter() - started
                total_loss += float(outputs.loss.item()) * len(labels)
                total_examples += len(labels)
                probabilities = torch.softmax(outputs.logits.float(), dim=-1)
                predictions = torch.argmax(probabilities, dim=-1)
                all_labels.extend(labels.cpu().tolist())
                all_predictions.extend(predictions.cpu().tolist())
                all_probabilities.extend(probabilities.cpu().tolist())
        metrics = _metrics(all_labels, all_predictions, all_probabilities)
        metrics["loss"] = total_loss / max(1, total_examples)
        metrics["inference_timing"] = {
            "forward_seconds_total": forward_seconds,
            "mean_milliseconds_per_article": (
                forward_seconds * 1000 / max(1, total_examples)
            ),
            "evaluated_articles": total_examples,
            "evaluation_batch_size": batch_size,
            "device": hardware["device"],
            "scope": (
                "aggregate model-forward throughput at the evaluation batch size; "
                "excludes tokenization and file loading and is not single-item latency"
            ),
        }
        return metrics, all_labels, all_probabilities

    history: list[dict[str, Any]] = []
    best_validation_key = (-1.0, -1.0)
    best_epoch = 0
    epochs_without_improvement = 0
    output_dir.mkdir(parents=True, exist_ok=True)
    tokenizer.save_pretrained(output_dir)

    start_epoch = 1
    if resume_checkpoint_data is not None:
        checkpoint = resume_checkpoint_data
        model.load_state_dict(checkpoint["model_state_dict"])
        optimizer.load_state_dict(checkpoint["optimizer_state_dict"])
        scheduler.load_state_dict(checkpoint["scheduler_state_dict"])
        scaler.load_state_dict(checkpoint["scaler_state_dict"])
        train_generator.set_state(checkpoint["train_generator_state"])
        random.setstate(checkpoint["python_rng_state"])
        np.random.set_state(checkpoint["numpy_rng_state"])
        torch.set_rng_state(checkpoint["torch_rng_state"])
        if torch.cuda.is_available() and checkpoint.get("cuda_rng_state"):
            torch.cuda.set_rng_state_all(checkpoint["cuda_rng_state"])
        history = checkpoint["history"]
        best_validation_key = tuple(checkpoint["best_validation_key"])
        best_epoch = int(checkpoint["best_epoch"])
        epochs_without_improvement = int(checkpoint["epochs_without_improvement"])
        start_epoch = (
            epochs + 1
            if checkpoint.get("early_stopping_triggered")
            else int(checkpoint["completed_epoch"]) + 1
        )
        del checkpoint
        resume_checkpoint_data = None
        print(
            f"Resuming after epoch {start_epoch - 1}; "
            f"best validation checkpoint is epoch {best_epoch}."
        )
    elif resume:
        print("No saved resume checkpoint found; starting a new run.")

    def save_resume_checkpoint(
        completed_epoch: int,
        evaluation_complete: bool = False,
    ) -> None:
        state = {
            "run_config": run_config,
            "completed_epoch": completed_epoch,
            "evaluation_complete": evaluation_complete,
            "early_stopping_triggered": (
                epochs_without_improvement >= patience
                and completed_epoch < epochs
            ),
            "model_state_dict": model.state_dict(),
            "optimizer_state_dict": optimizer.state_dict(),
            "scheduler_state_dict": scheduler.state_dict(),
            "scaler_state_dict": scaler.state_dict(),
            "train_generator_state": train_generator.get_state(),
            "python_rng_state": random.getstate(),
            "numpy_rng_state": np.random.get_state(),
            "torch_rng_state": torch.get_rng_state(),
            "cuda_rng_state": (
                torch.cuda.get_rng_state_all() if torch.cuda.is_available() else []
            ),
            "history": history,
            "best_validation_key": list(best_validation_key),
            "best_epoch": best_epoch,
            "epochs_without_improvement": epochs_without_improvement,
        }
        temporary_checkpoint = checkpoint_path.with_suffix(".pt.tmp")
        torch.save(state, temporary_checkpoint)
        temporary_checkpoint.replace(checkpoint_path)

    for epoch in range(start_epoch, epochs + 1):
        epoch_started = time.perf_counter()
        model.train()
        optimizer.zero_grad(set_to_none=True)
        running_loss = 0.0
        training_examples = 0
        for step, batch in enumerate(train_loader, start=1):
            labels = batch.pop("labels")
            batch = {
                key: value.to(device, non_blocking=pin_memory)
                for key, value in batch.items()
            }
            labels = labels.to(device, non_blocking=pin_memory)
            with torch.autocast(
                device_type=device.type,
                dtype=torch.float16 if use_amp else torch.bfloat16,
                enabled=use_amp,
            ):
                outputs = model(**batch, labels=labels)
                loss = outputs.loss
            batch_size_actual = len(labels)
            running_loss += float(loss.detach().item()) * batch_size_actual
            training_examples += batch_size_actual
            accumulation_group_start = (
                (step - 1) // gradient_accumulation_steps
            ) * gradient_accumulation_steps + 1
            accumulation_group_size = min(
                gradient_accumulation_steps,
                len(train_loader) - accumulation_group_start + 1,
            )
            scaler.scale(loss / accumulation_group_size).backward()
            if (
                step % gradient_accumulation_steps == 0
                or step == len(train_loader)
            ):
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
                scaler.step(optimizer)
                scaler.update()
                scheduler.step()
                optimizer.zero_grad(set_to_none=True)

        validation_metrics, _, _ = evaluate(validation_loader)
        validation_key = (
            validation_metrics["f1_macro"],
            validation_metrics["accuracy"],
        )
        epoch_result = {
            "epoch": epoch,
            "training_loss": running_loss / max(1, training_examples),
            "validation_metrics": validation_metrics,
            "learning_rate": float(optimizer.param_groups[0]["lr"]),
            "epoch_duration_seconds": time.perf_counter() - epoch_started,
            "selected_as_best_checkpoint": validation_key > best_validation_key,
        }
        history.append(epoch_result)
        _save_training_history(output_dir, history)
        print(
            f"Epoch {epoch}/{epochs}: "
            f"train_loss={epoch_result['training_loss']:.4f}, "
            f"validation_loss={validation_metrics['loss']:.4f}, "
            f"validation_macro_f1={validation_metrics['f1_macro']:.4f}, "
            f"validation_accuracy={validation_metrics['accuracy']:.4f}, "
            f"seconds={epoch_result['epoch_duration_seconds']:.1f}"
        )

        if validation_key > best_validation_key:
            best_validation_key = validation_key
            best_epoch = epoch
            epochs_without_improvement = 0
            model.save_pretrained(output_dir, safe_serialization=True)
            tokenizer.save_pretrained(output_dir)
        else:
            epochs_without_improvement += 1
        if resume:
            save_resume_checkpoint(epoch)
        if epochs_without_improvement >= patience:
            print(f"Early stopping after epoch {epoch}; best epoch was {best_epoch}.")
            break

    # Reload exactly the validation-selected checkpoint before touching the test split.
    del model
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    model = AutoModelForSequenceClassification.from_pretrained(output_dir)
    model.to(device)
    test_metrics, test_labels, test_probabilities = evaluate(test_loader)
    best_validation_metrics = history[best_epoch - 1]["validation_metrics"]
    best_epoch_history = history[best_epoch - 1]
    final_epoch_history = history[-1]
    overfit_diagnostics = {
        "best_vs_final_validation_macro_f1": float(
            best_validation_metrics["f1_macro"]
            - final_epoch_history["validation_metrics"]["f1_macro"]
        ),
        "best_epoch_validation_minus_training_loss": float(
            best_epoch_history["validation_metrics"]["loss"]
            - best_epoch_history["training_loss"]
        ),
        "interpretation": (
            "A positive first value means the final validation macro F1 was lower "
            "than the selected best epoch. A positive second value means validation "
            "cross-entropy loss exceeded training loss at the selected epoch; neither "
            "diagnostic alone proves overfitting."
        ),
    }

    classical_comparison: dict[str, Any]
    classical_test_metrics: dict[str, Any] | None = None
    validation_models: dict[str, dict[str, float]] = {
        "DistilBERT": {
            metric: float(best_validation_metrics[metric])
            for metric in ("accuracy", "precision_macro", "recall_macro", "f1_macro")
        }
    }
    selected_default_model = "distilbert"
    if ml_metrics_path.is_file():
        ml_report = json.loads(ml_metrics_path.read_text(encoding="utf-8"))
        ml_validation = ml_report.get("validation_metrics", {})
        for model_key, metrics in ml_validation.items():
            display_name = {
                "logistic_regression": "Logistic Regression",
                "multinomial_naive_bayes": "Multinomial Naive Bayes",
                "linear_svm_calibrated": "Calibrated Linear SVM",
            }.get(model_key, model_key)
            validation_models[display_name] = {
                metric: float(metrics[metric])
                for metric in ("accuracy", "precision_macro", "recall_macro", "f1_macro")
                if metric in metrics
            }
        selected_ml = ml_report.get("selected_model")
        selected_ml_validation = ml_validation.get(selected_ml, {})
        if selected_ml_validation:
            ml_key = (
                float(selected_ml_validation.get("f1_macro", -1.0)),
                float(selected_ml_validation.get("accuracy", -1.0)),
            )
            distilbert_key = (
                float(best_validation_metrics["f1_macro"]),
                float(best_validation_metrics["accuracy"]),
            )
            selected_default_model = (
                "distilbert" if distilbert_key > ml_key else str(selected_ml)
            )
        ml_test = ml_report.get("held_out_test_metrics", {}).get("metrics")
        if ml_test:
            classical_test_metrics = ml_test
            classical_comparison = {
                "available": True,
                "classical_model": ml_report.get(
                    "selected_model_display_name",
                    ml_report.get("selected_model"),
                ),
                "ml_test_metrics": {
                    metric: ml_test.get(metric)
                    for metric in ("accuracy", "precision_real", "recall_real", "f1_real", "f1_macro")
                },
                "distilbert_minus_ml": {
                    metric: float(test_metrics[metric] - ml_test[metric])
                    for metric in ("accuracy", "precision_real", "recall_real", "f1_real", "f1_macro")
                    if metric in ml_test
                },
                "comparison_split": "same held-out test split; descriptive comparison only",
            }
        else:
            classical_comparison = {
                "available": False,
                "reason": "The provided ML metrics report has no held-out test metrics.",
            }
    else:
        classical_comparison = {
            "available": False,
            "reason": f"ML metrics report not found: {ml_metrics_path}",
        }

    model_weight_bytes = sum(
        path.stat().st_size
        for pattern in ("model.safetensors", "pytorch_model.bin")
        for path in output_dir.glob(pattern)
    )
    training_duration_seconds = float(
        sum(item["epoch_duration_seconds"] for item in history)
    )
    charts = _save_evaluation_charts(
        output_dir,
        history,
        test_metrics,
        test_labels,
        test_probabilities,
        {
            "validation_models": validation_models,
            "classical_test_metrics": classical_test_metrics,
        },
    )
    report = {
        "model_name": model_name,
        "label_mapping": {
            "0": CLASS_NAMES[0],
            "1": CLASS_NAMES[1],
        },
        "hardware": hardware,
        "training_configuration": {
            "seed": RANDOM_SEED,
            "epochs_requested": epochs,
            "epochs_completed": len(history),
            "best_epoch": best_epoch,
            "max_input_length_wordpieces": max_length,
            "long_article_policy": (
                "Keep the combined headline-first text prefix and truncate after "
                f"{max_length} WordPieces including special tokens; no chunk aggregation."
            ),
            "batch_size": batch_size,
            "gradient_accumulation_steps": gradient_accumulation_steps,
            "effective_batch_size": batch_size * gradient_accumulation_steps,
            "train_subset_requested_rows": train_subset_rows,
            "train_subset_actual_rows": int(len(train_frame)),
            "freeze_transformer_layers": freeze_transformer_layers,
            "frozen_parameter_tensors": frozen_parameter_count,
            "learning_rate": 2e-5,
            "weight_decay": 0.01,
            "mixed_precision": "CUDA float16" if use_amp else "disabled",
            "early_stopping_patience": patience,
            "checkpoint_selection": "validation macro F1; validation accuracy breaks ties",
            "model_source_and_splits": "distilbert-base-uncased and Phase 3 train/validation/test CSVs",
            "resumable_checkpoint": bool(resume),
            "training_duration_seconds": training_duration_seconds,
            "mean_epoch_duration_seconds": float(
                np.mean([item["epoch_duration_seconds"] for item in history])
            ),
        },
        "split_sizes": {
            "train": int(len(train_frame)),
            "validation": int(len(validation_frame)),
            "test": int(len(test_frame)),
        },
        "validation_metrics_best_checkpoint": best_validation_metrics,
        "training_history": history,
        "test_metrics": test_metrics,
        "overfit_diagnostics": overfit_diagnostics,
        "test_evaluation_policy": (
            "The held-out test split was evaluated once after validation-based checkpoint selection."
        ),
        "classical_ml_comparison": classical_comparison,
        "validation_model_comparison": validation_models,
        "default_model_recommendation": {
            "model": selected_default_model,
            "selection_rule": (
                "Compare validation macro F1, then validation accuracy; on an exact tie "
                "prefer the classical ML model for lower inference resource cost."
            ),
            "test_metrics_not_used_for_selection": True,
        },
        "model_weight_size_bytes": model_weight_bytes,
        "charts": charts,
        "artifacts": [
            "config.json",
            "model.safetensors",
            "tokenizer.json",
            "tokenizer_config.json",
            "dl_metrics.json",
            "distilbert_report.md",
            "training_history.csv",
            "training_history.json",
        ],
    }
    _write_json(output_dir / "dl_metrics.json", report)
    _write_markdown_report(output_dir, report)
    if resume:
        save_resume_checkpoint(len(history), evaluation_complete=True)
    print(json.dumps(report, indent=2))
    print(f"\nDistilBERT model, tokenizer, and metrics saved to: {output_dir}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fine-tune DistilBERT using FACTORA's Phase 3 splits."
    )
    parser.add_argument("--processed-dir", type=Path, default=PROJECT_ROOT / "data" / "processed")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "models" / "distilbert")
    parser.add_argument("--ml-metrics", type=Path, default=PROJECT_ROOT / "models" / "ml_metrics.json")
    parser.add_argument("--model-name", default=DEFAULT_MODEL_NAME)
    parser.add_argument("--epochs", type=int, default=4)
    parser.add_argument("--max-length", type=int, default=MAX_INPUT_LENGTH_DEFAULT)
    parser.add_argument("--batch-size", type=int)
    parser.add_argument("--gradient-accumulation-steps", type=int)
    parser.add_argument("--patience", type=int, default=2)
    parser.add_argument("--allow-cpu", action="store_true")
    parser.add_argument("--require-gpu", action="store_true")
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Save full optimizer/model state after each epoch and resume if available.",
    )
    parser.add_argument(
        "--train-subset-rows",
        type=int,
        help="Use a deterministic group-level training subset; validation/test are unchanged.",
    )
    parser.add_argument(
        "--freeze-transformer-layers",
        type=int,
        default=0,
        help="Freeze the first N DistilBERT transformer layers (0-6).",
    )
    args = parser.parse_args()
    try:
        run_training(
            processed_dir=args.processed_dir,
            output_dir=args.output_dir,
            ml_metrics_path=args.ml_metrics,
            model_name=args.model_name,
            epochs=args.epochs,
            max_length=args.max_length,
            batch_size=args.batch_size,
            gradient_accumulation_steps=args.gradient_accumulation_steps,
            patience=args.patience,
            allow_cpu=args.allow_cpu,
            require_gpu=args.require_gpu,
            resume=args.resume,
            train_subset_rows=args.train_subset_rows,
            freeze_transformer_layers=args.freeze_transformer_layers,
        )
    except (FileNotFoundError, ValueError, RuntimeError, json.JSONDecodeError) as error:
        print(f"DistilBERT training failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
