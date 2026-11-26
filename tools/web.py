"""
Tools de web: search (DuckDuckGo), fetch, news (RSS), weather (wttr.in).
"""
from __future__ import annotations

import json
import re
import urllib.request
import urllib.parse
import urllib.error

from .registry import ToolSpec, register


UA = "Mozilla/5.0 (X11; Linux x86_64) Jarvis/1.0"


def _http_get(url: str, timeout: int = 10, max_bytes: int = 500_000) -> tuple[int, bytes, dict]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.getcode(), r.read(max_bytes), dict(r.headers)


# ---------- web_search ----------
def _tool_web_search(cfg: dict, query: str, max_results: int = 5) -> dict:
    """DuckDuckGo HTML endpoint."""
    url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
    try:
        code, body, _ = _http_get(url, timeout=10, max_bytes=800_000)
    except Exception as e:
        return {"error": f"search failed: {e}"}
    if code != 200:
        return {"error": f"HTTP {code}"}
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(body, "html.parser")
    results = []
    for res in soup.select("div.result")[: max_results * 2]:
        a = res.select_one("a.result__a")
        snippet = res.select_one(".result__snippet")
        if not a:
            continue
        href = a.get("href", "")
        # DDG wraps links em /l/?uddg=...; extrai se possível
        m = re.search(r"uddg=([^&]+)", href)
        if m:
            href = urllib.parse.unquote(m.group(1))
        results.append({
            "title": a.get_text(strip=True),
            "url": href,
            "snippet": snippet.get_text(" ", strip=True) if snippet else "",
        })
        if len(results) >= max_results:
            break
    return {
        "query": query,
        "count": len(results),
        "results": results,
        "summary": f"{len(results)} results for '{query}'",
    }


register(ToolSpec(
    name="web_search",
    description="Busca na web via DuckDuckGo. Retorna até N resultados (título, URL, snippet).",
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "O que buscar"},
            "max_results": {"type": "integer", "description": "Default 5, max 10"},
        },
        "required": ["query"],
    },
    func=_tool_web_search,
    category="web",
    timeout_s=15,
))


# ---------- web_fetch ----------
def _tool_web_fetch(cfg: dict, url: str) -> dict:
    """GET uma URL + extrai texto."""
    blocklist = cfg.get("tools", {}).get("web", {}).get("fetch_blocklist", [])
    low = url.lower()
    for b in blocklist:
        if b.lower().rstrip("*") in low:
            return {"error": f"URL blocked by fetch_blocklist: {b}"}
    max_bytes = int(cfg.get("tools", {}).get("web", {}).get("fetch_max_bytes", 500_000))

    try:
        code, body, headers = _http_get(url, timeout=12, max_bytes=max_bytes)
    except Exception as e:
        return {"error": f"fetch failed: {e}"}
    if code >= 400:
        return {"error": f"HTTP {code}"}

    ctype = headers.get("Content-Type", "")
    if "html" in ctype or "xml" in ctype:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(body, "html.parser")
        for t in soup(["script", "style", "nav", "footer", "header", "aside"]):
            t.decompose()
        text = soup.get_text("\n", strip=True)
        title = (soup.title.string.strip() if soup.title and soup.title.string else "")[:200]
    else:
        title = url
        text = body.decode(errors="replace")

    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text[:4000]
    return {
        "url": url,
        "title": title,
        "content": text,
        "bytes": len(body),
        "summary": f"{title[:80]} ({len(body)} bytes)",
    }


register(ToolSpec(
    name="web_fetch",
    description="Baixa uma URL HTTP(S) e extrai o texto principal (max 500KB, 4000 chars retornados).",
    parameters={
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "URL completa"},
        },
        "required": ["url"],
    },
    func=_tool_web_fetch,
    category="web",
    timeout_s=15,
))


# ---------- news_headlines ----------
def _tool_news_headlines(cfg: dict, feed: str = "", limit: int = 10) -> dict:
    """Ler manchetes de um RSS feed configurado ou URL direta."""
    import feedparser
    feeds_cfg = cfg.get("tools", {}).get("news", {}).get("feeds", [])
    feeds_by_name = {f["name"]: f["url"] for f in feeds_cfg if isinstance(f, dict)}
    if not feed:
        feed_names = list(feeds_by_name.keys())
        if not feed_names:
            return {"error": "nenhum feed configurado em [tools.news].feeds"}
        feed = feed_names[0]
    url = feeds_by_name.get(feed, feed)  # pode passar URL direta
    try:
        parsed = feedparser.parse(url)
    except Exception as e:
        return {"error": f"feed error: {e}"}
    if not parsed.entries:
        return {"error": "feed vazio"}
    items = []
    for e in parsed.entries[: min(limit, 20)]:
        items.append({
            "title": getattr(e, "title", ""),
            "link": getattr(e, "link", ""),
            "published": getattr(e, "published", ""),
        })
    return {
        "feed": feed,
        "feed_title": getattr(parsed.feed, "title", ""),
        "count": len(items),
        "items": items,
        "summary": f"{len(items)} headlines from {feed}",
    }


register(ToolSpec(
    name="news_headlines",
    description="Pega manchetes de um RSS feed. Pode usar um nome configurado (hackernews, g1_tech, etc.) ou URL direta.",
    parameters={
        "type": "object",
        "properties": {
            "feed": {"type": "string",
                     "description": "Nome configurado ou URL direta. Vazio = primeiro da config."},
            "limit": {"type": "integer", "description": "Quantos items (default 10, max 20)"},
        },
        "required": [],
    },
    func=_tool_news_headlines,
    category="web",
    timeout_s=15,
))


# ---------- weather ----------
def _tool_weather(cfg: dict, location: str = "") -> dict:
    """wttr.in - sem key."""
    loc = urllib.parse.quote(location)
    url = f"https://wttr.in/{loc}?format=j1"
    try:
        code, body, _ = _http_get(url, timeout=10, max_bytes=100_000)
    except Exception as e:
        return {"error": f"wttr error: {e}"}
    if code != 200:
        return {"error": f"HTTP {code}"}
    try:
        data = json.loads(body)
    except Exception:
        return {"error": "parse falhou"}
    curr = data.get("current_condition", [{}])[0]
    area = data.get("nearest_area", [{}])[0]
    out = {
        "location": area.get("areaName", [{"value": location}])[0].get("value", location),
        "country": area.get("country", [{"value": ""}])[0].get("value", ""),
        "temp_c": curr.get("temp_C"),
        "feels_like_c": curr.get("FeelsLikeC"),
        "humidity": curr.get("humidity"),
        "description": curr.get("weatherDesc", [{"value": ""}])[0].get("value", ""),
        "wind_kph": curr.get("windspeedKmph"),
    }
    out["summary"] = f"{out['location']}: {out['temp_c']}°C, {out['description']}"
    return out


register(ToolSpec(
    name="weather",
    description="Previsão atual pra uma localização (wttr.in, sem API key). Default: localização IP.",
    parameters={
        "type": "object",
        "properties": {
            "location": {"type": "string",
                          "description": "Cidade ou coordenadas. Vazio = IP atual."},
        },
        "required": [],
    },
    func=_tool_weather,
    category="web",
    timeout_s=12,
))
