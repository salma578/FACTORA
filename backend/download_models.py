"""Download and safely install checksummed model artifacts during a build."""

import hashlib
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from stat import S_ISLNK
from urllib.parse import urljoin, urlsplit

import requests


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MAX_ARCHIVE_BYTES = 1_073_741_824
MAX_EXTRACTED_BYTES = 1_610_612_736
MAX_DOWNLOAD_REDIRECTS = 5
CLASSICAL_MODEL_FILES = {
    "models/logistic_regression.joblib",
    "models/multinomial_naive_bayes.joblib",
    "models/linear_svm_calibrated.joblib",
}
ALLOWED_MODEL_FILES = CLASSICAL_MODEL_FILES | {"models/ml_metrics.json"}
DISTILBERT_REQUIRED_FILES = {
    "models/distilbert/config.json",
    "models/distilbert/tokenizer_config.json",
    "models/distilbert/dl_metrics.json",
    "models/distilbert/model.safetensors",
    "models/distilbert/tokenizer.json",
}
ALLOWED_DISTILBERT_FILES = DISTILBERT_REQUIRED_FILES | {
    "models/distilbert/special_tokens_map.json",
    "models/distilbert/vocab.txt",
}


def _validate_artifact_url(value: str) -> None:
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(
            "MODEL_ARTIFACT_URL must be an HTTPS URL without embedded credentials or query parameters."
        )


def _validate_redirect_url(value: str) -> None:
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.fragment
    ):
        raise ValueError("Model artifact redirects must remain on HTTPS.")


def _safe_archive_path(name: str) -> PurePosixPath:
    if "\\" in name:
        raise ValueError("Model archive contains an unsafe path.")
    path = PurePosixPath(name)
    if (
        path.is_absolute()
        or not path.parts
        or any(part in {"", ".", ".."} for part in path.parts)
        or ":" in path.parts[0]
    ):
        raise ValueError("Model archive contains an unsafe path.")
    if path.parts[0] == "models" and len(path.parts) > 1:
        if path.as_posix() in ALLOWED_MODEL_FILES | ALLOWED_DISTILBERT_FILES:
            return path
        if path.parts[1] == "distilbert_pilot":
            raise ValueError("Pilot and training checkpoint files are not deployable.")
        if path.parts[1] == "distilbert":
            raise ValueError("Model archive contains an unsupported DistilBERT file.")
        raise ValueError("Model archive contains an unsupported model file.")
    if path.as_posix() == "data/processed/tfidf_pipeline.joblib":
        return path
    raise ValueError("Model archive contains a file outside the allowed artifact paths.")


def install_model_archive(
    archive_path: str | Path,
    destination_root: str | Path = PROJECT_ROOT,
) -> list[str]:
    """Validate an artifact zip completely before installing any of its files."""
    root = Path(destination_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="factora-models-", dir=root) as temp_dir:
        staging = Path(temp_dir)
        seen: set[str] = set()
        extracted_bytes = 0
        distilbert_files: set[str] = set()

        with zipfile.ZipFile(archive_path) as archive:
            for item in archive.infolist():
                if item.is_dir():
                    continue
                relative_path = _safe_archive_path(item.filename).as_posix()
                if relative_path in seen:
                    raise ValueError("Model archive contains duplicate file paths.")
                seen.add(relative_path)
                if S_ISLNK(item.external_attr >> 16):
                    raise ValueError("Model archive must not contain symbolic links.")
                extracted_bytes += item.file_size
                if extracted_bytes > MAX_EXTRACTED_BYTES:
                    raise ValueError("Model archive exceeds the expanded size limit.")
                if relative_path.startswith("models/distilbert/"):
                    distilbert_files.add(relative_path)

            if not CLASSICAL_MODEL_FILES.issubset(seen):
                raise ValueError(
                    "Model archive must include all three classical model pipelines."
                )
            if distilbert_files:
                if not DISTILBERT_REQUIRED_FILES.issubset(distilbert_files):
                    raise ValueError("Model archive contains an incomplete DistilBERT model.")
                if not distilbert_files.issubset(ALLOWED_DISTILBERT_FILES):
                    raise ValueError("Model archive contains an unsupported DistilBERT file.")
            if (
                os.getenv("ENABLE_DISTILBERT", "").strip().lower()
                in {"1", "true", "yes", "on"}
                and not distilbert_files
            ):
                raise ValueError(
                    "ENABLE_DISTILBERT requires a complete DistilBERT model in the archive."
                )

            for item in archive.infolist():
                if item.is_dir():
                    continue
                relative_path = _safe_archive_path(item.filename)
                staged_path = staging.joinpath(*relative_path.parts)
                staged_path.parent.mkdir(parents=True, exist_ok=True)
                copied = 0
                with archive.open(item) as source, staged_path.open("wb") as target:
                    while True:
                        chunk = source.read(1024 * 1024)
                        if not chunk:
                            break
                        copied += len(chunk)
                        if copied > item.file_size:
                            raise ValueError("Model archive entry exceeded its declared size.")
                        target.write(chunk)
                if copied != item.file_size:
                    raise ValueError("Model archive entry size did not match its directory.")

        for relative_path in sorted(seen):
            staged_path = staging.joinpath(*PurePosixPath(relative_path).parts)
            target_path = root.joinpath(*PurePosixPath(relative_path).parts)
            target_path.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staged_path, target_path)
    return sorted(seen)


