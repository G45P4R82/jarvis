"""
Unitários do caminho OpenAI/Azure de ask_llm em modo streaming.
Mocka `requests.post` para emitir uma sequência SSE controlada e verifica:
- on_token é chamado para cada delta não-vazio.
- [DONE] encerra limpo.
- JSON malformado é ignorado.
- HTTP 4xx/5xx vira RuntimeError.
- Resposta sem tokens volta string vazia (não trava).
"""
import json
from unittest.mock import patch, MagicMock
import pytest
import voice_core as vc


BASE_CFG = {
    "llm": {
        "provider": "openai_azure",
        "model": "x",
        "base_url": "https://example.test/v1",
        "api_key": "sk-fake",
        "system_prompt": "s",
        "max_tokens": 200,
    },
    "tools": {"enabled": False},
}


def _sse_response(lines, status=200):
    r = MagicMock()
    r.status_code = status
    r.text = "mock-error-body"
    r.iter_lines = MagicMock(return_value=iter(lines))
    r.__enter__ = MagicMock(return_value=r)
    r.__exit__ = MagicMock(return_value=False)
    return r


def _delta(content):
    return "data: " + json.dumps({"choices": [{"delta": {"content": content}}]})


def test_stream_delivers_tokens_in_order():
    tokens_got = []
    lines = [_delta("Olá "), _delta("mundo."), "data: [DONE]"]
    with patch("requests.post", return_value=_sse_response(lines)):
        out = vc.ask_llm("oi", BASE_CFG, on_token=tokens_got.append)
    assert tokens_got == ["Olá ", "mundo."]
    assert "Olá " in out and "mundo." in out


def test_stream_handles_done_and_blank_lines():
    tokens_got = []
    lines = ["", _delta("a"), "", _delta("b"), "data: [DONE]"]
    with patch("requests.post", return_value=_sse_response(lines)):
        vc.ask_llm("oi", BASE_CFG, on_token=tokens_got.append)
    assert tokens_got == ["a", "b"]


def test_stream_ignores_malformed_json():
    tokens_got = []
    lines = ["data: {not json", _delta("ok"), "data: [DONE]"]
    with patch("requests.post", return_value=_sse_response(lines)):
        vc.ask_llm("oi", BASE_CFG, on_token=tokens_got.append)
    assert tokens_got == ["ok"]


def test_stream_ignores_empty_delta_content():
    tokens_got = []
    lines = [
        "data: " + json.dumps({"choices": [{"delta": {}}]}),
        _delta("x"),
        "data: [DONE]",
    ]
    with patch("requests.post", return_value=_sse_response(lines)):
        vc.ask_llm("oi", BASE_CFG, on_token=tokens_got.append)
    assert tokens_got == ["x"]


def test_stream_http_error_raises():
    lines = ["data: irrelevant"]
    with patch("requests.post", return_value=_sse_response(lines, status=503)):
        with pytest.raises(RuntimeError, match="HTTP 503"):
            vc.ask_llm("oi", BASE_CFG, on_token=lambda t: None)


def test_stream_empty_response_returns_empty_string():
    tokens_got = []
    lines = ["data: [DONE]"]
    with patch("requests.post", return_value=_sse_response(lines)):
        out = vc.ask_llm("oi", BASE_CFG, on_token=tokens_got.append)
    assert tokens_got == []
    assert out == ""
