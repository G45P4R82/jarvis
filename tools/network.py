"""
Tools de rede: nmap, tailscale, ssl, services.
"""
from __future__ import annotations

import json
import socket
import ssl
import subprocess
import re
import urllib.request
import urllib.error
from datetime import datetime, timezone

from .registry import ToolSpec, register


# ---------- network_hosts ----------
def _tool_network_hosts(cfg: dict, cidr: str = "") -> dict:
    """Ping sweep com nmap -sn."""
    if not cidr:
        # tenta descobrir a LAN local
        try:
            out = subprocess.check_output(
                ["ip", "-o", "-4", "addr", "show", "scope", "global"],
                timeout=4,
            ).decode()
            for line in out.splitlines():
                m = re.search(r"inet\s+(\d+\.\d+\.\d+\.\d+)/(\d+)", line)
                if m and not m.group(1).startswith("172.") and not m.group(1).startswith("100."):
                    ip, pfx = m.group(1), int(m.group(2))
                    parts = ip.split(".")
                    # /24 fallback seguro
                    cidr = f"{parts[0]}.{parts[1]}.{parts[2]}.0/24"
                    break
        except Exception:
            pass
    if not cidr:
        return {"error": "nenhum CIDR fornecido e não foi possível detectar LAN"}

    # valida que é interna
    internal = cfg.get("tools", {}).get("network", {}).get(
        "internal_cidrs", ["192.168.0.0/16", "10.0.0.0/8", "100.64.0.0/10"]
    )
    import ipaddress
    try:
        net = ipaddress.ip_network(cidr, strict=False)
    except Exception as e:
        return {"error": f"CIDR inválido: {e}"}
    is_internal = any(net.subnet_of(ipaddress.ip_network(c)) for c in internal)
    if not is_internal:
        return {"error": f"{cidr} não está em internal_cidrs; recuse por segurança"}

    try:
        out = subprocess.check_output(
            ["nmap", "-sn", "-T4", "-n", "--max-rtt-timeout", "500ms", str(net)],
            timeout=45, stderr=subprocess.DEVNULL,
        ).decode()
    except FileNotFoundError:
        return {"error": "nmap não instalado"}
    except subprocess.TimeoutExpired:
        return {"error": "nmap timeout"}

    hosts = []
    current_ip = None
    for line in out.splitlines():
        m = re.search(r"Nmap scan report for (\S+)(?:\s*\((\d+\.\d+\.\d+\.\d+)\))?", line)
        if m:
            name_or_ip = m.group(1)
            ip = m.group(2) or name_or_ip
            hostname = name_or_ip if name_or_ip != ip else ""
            current_ip = ip
            hosts.append({"ip": ip, "hostname": hostname})
        if "Host is up" in line and current_ip:
            if hosts and hosts[-1]["ip"] == current_ip:
                hosts[-1]["up"] = True

    return {
        "cidr": str(net),
        "total_up": len(hosts),
        "hosts": hosts,
        "summary": f"{len(hosts)} hosts up in {net}",
    }


register(ToolSpec(
    name="network_hosts",
    description="Faz ping sweep em um CIDR interno (nmap -sn). Se não especificar CIDR, usa a LAN detectada. Só roda em redes 192.168/10/100.64.",
    parameters={
        "type": "object",
        "properties": {
            "cidr": {"type": "string",
                     "description": "CIDR a escanear (ex: 192.168.1.0/24). Deixe vazio pra auto."}
        },
        "required": [],
    },
    func=_tool_network_hosts,
    category="network",
    timeout_s=50,
))


# ---------- network_scan_host ----------
def _tool_network_scan_host(cfg: dict, host: str, top_ports: int = 100) -> dict:
    """nmap -sT -sV em 1 host."""
    try:
        out = subprocess.check_output(
            ["nmap", "-sT", "-sV", "-T4", "-n",
             "--top-ports", str(min(top_ports, 200)),
             "--host-timeout", "25s", host],
            timeout=30, stderr=subprocess.DEVNULL,
        ).decode()
    except FileNotFoundError:
        return {"error": "nmap não instalado"}
    except subprocess.TimeoutExpired:
        return {"error": "nmap timeout"}

    open_ports = []
    for line in out.splitlines():
        m = re.match(r"^(\d+)/(tcp|udp)\s+(open|open\|filtered)\s+(\S+)(?:\s+(.*))?", line)
        if m:
            open_ports.append({
                "port": int(m.group(1)), "proto": m.group(2),
                "state": m.group(3), "service": m.group(4),
                "version": (m.group(5) or "").strip(),
            })
    return {
        "host": host,
        "open_ports": open_ports,
        "summary": f"{host}: {len(open_ports)} open ports",
    }