def _download_archive(url: str, expected_sha256: str, destination: Path) -> None:
    _validate_artifact_url(url)
    if not re.fullmatch(r"[a-fA-F0-9]{64}", expected_sha256):
        raise ValueError("MODEL_ARTIFACT_SHA256 must be a 64-character SHA-256 digest.")
    token = os.getenv("MODEL_ARTIFACT_BEARER_TOKEN", "").strip()
    digest = hashlib.sha256()
    total_bytes = 0
    original = urlsplit(url)
    current_url = url
    try:
        for redirect_count in range(MAX_DOWNLOAD_REDIRECTS + 1):
            current = urlsplit(current_url)
            same_origin = (
                current.scheme == original.scheme
                and current.hostname == original.hostname
                and current.port == original.port
            )
            headers = (
                {"Authorization": f"Bearer {token}"}
                if token and same_origin
                else {}
            )
            with requests.get(
                current_url,
                headers=headers,
                stream=True,
                timeout=(15, 120),
                allow_redirects=False,
            ) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("Location")
                    if not location or redirect_count == MAX_DOWNLOAD_REDIRECTS:
                        raise RuntimeError("Model artifact redirect limit exceeded.")
                    redirected_url = urljoin(current_url, location)
                    _validate_redirect_url(redirected_url)
                    current_url = redirected_url
                    continue
                if response.status_code != 200:
                    raise RuntimeError(
                        "Model artifact server returned a non-success status."
                    )
                content_length = response.headers.get("Content-Length")
                if content_length and int(content_length) > MAX_ARCHIVE_BYTES:
                    raise RuntimeError(
                        "Model artifact exceeds the download size limit."
                    )
                with destination.open("wb") as output:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if not chunk:
                            continue
                        total_bytes += len(chunk)
                        if total_bytes > MAX_ARCHIVE_BYTES:
                            raise RuntimeError(
                                "Model artifact exceeds the download size limit."
                            )
                        digest.update(chunk)
                        output.write(chunk)
                break
    except (requests.RequestException, OSError, ValueError):
        raise RuntimeError("Could not securely download the model artifact.") from None
    if digest.hexdigest().lower() != expected_sha256.lower():
        raise RuntimeError("Model artifact SHA-256 verification failed.")


def download_configured_models() -> list[str]:
    url = os.getenv("MODEL_ARTIFACT_URL", "").strip()
    checksum = os.getenv("MODEL_ARTIFACT_SHA256", "").strip()
    if not url and not checksum:
        if os.getenv("MODEL_ARTIFACT_REQUIRED", "").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }:
            raise RuntimeError(
                "Production requires MODEL_ARTIFACT_URL and MODEL_ARTIFACT_SHA256."
            )
        print(
            "Model artifact download skipped: MODEL_ARTIFACT_URL and "
            "MODEL_ARTIFACT_SHA256 are not configured.",
            file=sys.stderr,
        )
        return []
    if not url or not checksum:
        raise RuntimeError(
            "Configure both MODEL_ARTIFACT_URL and MODEL_ARTIFACT_SHA256."
        )

    with tempfile.TemporaryDirectory(prefix="factora-download-") as temp_dir:
        archive_path = Path(temp_dir) / "models.zip"
        _download_archive(url, checksum, archive_path)
        return install_model_archive(archive_path)


if __name__ == "__main__":
    try:
        installed = download_configured_models()
    except (RuntimeError, ValueError, zipfile.BadZipFile) as error:
        print(f"Model artifact setup failed: {error}", file=sys.stderr)
        raise SystemExit(1) from None
    if installed:
        print(f"Installed {len(installed)} verified model artifact files.")
