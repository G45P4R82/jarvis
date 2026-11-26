"""
Auto-discovery do homelab: varre tailscale, docker, k3s e arquivos locais.
Gera inventory.suggested.yaml para o usuário revisar e salvar como inventory.yaml.

Regras de segurança:
  - Qualquer linha que bata regex de credencial é REJEITADA inteira (nem registrada).
  - Nunca lê conteúdo de .env, .secret, auth.json, etc.
  - Nunca emite senhas, tokens, API keys no inventário.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import yaml


# Padrões para rejeitar linhas com credencial
CRED_RE = re.compile(
    r"(password|senha|token|secret|api[_-]?key|bearer|pwd|auth[_-]?token|private[_-]?key)\s*[:=]",
    re.IGNORECASE,
)

SKIP_FILES = re.compile(r"(\.env|\.secret|auth\.json|credentials|\.key|\.pem)$", re.IGNORECASE)


def _redact(text: str) -> str:
    """Mascara qualquer trecho que pareça credencial."""
    out_lines = []
    for ln in text.splitlines():
        if CRED_RE.search(ln):
            continue  # descarta linha inteira
        out_lines.append(ln)
    return "\n".join(out_lines)


def _sh(args, timeout=10):
    try:
        return subprocess.check_output(args, timeout=timeout,
                                       stderr=subprocess.DEVNULL).decode()
    except Exception:
        return ""


def discover_tailscale() -> list[dict]:
    out = _sh(["tailscale", "status", "--json"], timeout=6)
    if not out:
        return []
    try:
        data = json.loads(out)
    except Exception:
        return []
    hosts = []
    self_node = data.get("Self", {})
    if self_node:
        hosts.append({
            "name": self_node.get("HostName"),
            "tailscale_ip": (self_node.get("TailscaleIPs") or [None])[0],
            "role": "self",
            "expected_status": "online",
        })
    for _, p in (data.get("Peer") or {}).items():
        hosts.append({
            "name": p.get("HostName"),
            "tailscale_ip": (p.get("TailscaleIPs") or [None])[0],
            "os": p.get("OS", ""),
            "expected_status": "online" if p.get("Online") else "offline",
        })
    return hosts


def discover_docker() -> list[dict]:
    out = _sh(["docker", "ps", "-a", "--format",
               "{{.Names}}\t{{.Image}}\t{{.Ports}}"], timeout=10)
    if not out:
        return []
    services = []
    for line in out.strip().splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        name, image = parts[0], parts[1]
        ports = parts[2] if len(parts) > 2 else ""
        # extrai primeira porta externa
        port_m = re.search(r":(\d+)->", ports)
        services.append({
            "name": name,
            "image": image,
            "ports_exposed": port_m.group(1) if port_m else None,
            "kind": "docker",
        })
    return services


def discover_k3s() -> dict:
    out = _sh(["kubectl", "get", "nodes", "-o", "json"], timeout=10)
    if not out:
        return {}
    try:
        data = json.loads(out)
    except Exception:
        return {}
    nodes = [n["metadata"]["name"] for n in data.get("items", [])]
    return {
        "k3s-cluster": {
            "site": "home",
            "kubeconfig": "~/.kube/config",
            "nodes_expected": nodes,
            "kind": "orchestrator",
        }
    }


def discover_compose_files(root: str = "~/Homelab") -> list[str]:
    root_p = Path(os.path.expanduser(root))
    if not root_p.exists():
        return []
    results = []
    for yml in root_p.rglob("docker-compose.yml"):
        # ignora .venv e similares
        if any(skip in yml.parts for skip in (".venv", "node_modules", ".git")):
            continue
        try:
            text = _redact(yml.read_text(errors="ignore"))
            # lista serviços do compose
            try:
                d = yaml.safe_load(text)
                svcs = list((d or {}).get("services", {}).keys()) if isinstance(d, dict) else []
            except Exception:
                svcs = []
            results.append({
                "compose_file": str(yml),
                "services": svcs,
            })
        except Exception:
            continue
    return results


def build_inventory() -> dict:
    inv = {
        "generated_by": "jarvis-discover",
        "generated_at": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
        "sites": {
            "home": {"description": "auto-discovered"},
        },
        "hosts": [],
        "services": {},
        "docker_containers": [],
        "compose_projects": [],
        "routines": {
            "morning_briefing": {
                "description": "Morning report: tailnet, services, camera events, weather",
                "hint": "Call tailscale_status, check_services_up, frigate_events(after_hours=12), weather.",
            },
            "security_check": {
                "description": "Security sweep: unknown hosts, expiring certs, down services",
                "hint": "Call network_hosts, check_services_up, check_ssl_cert for public domains.",
            },
            "cluster_status": {
                "description": "k3s cluster health",
                "hint": "Call k8s_nodes and k8s_pods(only_bad=true).",
            },
        },
    }

    # Tailscale hosts
    print("[discover] tailscale…")
    inv["hosts"] = discover_tailscale()

    # Docker containers
    print("[discover] docker…")
    inv["docker_containers"] = discover_docker()

    # k3s
    print("[discover] k3s…")
    inv["services"].update(discover_k3s())

    # Compose
    print("[discover] docker-compose files…")
    inv["compose_projects"] = discover_compose_files()

    # Defaults seguros pra prometheus/grafana/mqtt locais
    local_ports = {int(c["ports_exposed"]): c["name"]
                   for c in inv["docker_containers"]
                   if c.get("ports_exposed")}
    if 9090 in local_ports or any("prometheus" in c["name"].lower() for c in inv["docker_containers"]):
        inv["services"]["prometheus"] = {
            "site": "home", "url": "http://127.0.0.1:9090",
            "health_path": "/-/healthy", "kind": "monitoring",
        }
    if 3000 in local_ports or any("grafana" in c["name"].lower() for c in inv["docker_containers"]):
        inv["services"]["grafana"] = {
            "site": "home", "url": "http://127.0.0.1:3000",
            "health_path": "/api/health", "kind": "monitoring",
        }
    if 1883 in local_ports or any("mqtt" in c["name"].lower() or "mosquito" in c["name"].lower()
                                   for c in inv["docker_containers"]):
        inv["services"]["mqtt"] = {
            "site": "home", "host": "localhost", "port": 1883,
            "topics_watch": ["#"], "kind": "messaging",
        }

    return inv


def main():
    inv = build_inventory()
    out_path = Path(__file__).resolve().parent / "inventory.suggested.yaml"
    with open(out_path, "w") as f:
        f.write("# AUTO-GENERATED by jarvis-discover. Review, edit, and save as inventory.yaml.\n")
        f.write("# This file is gitignored.\n\n")
        yaml.safe_dump(inv, f, default_flow_style=False, sort_keys=False,
                       allow_unicode=True)

    print(f"\n[discover] ✅ gerado: {out_path}")
    print(f"           hosts tailnet : {len(inv['hosts'])}")
    print(f"           docker        : {len(inv['docker_containers'])}")
    print(f"           services      : {len(inv['services'])}")
    print(f"           compose files : {len(inv['compose_projects'])}")
    print(f"\nRevise e renomeie para inventory.yaml quando estiver feliz:")
    print(f"           mv {out_path} {out_path.parent / 'inventory.yaml'}")


if __name__ == "__main__":
    main()
