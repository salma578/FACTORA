"""Generate cautious human-readable explanation summaries."""

from typing import Any


def build_explanation_summary(
    prediction: str,
    model_display_name: str,
    confidence: float,
    features: list[dict[str, Any]],
    method: str,
) -> str:
    toward = [
        item["feature"]
        for item in features
        if item.get("direction") == "toward_target"
    ]
    opposite = [
        item["feature"]
        for item in features
        if item.get("direction") == "toward_opposite"
    ]
    toward_text = ", ".join(toward[:5]) or "no clearly ranked feature"
    opposite_text = ", ".join(opposite[:5]) or "no clearly ranked feature"
    return (
        f"The {model_display_name} model classified the text as {prediction} "
        f"with a model confidence of {confidence:.3f}. "
        f"Features {toward_text} contributed toward the target class, while "
        f"features {opposite_text} contributed toward the opposite class "
        f"according to {method}. These contributions describe learned model "
        "behavior and do not independently establish whether the news is true "
        "or false."
    )
