"""Build and verify the minimal Phase 5 Google Colab upload package."""

import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.train_dl import load_and_validate_splits


PACKAGE_PATH = (
    PROJECT_ROOT / "data" / "colab_upload" / "factora_phase5_training.zip"
)
PACKAGE_FILES = (
    "backend/train_dl.py",
    "backend/requirements-dl.txt",
    "data/processed/train.csv",
    "data/processed/validation.csv",
    "data/processed/test.csv",
    "models/ml_metrics.json",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_package() -> Path:
    processed_dir = PROJECT_ROOT / "data" / "processed"
    train, validation, test = load_and_validate_splits(processed_dir)
    expected_paths = [PROJECT_ROOT / item for item in PACKAGE_FILES]
    missing = [str(path) for path in expected_paths if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            "Cannot build the Colab package; required files are missing:\n"
            + "\n".join(missing)
        )

    PACKAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "format_version": 1,
        "phase": "FACTORA Phase 5 DistilBERT training",
        "label_mapping": {"0": "potentially_fake", "1": "potentially_real"},
        "split_rows": {
            "train": len(train),
            "validation": len(validation),
            "test": len(test),
        },
        "files": [
            {
                "path": relative_path,
                "size_bytes": (PROJECT_ROOT / relative_path).stat().st_size,
                "sha256": _sha256(PROJECT_ROOT / relative_path),
            }
            for relative_path in PACKAGE_FILES
        ],
    }

    with ZipFile(PACKAGE_PATH, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for relative_path in PACKAGE_FILES:
            archive.write(
                PROJECT_ROOT / relative_path,
                arcname=relative_path,
            )
        archive.writestr(
            "factora_phase5_manifest.json",
            json.dumps(manifest, indent=2),
        )

    with ZipFile(PACKAGE_PATH) as archive:
        corrupted_member = archive.testzip()
        if corrupted_member is not None:
            raise RuntimeError(f"ZIP verification failed for {corrupted_member}.")
        packaged_files = set(archive.namelist())
    expected_members = set(PACKAGE_FILES) | {"factora_phase5_manifest.json"}
    if packaged_files != expected_members:
        raise RuntimeError(
            "ZIP contents differ from the expected minimal training package: "
            f"{sorted(packaged_files)}"
        )

    print(f"Created and verified: {PACKAGE_PATH}")
    print(f"Package size: {PACKAGE_PATH.stat().st_size:,} bytes")
    print(
        "Split sizes:",
        {
            "train": len(train),
            "validation": len(validation),
            "test": len(test),
        },
    )
    print("Packaged CSV label counts:")
    for split_name in ("train", "validation", "test"):
        frame = pd.read_csv(
            processed_dir / f"{split_name}.csv",
            usecols=["label"],
        )
        print(
            f"  {split_name}: "
            f"{frame['label'].value_counts().sort_index().to_dict()}"
        )
    return PACKAGE_PATH


if __name__ == "__main__":
    build_package()
