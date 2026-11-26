"""
Tools de memória pessoal: remember / recall.
Armazena fatos em memory.jsonl (uma linha JSON por fato).
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from .registry import ToolSpec, register


def _memory_path(cfg: dict) -> Path:
    p = cfg.get("tools", {}).get("memory", {}).get("file", "./memory.jsonl")
    p = os.path.expanduser(p)
    pp = Path(p)
    if not pp.is_absolute():
        pp = Path(__file__).resolve().parent.parent / p
    pp.parent.mkdir(parents=True, exist_ok=True)
    return pp


# ---------- remember ----------
def _tool_remember(cfg: dict, fact: str, tags: list | None = None) -> dict:
    if not fact.strip():
        return {"error": "fato vazio"}
    entry = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "fact": fact.strip(),
        "tags": tags or [],
    }
    path = _memory_path(cfg)
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception as e:
        return {"error": str(e)}
    return {"ok": True, "stored": entry, "summary": f"lembrado: {fact[:80]}"}


register(ToolSpec(
    name="remember",
    description="Salva um fato na memória persistente (jsonl). Use quando o usuário pedir pra lembrar de algo.",
    parameters={
        "type": "object",
        "properties": {
            "fact": {"type": "string",
                      "description": "Frase curta descrevendo o fato a lembrar"},
            "tags": {"type": "array", "items": {"type": "string"},
                      "description": "Tags opcionais pra facilitar recall"},
        },
        "required": ["fact"],
    },
    func=_tool_remember,
    category="memory",
    timeout_s=3,
))


# ---------- recall ----------
def _tool_recall(cfg: dict, query: str = "", limit: int = 10, tag: str = "") -> dict:
    path = _memory_path(cfg)
    if not path.exists():
        return {"total": 0, "matches": [], "summary": "memória vazia"}
    entries = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    entries.append(json.loads(line))
                except Exception:
                    continue
    except Exception as e:
        return {"error": str(e)}

    q = query.lower().strip()
    # fuzzy: quebra em palavras e procura cada stem de >=4 chars
    q_terms = [w[:6] for w in q.split() if len(w) >= 3] if q else []
    matches = []
    for e in entries:
        text = e.get("fact", "").lower()
        tags = [t.lower() for t in e.get("tags", [])]
        all_text = text + " " + " ".join(tags)
        if q:
            # match se qualquer termo (prefixo) aparece
            ok_q = any(t in all_text for t in q_terms) or q in all_text
        else:
            ok_q = True
        ok_tag = (not tag) or (tag.lower() in tags)
        if ok_q and ok_tag:
            matches.append(e)
    matches = matches[-limit:]
    return {
        "total_stored": len(entries),
        "matches": matches,
        "summary": f"{len(matches)} matches (de {len(entries)} fatos)",
    }


register(ToolSpec(
    name="recall",
    description="Busca fatos salvos na memória. Filtro por substring e/ou tag.",
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string",
                       "description": "Substring pra buscar (vazio = todos)"},
            "tag": {"type": "string", "description": "Filtrar por tag específica"},
            "limit": {"type": "integer", "description": "Max resultados (default 10)"},
        },
        "required": [],
    },
    func=_tool_recall,
    category="memory",
    timeout_s=3,
))
