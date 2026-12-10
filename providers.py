"""
providers.py
Gets the list of web results for a search word (the same job Google does first).

Default is DuckDuckGo (no key needed). For better and more stable results you can
add a Brave or Google key in the .env file - they are used automatically.
"""
import os
from urllib.parse import urlparse, parse_qs

import requests
from bs4 import BeautifulSoup

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                         "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}


def _clean(results, limit):
    """Remove duplicates and bad links, keep the same format for every provider."""
    seen, out = set(), []
    for r in results:
        url = (r.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        key = url.split("#")[0].rstrip("/").lower()
        if key in seen:
            continue
        seen.add(key)
        out.append({"title": (r.get("title") or url).strip(),
                    "url": url,
                    "snippet": (r.get("snippet") or "").strip()})
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------- DuckDuckGo
def search_ddgs(query, limit):
    try:
        from ddgs import DDGS
    except ImportError:                       # older package name
        from duckduckgo_search import DDGS
    raw = DDGS().text(query, max_results=limit + 5)
    return [{"title": r.get("title"), "url": r.get("href") or r.get("url"), "snippet": r.get("body")}
            for r in raw]


def parse_ddg_html(html):
    soup = BeautifulSoup(html, "html.parser")
    results = []
    for box in soup.select("div.result"):
        if "result--ad" in (box.get("class") or []):
            continue
        link = box.select_one("a.result__a")
        if not link or not link.get("href"):
            continue
        href = link["href"]
        if "uddg=" in href:                   # duckduckgo wraps the real link
            href = parse_qs(urlparse(href).query).get("uddg", [href])[0]
        snippet = box.select_one(".result__snippet")
        results.append({"title": link.get_text(" ", strip=True), "url": href,
                        "snippet": snippet.get_text(" ", strip=True) if snippet else ""})
    return results


def search_ddg_html(query, limit):
    resp = requests.post("https://html.duckduckgo.com/html/", data={"q": query},
                         headers=HEADERS, timeout=10)
    resp.raise_for_status()
    return parse_ddg_html(resp.text)


# --------------------------------------------------------------------- Brave
def parse_brave(data):
    return [{"title": r.get("title"), "url": r.get("url"), "snippet": r.get("description")}
            for r in data.get("web", {}).get("results", [])]


def search_brave(query, limit):
    resp = requests.get("https://api.search.brave.com/res/v1/web/search",
                        params={"q": query, "count": limit},
                        headers={"X-Subscription-Token": os.environ["BRAVE_API_KEY"],
                                 "Accept": "application/json"}, timeout=10)
    resp.raise_for_status()
    return parse_brave(resp.json())


# ------------------------------------------------------------------- Google
def parse_google(data):
    return [{"title": r.get("title"), "url": r.get("link"), "snippet": r.get("snippet")}
            for r in data.get("items", [])]


def search_google(query, limit):
    resp = requests.get("https://www.googleapis.com/customsearch/v1",
                        params={"key": os.environ["GOOGLE_API_KEY"], "cx": os.environ["GOOGLE_CSE_ID"],
                                "q": query, "num": min(limit, 10)}, timeout=10)
    resp.raise_for_status()
    return parse_google(resp.json())


PROVIDERS = {"brave": search_brave, "google": search_google,
             "ddgs": search_ddgs, "ddg_html": search_ddg_html}


def provider_order():
    chosen = os.environ.get("SEARCH_PROVIDER", "").strip()
    if chosen:
        return [p.strip() for p in chosen.split(",") if p.strip() in PROVIDERS]
    order = []
    if os.environ.get("BRAVE_API_KEY"):
        order.append("brave")
    if os.environ.get("GOOGLE_API_KEY") and os.environ.get("GOOGLE_CSE_ID"):
        order.append("google")
    return order + ["ddgs", "ddg_html"]


def web_search(query, limit=10):
    """Returns (results, provider_name, error_text)."""
    errors = []
    for name in provider_order():
        try:
            results = _clean(PROVIDERS[name](query, limit), limit)
            if results:
                return results, name, ""
            errors.append("%s gave no results" % name)
        except Exception as e:                    # network problem, blocked, bad key ...
            errors.append("%s failed (%s)" % (name, type(e).__name__))
    return [], "", "; ".join(errors) or "no search provider is available"
