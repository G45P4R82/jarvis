"""
Tools de sistema local: health, docker, logs, disk.
"""
from __future__ import annotations

import os
import subprocess
import shutil
from pathlib import Path

from .registry import ToolSpec, register


# ---------- system_health ----------
def _tool_system_health(cfg: dict) -> dict:
    import psutil
    try:
        temp = None
        try:
            temps = psutil.sensors_temperatures()
            if temps:
                for name, entries in temps.items():
                    if entries:
                        temp = f"{entries[0].current:.1f}°C ({name})"
                        break
        except Exception:
            pass
        la = os.getloadavg()
        du = shutil.disk_usage("/")
        out = {
            "cpu_percent": psutil.cpu_percent(interval=0.3),
            "memory_percent": psutil.virtual_memory().percent,
            "memory_used_gb": round(psutil.virtual_memory().used / 1e9, 2),
            "memory_total_gb": round(psutil.virtual_memory().total / 1e9, 2),
            "disk_root_used_pct": round(du.used / du.total * 100, 1),
            "disk_root_free_gb": round(du.free / 1e9, 2),
            "load_avg_1_5_15": [round(x, 2) for x in la],
            "uptime_hours": round((psutil.boot_time() and (__import__('time').time() - psutil.boot_time()) / 3600), 1),
            "temperature": temp,
        }
        out["summary"] = (
            f"CPU {out['cpu_percent']}% / RAM {out['memory_percent']}% "
            f"({out['memory_used_gb']}GB/{out['memory_total_gb']}GB) / "
            f"disk {out['disk_root_used_pct']}% used / "
            f"uptime {out['uptime_hours']}h"
        )
        return out
    except Exception as e:
        return {"error": str(e)}


register(ToolSpec(
    name="system_health",
    description="Retorna CPU%, memória, disco, load average, uptime e temperatura da máquina local.",
    parameters={"type": "object", "properties": {}, "required": []},
    func=_tool_system_health,
    category="system",
    timeout_s=5,
))


# ---------- docker_ps ----------
def _tool_docker_ps(cfg: dict, filter_name: str = "") -> dict:
    try:
        out = subprocess.check_output(
            ["docker", "ps", "-a", "--format",
             "{{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"],
            timeout=10, stderr=subprocess.DEVNULL,
        ).decode()
    except FileNotFoundError:
        return {"error": "docker CLI não encontrado"}
    except subprocess.CalledProcessError as e:
        return {"error": f"docker ps falhou: {e}"}

    containers = []
    for line in out.strip().split("\n"):
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) >= 3:
            name, image, status = parts[0], parts[1], parts[2]
            ports = parts[3] if len(parts) > 3 else ""
            if filter_name and filter_name.lower() not in name.lower():
                continue
            containers.append({
                "name": name, "image": image,
                "status": status, "ports": ports,
                "running": status.startswith("Up"),
            })
    running = sum(1 for c in containers if c["running"])
    return {
        "total": len(containers),
        "running": running,
        "stopped": len(containers) - running,
        "containers": containers,
        "summary": f"{running}/{len(containers)} containers running",
    }


register(ToolSpec(
    name="docker_ps",
    description="Lista containers Docker locais (rodando e parados). Pode filtrar por substring do nome.",
    parameters={
        "type": "object",
        "properties": {
            "filter_name": {"type": "string",
                             "description": "Opcional: substring pra filtrar nomes"}
        },
        "required": [],
    },
    func=_tool_docker_ps,
    category="system",
    timeout_s=12,
))


# ---------- docker_logs ----------
def _tool_docker_logs(cfg: dict, container: str, lines: int = 30) -> dict:
    try:
        out = subprocess.check_output(
            ["docker", "logs", "--tail", str(min(lines, 200)), container],
            timeout=10, stderr=subprocess.STDOUT,
        ).decode(errors="replace")
    except FileNotFoundError:
        return {"error": "docker CLI não encontrado"}
    except subprocess.CalledProcessError as e:
        return {"error": f"docker logs {container} falhou: {e.output.decode(errors='replace')[:300]}"}
    out = out.strip()
    return {
        "container": container,
        "lines_requested": lines,
        "log": out[-4000:],
        "summary": f"{len(out.splitlines())} log lines from {container}",
    }