register(ToolSpec(
    name="network_scan_host",
    description="Escaneia portas abertas em UM host (nmap -sT -sV top ports).",
    parameters={
        "type": "object",
        "properties": {
            "host": {"type": "string", "description": "IP ou hostname"},
            "top_ports": {"type": "integer",
                           "description": "Quantas top ports (default 100, max 200)"},
        },
        "required": ["host"],
    },
    func=_tool_network_scan_host,
    category="network",
    timeout_s=35,
))


# ---------- tailscale_status ----------
def _tool_tailscale_status(cfg: dict, only_active: bool = False) -> dict:
    try:
        out = subprocess.check_output(
            ["tailscale", "status", "--json"],
            timeout=6, stderr=subprocess.DEVNULL,
        ).decode()
    except FileNotFoundError:
        return {"error": "tailscale CLI não encontrado"}
    except subprocess.CalledProcessError as e:
        return {"error": f"tailscale status falhou: {e}"}

    data = json.loads(out)
    self_node = data.get("Self", {})
    peers = data.get("Peer", {})
    nodes = []
    online = 0
    for _, p in peers.items():
        is_online = p.get("Online", False)
        if is_online:
            online += 1
        if only_active and not is_online:
            continue
        nodes.append({
            "name": p.get("HostName") or p.get("DNSName", "").split(".")[0],
            "tailscale_ip": p.get("TailscaleIPs", [None])[0],
            "online": is_online,
            "os": p.get("OS", ""),
            "last_seen": p.get("LastSeen", ""),
        })
    return {
        "self": {
            "name": self_node.get("HostName"),
            "tailscale_ip": self_node.get("TailscaleIPs", [None])[0],
        },
        "total_peers": len(peers),
        "online_peers": online,
        "offline_peers": len(peers) - online,
        "nodes": nodes[:60],   # trunca pra não explodir contexto
        "truncated": len(nodes) > 60,
        "summary": f"tailnet: {online}/{len(peers)} peers online",
    }


register(ToolSpec(
    name="tailscale_status",
    description="Status do tailnet: self + lista de peers (nome, IP tailscale, online, OS, last seen).",
    parameters={
        "type": "object",
        "properties": {
            "only_active": {"type": "boolean",
                             "description": "Se true, só retorna peers online"},
        },
        "required": [],
    },
    func=_tool_tailscale_status,
    category="network",
    timeout_s=8,
))


# ---------- tailscale_ping ----------
def _tool_tailscale_ping(cfg: dict, host: str, count: int = 3) -> dict:
    try:
        out = subprocess.check_output(
            ["tailscale", "ping", "--c", str(min(count, 10)), host],
            timeout=20, stderr=subprocess.STDOUT,
        ).decode()
    except FileNotFoundError:
        return {"error": "tailscale CLI não encontrado"}
    except subprocess.CalledProcessError as e:
        return {"error": f"ping falhou: {e.output.decode(errors='replace')[:200]}"}

    lines = out.strip().splitlines()
    rtts = re.findall(r"in (\d+)ms", out)
    summary = lines[-1] if lines else "no output"
    return {
        "host": host,
        "output": out[-800:],
        "rtt_ms": [int(x) for x in rtts],
        "summary": f"{host}: {summary[:120]}",
    }


register(ToolSpec(
    name="tailscale_ping",
    description="Faz ping via Tailscale para um host do tailnet.",
    parameters={
        "type": "object",
        "properties": {
            "host": {"type": "string", "description": "Nome ou IP tailscale"},
            "count": {"type": "integer", "description": "Quantos pings (default 3)"},
        },
        "required": ["host"],
    },
    func=_tool_tailscale_ping,
    category="network",
    timeout_s=22,
))


