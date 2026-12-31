import hashlib
import zipfile
from contextlib import nullcontext

import pytest

from backend.download_models import (
    CLASSICAL_MODEL_FILES,
    _download_archive,
    install_model_archive,
)


def _archive(path, files):
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)


def test_installs_complete_classical_model_bundle(tmp_path):
    archive_path = tmp_path / "models.zip"
    contents = {name: b"trained model" for name in CLASSICAL_MODEL_FILES}
    _archive(archive_path, contents)

    installed = install_model_archive(archive_path, tmp_path / "deployment")

    assert set(installed) == CLASSICAL_MODEL_FILES
    for name, content in contents.items():
        assert (tmp_path / "deployment" / name).read_bytes() == content


def test_rejects_archive_path_traversal_before_installing(tmp_path):
    archive_path = tmp_path / "models.zip"
    contents = {name: b"trained model" for name in CLASSICAL_MODEL_FILES}
    contents["models/../../outside.joblib"] = b"unsafe"
    _archive(archive_path, contents)

    with pytest.raises(ValueError, match="unsafe path"):
        install_model_archive(archive_path, tmp_path / "deployment")

    assert not (tmp_path / "outside.joblib").exists()


def test_download_requires_matching_sha256(monkeypatch, tmp_path):
    class Response:
        status_code = 200
        headers = {}

        def iter_content(self, chunk_size):
            assert chunk_size > 0
            return iter([b"model archive"])

    def fake_get(url, *, headers, stream, timeout, allow_redirects):
        assert url == "https://artifacts.example/models.zip"
        assert headers == {}
        assert stream is True
        assert timeout == (15, 120)
        assert allow_redirects is False
        return nullcontext(Response())

    monkeypatch.setattr("backend.download_models.requests.get", fake_get)
    destination = tmp_path / "artifact.zip"
    expected_digest = hashlib.sha256(b"model archive").hexdigest()

    _download_archive(
        "https://artifacts.example/models.zip",
        expected_digest,
        destination,
    )

    assert destination.read_bytes() == b"model archive"
    with pytest.raises(RuntimeError, match="SHA-256"):
        _download_archive(
            "https://artifacts.example/models.zip",
            "0" * 64,
            destination,
        )


def test_private_download_follows_https_redirect_without_forwarding_token(
    monkeypatch,
    tmp_path,
):
    class Response:
        def __init__(self, status_code, headers, body=b""):
            self.status_code = status_code
            self.headers = headers
            self.body = body

        def iter_content(self, chunk_size):
            assert chunk_size > 0
            return iter([self.body])

    responses = [
        nullcontext(
            Response(
                302,
                {"Location": "https://cdn.example/models.zip?temporary-signature=x"},
            )
        ),
        nullcontext(Response(200, {}, b"private model archive")),
    ]
    calls = []

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        return responses.pop(0)

    monkeypatch.setenv("MODEL_ARTIFACT_BEARER_TOKEN", "hf_private_token")
    monkeypatch.setattr("backend.download_models.requests.get", fake_get)
    destination = tmp_path / "private.zip"
    checksum = hashlib.sha256(b"private model archive").hexdigest()

    _download_archive(
        "https://huggingface.co/org/factora/resolve/abc123/models.zip",
        checksum,
        destination,
    )

    assert calls[0][1]["headers"] == {"Authorization": "Bearer hf_private_token"}
    assert calls[1][1]["headers"] == {}
    assert calls[0][1]["allow_redirects"] is False
    assert calls[1][1]["allow_redirects"] is False
    assert destination.read_bytes() == b"private model archive"


def test_private_download_rejects_http_redirect_without_logging_token(
    monkeypatch,
    tmp_path,
):
    response = nullcontext(
        type(
            "Response",
            (),
            {
                "status_code": 302,
                "headers": {"Location": "http://insecure.example/models.zip"},
            },
        )()
    )
    calls = []

    def fake_get(url, *, headers, stream, timeout, allow_redirects):
        calls.append((url, headers, stream, timeout, allow_redirects))
        return response

    monkeypatch.setenv("MODEL_ARTIFACT_BEARER_TOKEN", "hf_secret_value")
    monkeypatch.setattr("backend.download_models.requests.get", fake_get)

    with pytest.raises(RuntimeError) as error:
        _download_archive(
            "https://huggingface.co/org/factora/resolve/abc123/models.zip",
            "0" * 64,
            tmp_path / "private.zip",
        )

    assert calls == [
        (
            "https://huggingface.co/org/factora/resolve/abc123/models.zip",
            {"Authorization": "Bearer hf_secret_value"},
            True,
            (15, 120),
            False,
        )
    ]
    assert "hf_secret_value" not in str(error.value)


def test_distilbert_build_option_requires_distilbert_files(monkeypatch, tmp_path):
    archive_path = tmp_path / "models.zip"
    _archive(
        archive_path,
        {name: b"trained model" for name in CLASSICAL_MODEL_FILES},
    )
    monkeypatch.setenv("ENABLE_DISTILBERT", "true")

    with pytest.raises(ValueError, match="ENABLE_DISTILBERT"):
        install_model_archive(archive_path, tmp_path / "deployment")
