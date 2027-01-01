from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings
from app.services.gemini_service import (
    GeminiExtractionError,
    extract_with_gemini,
    test_gemini_connection as check_gemini_connection,
)


def _settings(**overrides) -> Settings:
    defaults = {
        "gemini_api_key": "fake-key-for-unit-test-12345",
        "gemini_model": "gemini-flash-latest",
        "gemini_connect_timeout_seconds": 5.0,
        "gemini_timeout_seconds": 20.0,
        "gemini_max_retries": 2,
    }
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)


def test_connection_retries_on_503_and_succeeds():
    resp_503 = httpx.Response(503, json={"error": {"message": "High demand"}})
    resp_200 = httpx.Response(
        200,
        json={
            "modelVersion": "gemini-3.5-flash-lite",
            "candidates": [{"content": {"parts": [{"text": "OK."}]}}],
        },
    )
    client_mock = MagicMock()
    client_mock.__enter__.return_value = client_mock
    client_mock.post.side_effect = [resp_503, resp_200]

    with patch("app.services.gemini_service.httpx.Client", return_value=client_mock), patch(
        "app.services.gemini_service.time.sleep"
    ) as sleep_mock:
        ok, latency, msg = check_gemini_connection(_settings())

    assert ok is True
    assert latency is not None
    assert "gemini-3.5-flash-lite" in msg
    assert client_mock.post.call_count == 2
    sleep_mock.assert_called_once()


def test_connection_fails_when_http_200_has_empty_parts():
    resp_empty = httpx.Response(
        200,
        json={"modelVersion": "gemini-3.8-flash", "candidates": [{"finishReason": "MAX_TOKENS", "content": {}}]},
    )
    client_mock = MagicMock()
    client_mock.__enter__.return_value = client_mock
    client_mock.post.return_value = resp_empty

    with patch("app.services.gemini_service.httpx.Client", return_value=client_mock):
        ok, _latency, msg = check_gemini_connection(_settings())

    assert ok is False
    assert "no usable text" in msg.lower()


def test_extraction_retries_read_timeout_and_redacts_key():
    s = _settings(gemini_max_retries=2)
    client_mock = MagicMock()
    client_mock.__enter__.return_value = client_mock
    client_mock.post.side_effect = httpx.ReadTimeout("timed out")

    with patch("app.services.gemini_service.httpx.Client", return_value=client_mock), patch(
        "app.services.gemini_service.time.sleep"
    ) as sleep_mock:
        with pytest.raises(GeminiExtractionError) as exc_info:
            extract_with_gemini("sample text", [], s)

    assert client_mock.post.call_count == 3
    assert [c.args[0] for c in sleep_mock.call_args_list] == [1.0, 2.0]
    assert "fake-key-for-unit-test-12345" not in str(exc_info.value)
    assert "read timeout" in str(exc_info.value).lower()
    assert "after 3 attempts" in str(exc_info.value).lower()
