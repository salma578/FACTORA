"""Token-occlusion attribution for the local fine-tuned DistilBERT model."""

from typing import Any
from time import perf_counter

import numpy as np
import torch

from backend.dl_predictor import _load_distilbert
from backend.errors import APIError


CLASS_NAMES = {0: "potentially_fake", 1: "potentially_real"}


def _merge_subwords(
    tokens: list[str],
    offsets: list[list[int]],
    contributions: list[float],
    text: str,
) -> list[dict[str, Any]]:
    merged = []
    for token, offset, contribution in zip(tokens, offsets, contributions):
        start, end = int(offset[0]), int(offset[1])
        if start == end:
            continue
        if token.startswith("##") and merged:
            merged[-1]["end"] = max(merged[-1]["end"], end)
            merged[-1]["contribution"] += float(contribution)
            merged[-1]["feature"] = text[
                merged[-1]["start"]:merged[-1]["end"]
            ]
        else:
            merged.append(
                {
                    "feature": text[start:end],
                    "start": start,
                    "end": end,
                    "contribution": float(contribution),
                }
            )
    return merged


def explain_distilbert(
    text: str,
    model_dir,
    target_class: int,
    top_features: int = 15,
    batch_size: int = 8,
    timeout_seconds: float = 120.0,
) -> dict[str, Any]:
    try:
        torch_module, tokenizer, model, device = _load_distilbert(
            str(model_dir)
        )
    except (ImportError, OSError, RuntimeError) as error:
        raise APIError(
            503,
            "explanation_unavailable",
            "DistilBERT explanation model could not be loaded.",
        ) from error

    max_length = int(getattr(model.config, "factora_max_length", 256))
    full_tokens = tokenizer(
        text,
        add_special_tokens=True,
        truncation=False,
    )["input_ids"]
    input_truncated = len(full_tokens) > max_length
    encoded = tokenizer(
        text,
        add_special_tokens=True,
        truncation=True,
        max_length=max_length,
        padding=False,
        return_offsets_mapping=True,
        return_tensors="pt",
    )
    offsets = encoded.pop("offset_mapping")[0].tolist()
    input_ids = encoded["input_ids"]
    attention_mask = encoded["attention_mask"]
    token_ids = input_ids[0].tolist()
    tokens = tokenizer.convert_ids_to_tokens(token_ids)
    mask_token_id = tokenizer.mask_token_id
    if mask_token_id is None:
        raise APIError(
            503,
            "explanation_unavailable",
            "The tokenizer has no mask token for occlusion.",
        )

    was_training = model.training
    model.eval()
    attribution_started = perf_counter()
    try:
        with torch_module.inference_mode():
            baseline_logits = model(
                input_ids=input_ids.to(device),
                attention_mask=attention_mask.to(device),
            ).logits
            baseline_probabilities = torch_module.softmax(
                baseline_logits.float(),
                dim=-1,
            )[0]
            predicted_label = int(
                torch_module.argmax(baseline_probabilities).item()
            )
            if target_class != predicted_label:
                raise APIError(
                    400,
                    "invalid_target_class",
                    "The requested target class does not match the model prediction.",
                )
            baseline_probability = float(
                baseline_probabilities[target_class].item()
            )
            analyzable = [
                index
                for index, offset in enumerate(offsets)
                if offset[0] != offset[1]
            ]
            occluded_probabilities = []
            for start in range(0, len(analyzable), max(1, batch_size)):
                if perf_counter() - attribution_started > timeout_seconds:
                    raise APIError(
                        503,
                        "explanation_timeout",
                        "DistilBERT explanation exceeded the configured time limit.",
                    )
                indices = analyzable[start:start + max(1, batch_size)]
                batch_ids = input_ids.repeat(len(indices), 1)
                batch_masks = attention_mask.repeat(len(indices), 1)
                for row, token_index in enumerate(indices):
                    batch_ids[row, token_index] = mask_token_id
                logits = model(
                    input_ids=batch_ids.to(device),
                    attention_mask=batch_masks.to(device),
                ).logits
                probabilities = torch_module.softmax(logits.float(), dim=-1)
                occluded_probabilities.extend(
                    probabilities[:, target_class].detach().cpu().tolist()
                )
    finally:
        model.train(was_training)

    contributions = [
        baseline_probability - probability
        for probability in occluded_probabilities
    ]
    merged = _merge_subwords(
        [tokens[index] for index in analyzable],
        [offsets[index] for index in analyzable],
        contributions,
        text,
    )
    for item in merged:
        item["direction"] = (
            "toward_target"
            if item["contribution"] >= 0
            else "toward_opposite"
        )
        item["target_class"] = CLASS_NAMES[target_class]
        item["opposite_class"] = CLASS_NAMES[1 - target_class]
    merged.sort(key=lambda item: abs(item["contribution"]), reverse=True)
    return {
        "method": "token_occlusion",
        "target_class": CLASS_NAMES[target_class],
        "opposite_class": CLASS_NAMES[1 - target_class],
        "baseline": baseline_probability,
        "score": baseline_probability,
        "reconstruction": {
            "baseline_probability": baseline_probability,
            "reconstructed": False,
            "scale": "target-class probability",
        },
        "features": merged[:top_features],
        "input_truncated": input_truncated,
        "analyzed_token_count": len(analyzable),
        "full_token_count": len(full_tokens),
        "max_length": max_length,
        "limitations": [
            "Token occlusion is a local approximate attribution method.",
            "Replacing a token with MASK may not isolate its exact causal effect.",
            "Highlighted tokens are not factual evidence.",
            "The analyzed portion is truncated to the configured maximum length.",
        ],
    }
