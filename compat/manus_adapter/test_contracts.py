from __future__ import annotations

import pytest

from .contracts import (
    ContractError,
    hermes_artifact_headers,
    normalize_session_history,
    parse_upload_completion,
    parse_upload_init,
)


def test_upload_init_normalizes_observed_aliases() -> None:
    upload = parse_upload_init({"fileName": " report.pdf ", "mime": "application/pdf", "size": "12"})
    assert upload.filename == "report.pdf"
    assert upload.content_type == "application/pdf"
    assert upload.size == 12
    assert hermes_artifact_headers(upload) == {
        "content-type": "application/pdf",
        "x-artifact-filename": "report.pdf",
    }


def test_upload_completion_accepts_observed_cdn_url() -> None:
    result = parse_upload_completion({"uploadId": "u-1", "cdnUrl": "https://cdn.example/u-1"})
    assert result.upload_id == "u-1"
    assert result.cdn_url.endswith("u-1")


def test_upload_completion_rejects_missing_identity_and_url() -> None:
    with pytest.raises(ContractError):
        parse_upload_completion({"cdnUrl": "https://cdn.example/u-1"})
    with pytest.raises(ContractError):
        parse_upload_completion({"uploadId": "u-1"})


def test_session_history_keeps_observed_fields_and_defaults_segments() -> None:
    result = normalize_session_history({"maxEffort": "high", "startSegmentEndpoint": "a"})
    assert result == {"maxEffort": "high", "startSegmentEndpoint": "a", "segmentEndpoints": []}


def test_session_history_rejects_non_list_segments() -> None:
    with pytest.raises(ContractError):
        normalize_session_history({"segmentEndpoints": {"bad": True}})


def test_upload_rejects_control_characters() -> None:
    with pytest.raises(ContractError):
        parse_upload_init({"filename": "bad\nname.txt"})
