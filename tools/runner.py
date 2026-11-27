"""
Tool runner: valida args, executa com timeout, logga, retorna resultado como string.
"""
from __future__ import annotations

import concurrent.futures
import json
import time
import traceback
from pathlib import Path
from typing import Any

from . import registry


# Log de todas as tool calls
_LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
_LOG_DIR.mkdir(parents=True, exist_ok=True)
TOOL_LOG = _LOG_DIR / "tools.log"


def _append_log(entry: dict):
    try:
        with open(TOOL_LOG, "a") as f:
            f.write(json.dumps(entry, default=str, ensure_ascii=False) + "\n")
    except Exception:
        pass


def run_tool(name: str, args: dict, cfg: dict,
             on_start=None, on_end=None) -> dict:
    """
    Executa 1 tool. Retorna dict:
        {"ok": bool, "tool": name, "args": args, "result": any, "error": str|None, "duration_s": float}
    """
    spec = registry.get(name)
    started = time.time()
    if on_start:
        try: on_start(name, args)
        except Exception: pass

    if spec is None:
        res = {"ok": False, "tool": name, "args": args,
               "result": None, "error": f"Tool desconhecida: {name}",
               "duration_s": 0.0}
        _append_log({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), **res})
        if on_end:
            try: on_end(name, res)
            except Exception: pass
        return res

    timeout = spec.timeout_s
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=1,
                                               thread_name_prefix=f"tool-{name}")
    try:
        future = ex.submit(spec.func, cfg=cfg, **(args or {}))
        try:
            result = future.result(timeout=timeout)
            res = {"ok": True, "tool": name, "args": args,
                   "result": result, "error": None,
                   "duration_s": round(time.time() - started, 3)}
        except concurrent.futures.TimeoutError:
            res = {"ok": False, "tool": name, "args": args,
                   "result": None, "error": f"timeout após {timeout}s",
                   "duration_s": timeout}
        except Exception as e:
            res = {"ok": False, "tool": name, "args": args,
                   "result": None,
                   "error": f"{type(e).__name__}: {e}",
                   "duration_s": round(time.time() - started, 3)}
    except Exception as e:
        res = {"ok": False, "tool": name, "args": args,
               "result": None, "error": f"runner: {e}",
               "duration_s": round(time.time() - started, 3)}
    finally:
        # Não esperar a thread lenta: abandonamos para não bloquear o loop de voz.
        # A thread vira daemon implícito do processo e termina sozinha quando a func retornar.
        ex.shutdown(wait=False)

    _append_log({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), **res})
    if on_end:
        try: on_end(name, res)
        except Exception: pass
    return res


def result_to_llm_content(res: dict) -> str:
    """Formata o resultado da tool pra enviar de volta ao LLM como 'tool' message."""
    if res["ok"]:
        payload = res["result"]
        if isinstance(payload, (dict, list)):
            return json.dumps(payload, ensure_ascii=False, default=str)[:8000]
        return str(payload)[:8000]
    else:
        return json.dumps({"error": res["error"]}, ensure_ascii=False)


def summarize_for_ui(res: dict) -> str:
    """Resumo curto da tool call pra mostrar no transcript (linha SYS)."""
    status = "✓" if res["ok"] else "✗"
    args_short = ""
    if res["args"]:
        try:
            args_short = " " + ", ".join(f"{k}={v}" for k, v in res["args"].items())[:60]
        except Exception:
            args_short = ""
    tail = ""
    if res["ok"]:
        payload = res["result"]
        if isinstance(payload, dict) and "summary" in payload:
            tail = f" → {payload['summary'][:80]}"
        elif isinstance(payload, list):
            tail = f" → {len(payload)} items"
        elif isinstance(payload, str):
            tail = f" → {payload[:80]}"
    else:
        tail = f" → {res['error'][:80]}"
    return f"{status} {res['tool']}{args_short}{tail} ({res['duration_s']}s)"
