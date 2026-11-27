"""
Unitários de tools/runner.py.
Cobertura: tool desconhecida, execução ok, exceção, timeout, log escrito.
"""
import json
import time
import pytest
from tools import registry, runner


@pytest.fixture(autouse=True)
def _isolate_registry():
    """Salva e restaura o registro global para não vazar entre testes."""
    saved = dict(registry._REGISTRY)
    registry._REGISTRY.clear()
    yield
    registry._REGISTRY.clear()
    registry._REGISTRY.update(saved)


def _reg(name, func, timeout=15.0):
    registry.register(registry.ToolSpec(
        name=name, description="t", parameters={}, func=func, timeout_s=timeout,
    ))


def test_unknown_tool_returns_error():
    res = runner.run_tool("nao-existe", {}, cfg={})
    assert res["ok"] is False
    assert "desconhecida" in res["error"].lower()
    assert res["result"] is None


def test_ok_tool_runs_and_returns_result():
    _reg("echo", lambda cfg, msg="": {"echo": msg})
    res = runner.run_tool("echo", {"msg": "hi"}, cfg={})
    assert res["ok"] is True
    assert res["result"] == {"echo": "hi"}
    assert res["error"] is None
    assert res["duration_s"] >= 0


def test_exception_captured():
    def boom(cfg): raise ValueError("estourou")
    _reg("boom", boom)
    res = runner.run_tool("boom", {}, cfg={})
    assert res["ok"] is False
    assert "ValueError" in res["error"]
    assert "estourou" in res["error"]


def test_timeout_returns_error():
    """O runner sinaliza timeout corretamente no payload."""
    def slow(cfg): time.sleep(0.3); return "late"
    _reg("slow", slow, timeout=0.05)
    res = runner.run_tool("slow", {}, cfg={})
    assert res["ok"] is False
    assert "timeout" in res["error"].lower()


def test_timeout_releases_quickly():
    """
    Regressão: antes o runner esperava a thread da tool terminar no __exit__
    do ThreadPoolExecutor, bloqueando o loop de voz. Corrigido com
    shutdown(wait=False) para abandonar a thread lenta.
    """
    def slow(cfg): time.sleep(0.5); return "late"
    _reg("slow", slow, timeout=0.05)
    t0 = time.perf_counter()
    runner.run_tool("slow", {}, cfg={})
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.2, f"runner bloqueou {elapsed:.2f}s além do timeout"


def test_callbacks_fire_on_start_and_end():
    _reg("echo", lambda cfg: "ok")
    starts, ends = [], []
    runner.run_tool("echo", {}, cfg={},
                    on_start=lambda n, a: starts.append(n),
                    on_end=lambda n, r: ends.append((n, r["ok"])))
    assert starts == ["echo"]
    assert ends == [("echo", True)]


def test_log_line_appended(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "TOOL_LOG", tmp_path / "tools.log")
    _reg("echo", lambda cfg, **kw: 42)
    runner.run_tool("echo", {"x": 1}, cfg={})
    content = (tmp_path / "tools.log").read_text().strip().splitlines()
    assert len(content) == 1
    entry = json.loads(content[0])
    assert entry["tool"] == "echo"
    assert entry["ok"] is True
