"""
Carrega inventory.yaml e gera briefing compacto para injetar no system prompt do LLM.
Nunca inclui credenciais (não existem no inventário por design).
"""
from __future__ import annotations

from pathlib import Path

import yaml


INVENTORY_PATH = Path(__file__).resolve().parent / "inventory.yaml"


def load_inventory() -> dict | None:
    if not INVENTORY_PATH.exists():
        return None
    try:
        with open(INVENTORY_PATH) as f:
            return yaml.safe_load(f)
    except Exception:
        return None


def build_briefing(max_chars: int = 2000) -> str:
    inv = load_inventory()
    if not inv:
        return ""

    lines = ["=== CONTEXTO DO HOMELAB (atualizado em " + str(inv.get("generated_at", "?")) + ") ==="]

    # sites
    sites = inv.get("sites", {})
    if sites:
        site_names = ", ".join(sites.keys())
        lines.append(f"Sites: {site_names}")

    # hosts tailnet
    hosts = inv.get("hosts", [])
    if hosts:
        online = sum(1 for h in hosts if h.get("expected_status") == "online")
        lines.append(f"Tailnet: {len(hosts)} hosts conhecidos ({online} esperados online).")
        # nomes principais
        primary = [h["name"] for h in hosts[:12] if h.get("name")]
        if primary:
            lines.append(f"  Principais: {', '.join(primary)}" + (f" (+{len(hosts)-12} outros)" if len(hosts) > 12 else ""))

    # serviços
    services = inv.get("services", {})
    if services:
        lines.append(f"Serviços conhecidos ({len(services)}):")
        for name, s in list(services.items())[:15]:
            kind = s.get("kind", "?")
            url = s.get("url") or (f"{s.get('host','')}:{s.get('port','')}" if s.get("host") else "")
            extras = []
            if "nodes_expected" in s and s["nodes_expected"]:
                extras.append(f"{len(s['nodes_expected'])} nodes")
            if "cameras_known" in s and s["cameras_known"]:
                extras.append(f"câmeras: {', '.join(s['cameras_known'])}")
            extras_s = f" [{', '.join(extras)}]" if extras else ""
            lines.append(f"  • {name} ({kind}): {url}{extras_s}")

    # containers locais
    containers = inv.get("docker_containers", [])
    if containers:
        running_names = [c["name"] for c in containers[:15]]
        lines.append(f"Containers Docker locais ({len(containers)}): {', '.join(running_names)}" +
                     (f" (+{len(containers)-15})" if len(containers) > 15 else ""))

    # projetos compose
    compose = inv.get("compose_projects", [])
    if compose:
        lines.append(f"Projetos docker-compose em ~/Homelab: {len(compose)}")

    # rotinas
    routines = inv.get("routines", {})
    if routines:
        lines.append("Rotinas (chamadas compostas) disponíveis:")
        for name, r in routines.items():
            lines.append(f"  • {name}: {r.get('description', '')}")
        lines.append("Quando o usuário pedir uma rotina pelo nome, siga a HINT dela e encadeie as tools.")

    lines.append("Use as tools para consultar status REAL desses recursos antes de responder.")

    out = "\n".join(lines)
    if len(out) > max_chars:
        out = out[:max_chars] + "\n[... briefing truncado ...]"
    return out


def build_routines_hint() -> str:
    """Retorna hints estruturados das rotinas pra expor ao LLM."""
    inv = load_inventory()
    if not inv:
        return ""
    r = inv.get("routines", {})
    if not r:
        return ""
    parts = []
    for name, spec in r.items():
        parts.append(f"ROTINA '{name}': {spec.get('hint', '').strip()}")
    return "\n".join(parts)


if __name__ == "__main__":
    print(build_briefing())
    print()
    print(build_routines_hint())