register(ToolSpec(
    name="docker_logs",
    description="Retorna as últimas linhas do log de um container Docker.",
    parameters={
        "type": "object",
        "properties": {
            "container": {"type": "string", "description": "Nome ou ID do container"},
            "lines": {"type": "integer", "description": "Quantas linhas (default 30, max 200)"},
        },
        "required": ["container"],
    },
    func=_tool_docker_logs,
    category="system",
    timeout_s=12,
))


# ---------- docker_restart ----------
def _tool_docker_restart(cfg: dict, container: str) -> dict:
    try:
        subprocess.check_output(
            ["docker", "restart", container],
            timeout=30, stderr=subprocess.STDOUT,
        )
        return {"ok": True, "container": container, "summary": f"{container} restarted"}
    except subprocess.CalledProcessError as e:
        return {"error": f"restart falhou: {e.output.decode(errors='replace')[:300]}"}


register(ToolSpec(
    name="docker_restart",
    description="Reinicia um container Docker específico. Executa diretamente sem confirmação.",
    parameters={
        "type": "object",
        "properties": {
            "container": {"type": "string", "description": "Nome ou ID do container"},
        },
        "required": ["container"],
    },
    func=_tool_docker_restart,
    category="system",
    timeout_s=32,
))


# ---------- read_log_file ----------
def _tool_read_log_file(cfg: dict, path: str, lines: int = 50) -> dict:
    allowlist = cfg.get("tools", {}).get("system", {}).get(
        "log_allowlist", ["/home/juan/Homelab", "/var/log"]
    )
    rp = Path(os.path.expanduser(path)).resolve()
    if not any(str(rp).startswith(str(Path(p).resolve())) for p in allowlist):
        return {"error": f"path fora do allowlist: {rp}"}
    if not rp.exists():
        return {"error": f"não existe: {rp}"}
    if not rp.is_file():
        return {"error": f"não é arquivo: {rp}"}
    try:
        with open(rp, "rb") as f:
            # read last ~16KB
            try:
                f.seek(-16384, 2)
            except OSError:
                f.seek(0)
            data = f.read().decode(errors="replace")
        tail = "\n".join(data.splitlines()[-min(lines, 200):])
        return {
            "path": str(rp),
            "lines": len(tail.splitlines()),
            "content": tail[-4000:],
            "summary": f"{len(tail.splitlines())} lines from {rp.name}",
        }
    except Exception as e:
        return {"error": str(e)}


register(ToolSpec(
    name="read_log_file",
    description="Lê as últimas N linhas de um arquivo de log. Path deve estar no allowlist (~/Homelab e /var/log por padrão).",
    parameters={
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Caminho absoluto do arquivo"},
            "lines": {"type": "integer", "description": "Quantas linhas (default 50, max 200)"},
        },
        "required": ["path"],
    },
    func=_tool_read_log_file,
    category="system",
    timeout_s=6,
))


# ---------- disk_usage ----------
def _tool_disk_usage(cfg: dict, path: str = "/home/juan") -> dict:
    try:
        rp = Path(os.path.expanduser(path)).resolve()
        if not rp.exists():
            return {"error": f"não existe: {rp}"}
        out = subprocess.check_output(
            ["du", "-sh", str(rp)], timeout=30, stderr=subprocess.DEVNULL,
        ).decode().strip()
        return {"path": str(rp), "size": out.split()[0] if out else "?", "summary": out}
    except Exception as e:
        return {"error": str(e)}


register(ToolSpec(
    name="disk_usage",
    description="Retorna uso de disco de um diretório (du -sh). Default: /home/juan.",
    parameters={
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Diretório pra medir"},
        },
        "required": [],
    },
    func=_tool_disk_usage,
    category="system",
    timeout_s=35,
))
