"""
Unitários do caminho de streaming do ask_llm (OpenAI/Azure).

Cobrimos o parser de SSE sem rede: monkeypatch de `requests.post` retornando
uma resposta fake cujo `iter_lines` produz exatamente os bytes que um
servidor OpenAI/Azure devolve.

Casos:
  - stream completo com vários chunks → concatena, chama on_token, retorna texto
  - [DONE] encerra cedo, resto é ignorado
  - linhas vazias e sem "data: " são ignoradas (keep-alive)
  - chunk sem content (role-only) não quebra
  - resposta HTTP 4xx vira RuntimeError
  - sem on_token, cai no caminho non-stream (NÃO envia stream=True)
"""
import json
from contextlib import contextmanager

import pytest
import requests  # garante presença; o fallback silencioso seria sem isso

import voice_core as vc


def _cfg_openai():
    return {
        "llm": {
            "provider": "openai",
            "model": "gpt-test",
            "api_key": "sk-dummy",
            "base_url": "https://example.test/v1",
            "system_prompt": "você é útil",
            "max_tokens": 50,
        },
        "tools": {"enabled": False},
    }


class _FakeResp:
    def __init__(self, lines, status_code=200, text=""):
        self._lines = lines
        self.status_code = status_code
        self.text = text

    def iter_lines(self, decode_unicode=False):
        for ln in self._lines:
            yield ln

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _sse_chunk(content):
    return "data: " + json.dumps({
        "choices": [{"delta": {"content": content}, "index": 0}]
    })


def test_stream_concatenates_and_calls_on_token(monkeypatch):
    seen = []
    lines = [
        _sse_chunk("Olá"),
        "",                           # keep-alive
        "data: {\"choices\":[{\"delta\":{\"role\":\"assistant\"}}]}",  # role-only
        _sse_chunk(", "),
        _sse_chunk("mundo!"),
        "data: [DONE]",
        _sse_chunk("ignorado"),       # depois de DONE, não deve contar
    ]

    def fake_post(url, headers=None, json=None, stream=None, timeout=None):
        assert json.get("stream") is True
        return _FakeResp(lines)

    monkeypatch.setattr(requests, "post", fake_post)

    out = vc.ask_llm(
        "oi", _cfg_openai(),
        on_token=lambda t: seen.append(t),
    )
    assert out == "Olá, mundo!"
    assert "".join(seen) == "Olá, mundo!"


def test_stream_http_error_raises(monkeypatch):
    def fake_post(url, headers=None, json=None, stream=None, timeout=None):
        return _FakeResp([], status_code=500, text="server broke")

    monkeypatch.setattr(requests, "post", fake_post)

    with pytest.raises(RuntimeError, match="HTTP 500"):
        vc.ask_llm("oi", _cfg_openai(), on_token=lambda t: None)


def test_without_on_token_does_not_request_stream(monkeypatch):
    """
    Sem on_token, o caminho de streaming NÃO é usado (mantém compat com
    tool-calls). Verificamos que requests.post não é chamado e que o
    caminho urllib é usado.
    """
    called = {"stream": False, "urllib": False}

    def fake_post(*a, **kw):
        called["stream"] = True
        raise AssertionError("não devia usar streaming sem on_token")

    monkeypatch.setattr(requests, "post", fake_post)

    class _URLResp:
        def __init__(self, body):
            self._body = body
        def read(self):
            return self._body
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    import urllib.request
    def fake_urlopen(req, timeout=None):
        called["urllib"] = True
        body = json.dumps({
            "choices": [{
                "message": {"role": "assistant", "content": "resposta sem stream"},
                "finish_reason": "stop",
            }]
        }).encode()
        return _URLResp(body)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    out = vc.ask_llm("oi", _cfg_openai())  # sem on_token
    assert out == "resposta sem stream"
    assert called["urllib"] is True
    assert called["stream"] is False