# ---------- check_ssl_cert ----------
def _tool_check_ssl_cert(cfg: dict, host: str, port: int = 443) -> dict:
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with socket.create_connection((host, port), timeout=6) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                cert = ssock.getpeercert(binary_form=False) or ssock.getpeercert(binary_form=True)
                # pode vir vazio se CERT_NONE; forçamos binary parse
                der = ssock.getpeercert(binary_form=True)
        import cryptography.x509 as x509
        from cryptography.hazmat.backends import default_backend
        cert_obj = x509.load_der_x509_certificate(der, default_backend())
        now = datetime.now(timezone.utc)
        expires = cert_obj.not_valid_after_utc
        days_left = (expires - now).days
        return {
            "host": host, "port": port,
            "subject": cert_obj.subject.rfc4514_string(),
            "issuer": cert_obj.issuer.rfc4514_string(),
            "not_after": expires.isoformat(),
            "days_left": days_left,
            "summary": f"{host}:{port} expira em {days_left} dias",
        }
    except ModuleNotFoundError:
        # fallback sem cryptography: usa openssl CLI
        try:
            out = subprocess.check_output(
                ["sh", "-c",
                 f"echo | openssl s_client -servername {host} -connect {host}:{port} 2>/dev/null | openssl x509 -noout -enddate"],
                timeout=10,
            ).decode().strip()
            # notAfter=Dec  1 23:59:59 2026 GMT
            m = re.search(r"notAfter=(.*)", out)
            if m:
                exp_str = m.group(1).strip()
                exp = datetime.strptime(exp_str, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
                days = (exp - datetime.now(timezone.utc)).days
                return {"host": host, "port": port, "not_after": exp.isoformat(),
                        "days_left": days, "summary": f"{host} expira em {days} dias"}
            return {"error": f"não consegui parsear: {out}"}
        except Exception as e:
            return {"error": str(e)}
    except Exception as e:
        return {"error": str(e)}


register(ToolSpec(
    name="check_ssl_cert",
    description="Verifica validade do certificado SSL/TLS de um host:porta. Retorna dias até expirar.",
    parameters={
        "type": "object",
        "properties": {
            "host": {"type": "string", "description": "Hostname (ex: google.com)"},
            "port": {"type": "integer", "description": "Porta (default 443)"},
        },
        "required": ["host"],
    },
    func=_tool_check_ssl_cert,
    category="network",
    timeout_s=12,
))


# ---------- check_services_up ----------
def _tool_check_services_up(cfg: dict, urls: list | None = None) -> dict:
    """HTTP(S) HEAD/GET em URLs do homelab."""
    if not urls:
        # pega do inventory se existir, senão de cfg.tools.network.services
        urls = []
        inv = cfg.get("_homelab_inventory", {})
        for s in inv.get("services", {}).values() if isinstance(inv.get("services"), dict) else []:
            u = s.get("url") or s.get("url_internal")
            if u:
                urls.append(u + s.get("health_path", ""))
        if not urls:
            net_cfg = cfg.get("tools", {}).get("network", {})
            for s in net_cfg.get("services", []):
                urls.append(s["url"])
    if not urls:
        return {"error": "nenhuma URL fornecida e inventário vazio"}

    results = []
    up = 0
    for u in urls[:30]:
        try:
            req = urllib.request.Request(u, method="GET",
                                         headers={"User-Agent": "jarvis-health"})
            with urllib.request.urlopen(req, timeout=4) as r:
                code = r.getcode()
                ok = 200 <= code < 500
                if ok:
                    up += 1
                results.append({"url": u, "status": code, "ok": ok})
        except urllib.error.HTTPError as e:
            results.append({"url": u, "status": e.code, "ok": False, "error": str(e)[:80]})
        except Exception as e:
            results.append({"url": u, "status": None, "ok": False,
                            "error": f"{type(e).__name__}: {e}"[:120]})
    return {
        "total": len(results),
        "up": up,
        "down": len(results) - up,
        "results": results,
        "summary": f"{up}/{len(results)} services up",
    }


register(ToolSpec(
    name="check_services_up",
    description="Testa uma lista de URLs HTTP com GET (timeout 4s cada). Se urls vazio, usa as do inventário do homelab.",
    parameters={
        "type": "object",
        "properties": {
            "urls": {"type": "array", "items": {"type": "string"},
                     "description": "Lista de URLs completas pra testar"},
        },
        "required": [],
    },
    func=_tool_check_services_up,
    category="network",
    timeout_s=35,
))
