"""
Tools do homelab: Frigate, Prometheus, k3s, MQTT.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.request
import urllib.parse
import urllib.error

from .registry import ToolSpec, register


# ---------- frigate_events ----------
def _tool_frigate_events(cfg: dict, camera: str = "", limit: int = 10,
                         after_hours: int = 24) -> dict:
    hl = cfg.get("tools", {}).get("homelab", {})
    urls = hl.get("frigate_urls", [])
    if not urls:
        return {"error": "nenhuma frigate_urls em [tools.homelab]"}

    after_ts = int(time.time() - after_hours * 3600)
    all_events = []
    for base in urls:
        base = base.rstrip("/")
        qs = {"limit": str(min(limit, 50)), "after": str(after_ts)}
        if camera:
            qs["cameras"] = camera
        url = f"{base}/api/events?{urllib.parse.urlencode(qs)}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "jarvis"})
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.loads(r.read())
            for ev in data if isinstance(data, list) else []:
                all_events.append({
                    "frigate": base,
                    "camera": ev.get("camera"),
                    "label": ev.get("label"),
                    "start_time": ev.get("start_time"),
                    "end_time": ev.get("end_time"),
                    "has_clip": ev.get("has_clip"),
                    "score": round(float(ev.get("top_score", 0)), 2),
                })
        except Exception as e:
            all_events.append({"frigate": base, "error": str(e)[:200]})

    real = [e for e in all_events if "error" not in e]
    return {
        "frigates_queried": len(urls),
        "total_events": len(real),
        "events": real[:limit],
        "errors": [e for e in all_events if "error" in e],
        "summary": f"{len(real)} eventos nas últimas {after_hours}h"
                   + (f" em {camera}" if camera else ""),
    }


register(ToolSpec(
    name="frigate_events",
    description="Lê eventos recentes das câmeras Frigate. Pode filtrar por câmera.",
    parameters={
        "type": "object",
        "properties": {
            "camera": {"type": "string",
                        "description": "Nome da câmera (ex: 'entrada'). Vazio = todas."},
            "limit": {"type": "integer", "description": "Max eventos (default 10, max 50)"},
            "after_hours": {"type": "integer",
                             "description": "Últimas N horas (default 24)"},
        },
        "required": [],
    },
    func=_tool_frigate_events,
    category="homelab",
    timeout_s=20,
))


# ---------- prometheus_query ----------
def _tool_prometheus_query(cfg: dict, query: str) -> dict:
    hl = cfg.get("tools", {}).get("homelab", {})
    base = hl.get("prometheus_url", "").rstrip("/")
    if not base:
        return {"error": "prometheus_url não configurado em [tools.homelab]"}
    url = f"{base}/api/v1/query?" + urllib.parse.urlencode({"query": query})
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "jarvis"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}: {e.read().decode(errors='replace')[:200]}"}
    except Exception as e:
        return {"error": str(e)}

    if data.get("status") != "success":
        return {"error": f"prometheus error: {data.get('error', '?')}"}
    result = data.get("data", {}).get("result", [])
    items = []
    for r in result[:30]:
        items.append({
            "metric": r.get("metric", {}),
            "value": r.get("value", [None, None])[1],
        })
    return {
        "query": query,
        "count": len(result),
        "result": items,
        "summary": f"{len(result)} series for query",
    }


register(ToolSpec(
    name="prometheus_query",
    description="Executa uma query PromQL no Prometheus do homelab e retorna o resultado.",
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Expressão PromQL"},
        },
        "required": ["query"],
    },
    func=_tool_prometheus_query,
    category="homelab",
    timeout_s=15,
))


# ---------- k8s_pods ----------
def _tool_k8s_pods(cfg: dict, namespace: str = "", only_bad: bool = False) -> dict:
    hl = cfg.get("tools", {}).get("homelab", {})
    kubeconfig = os.path.expanduser(hl.get("k3s_kubeconfig", "~/.kube/config"))
    env = os.environ.copy()
    if os.path.exists(kubeconfig):
        env["KUBECONFIG"] = kubeconfig
    args = ["kubectl", "get", "pods"]
    if namespace:
        args.extend(["-n", namespace])
    else:
        args.append("-A")
    args.extend(["-o", "json"])
    try:
        out = subprocess.check_output(args, timeout=15, env=env,
                                       stderr=subprocess.STDOUT).decode()
    except FileNotFoundError:
        return {"error": "kubectl não instalado"}
    except subprocess.CalledProcessError as e:
        return {"error": f"kubectl: {e.output.decode(errors='replace')[:300]}"}

    data = json.loads(out)
    pods = []
    good = 0
    for p in data.get("items", []):
        m = p.get("metadata", {})
        s = p.get("status", {})
        phase = s.get("phase", "Unknown")
        ready_count = 0
        total_count = 0
        for c in s.get("containerStatuses") or []:
            total_count += 1
            if c.get("ready"):
                ready_count += 1
        is_bad = phase not in ("Running", "Succeeded") or (
            total_count and ready_count < total_count
        )
        if not is_bad:
            good += 1
        if only_bad and not is_bad:
            continue
        pods.append({
            "ns": m.get("namespace"),
            "name": m.get("name"),
            "phase": phase,
            "ready": f"{ready_count}/{total_count}" if total_count else "0/0",
            "node": s.get("hostIP") or p.get("spec", {}).get("nodeName"),
        })
    return {
        "total": len(data.get("items", [])),
        "good": good,
        "bad": len(data.get("items", [])) - good,
        "pods": pods[:40],
        "summary": f"{good}/{len(data.get('items', []))} pods healthy",
    }


register(ToolSpec(
    name="k8s_pods",
    description="Lista pods do cluster k3s/k8s. Pode filtrar por namespace ou só mostrar pods com problema.",
    parameters={
        "type": "object",
        "properties": {
            "namespace": {"type": "string", "description": "Namespace (vazio = todos)"},
            "only_bad": {"type": "boolean",
                          "description": "Se true, só pods não-Running/não-Ready"},
        },
        "required": [],
    },
    func=_tool_k8s_pods,
    category="homelab",
    timeout_s=18,
))


# ---------- k8s_nodes ----------
def _tool_k8s_nodes(cfg: dict) -> dict:
    hl = cfg.get("tools", {}).get("homelab", {})
    kubeconfig = os.path.expanduser(hl.get("k3s_kubeconfig", "~/.kube/config"))
    env = os.environ.copy()
    if os.path.exists(kubeconfig):
        env["KUBECONFIG"] = kubeconfig
    try:
        out = subprocess.check_output(
            ["kubectl", "get", "nodes", "-o", "json"],
            timeout=10, env=env, stderr=subprocess.STDOUT,
        ).decode()
    except FileNotFoundError:
        return {"error": "kubectl não instalado"}
    except subprocess.CalledProcessError as e:
        return {"error": f"kubectl: {e.output.decode(errors='replace')[:300]}"}

    data = json.loads(out)
    nodes = []
    ready = 0
    for n in data.get("items", []):
        m = n.get("metadata", {})
        conds = n.get("status", {}).get("conditions", [])
        ready_cond = next((c for c in conds if c.get("type") == "Ready"), None)
        is_ready = ready_cond and ready_cond.get("status") == "True"
        if is_ready:
            ready += 1
        nodes.append({
            "name": m.get("name"),
            "ready": is_ready,
            "version": n.get("status", {}).get("nodeInfo", {}).get("kubeletVersion"),
            "os": n.get("status", {}).get("nodeInfo", {}).get("osImage"),
        })
    return {
        "total": len(nodes),
        "ready": ready,
        "not_ready": len(nodes) - ready,
        "nodes": nodes,
        "summary": f"{ready}/{len(nodes)} k8s nodes ready",
    }


register(ToolSpec(
    name="k8s_nodes",
    description="Lista nodes do cluster k8s/k3s com status Ready.",
    parameters={"type": "object", "properties": {}, "required": []},
    func=_tool_k8s_nodes,
    category="homelab",
    timeout_s=12,
))


# ---------- mqtt_last ----------
def _tool_mqtt_last(cfg: dict, topic: str, timeout_s: int = 5, max_messages: int = 10) -> dict:
    hl = cfg.get("tools", {}).get("homelab", {})
    broker = hl.get("mqtt_broker", "localhost")
    port = int(hl.get("mqtt_port", 1883))
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        return {"error": "paho-mqtt não instalado"}

    received = []
    done = [False]

    def on_connect(client, userdata, flags, rc, props=None):
        client.subscribe(topic, qos=0)

    def on_message(client, userdata, msg):
        received.append({
            "topic": msg.topic,
            "payload": msg.payload.decode(errors="replace")[:500],
            "ts": time.time(),
        })
        if len(received) >= max_messages:
            done[0] = True

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"jarvis-{int(time.time())}")
    client.on_connect = on_connect
    client.on_message = on_message
    try:
        client.connect(broker, port, keepalive=10)
    except Exception as e:
        return {"error": f"connect failed: {e}"}
    client.loop_start()
    start = time.time()
    while not done[0] and (time.time() - start) < timeout_s:
        time.sleep(0.1)
    client.loop_stop()
    try: client.disconnect()
    except Exception: pass

    return {
        "topic": topic,
        "received": len(received),
        "timeout_s": timeout_s,
        "messages": received,
        "summary": f"{len(received)} msgs on '{topic}' in {timeout_s}s",
    }


register(ToolSpec(
    name="mqtt_last",
    description="Assina um tópico MQTT por N segundos e retorna mensagens recebidas.",
    parameters={
        "type": "object",
        "properties": {
            "topic": {"type": "string",
                       "description": "Tópico (suporta wildcards + e #)"},
            "timeout_s": {"type": "integer", "description": "Default 5, max 15"},
            "max_messages": {"type": "integer", "description": "Default 10"},
        },
        "required": ["topic"],
    },
    func=_tool_mqtt_last,
    category="homelab",
    timeout_s=18,
))
