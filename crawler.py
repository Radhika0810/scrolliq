"""
crawler.py
Goes to a url, downloads the html and pulls out the meta data
(title, description, keywords, headings, images, links, text ...)
"""
import ipaddress
import os
import re
import socket
import time
from urllib.parse import urlparse, urljoin, urldefrag

import requests
from bs4 import BeautifulSoup

USER_AGENT = "ScrollIQBot/1.0 (college project)"
TIMEOUT = 8                  # seconds
MAX_BYTES = 2 * 1024 * 1024  # don't download more than 2 MB
MAX_REDIRECTS = 5
MAX_TOTAL = 12                # stop reading a very slow page after this many seconds


def clean_url(raw):
    """Add https:// if missing, remove #fragment, make sure there is a path."""
    raw = (raw or "").strip()
    if not raw:
        return ""
    if not re.match(r"^https?://", raw, re.I):
        raw = "https://" + raw
    raw, _ = urldefrag(raw)
    parts = urlparse(raw)
    if not parts.netloc or " " in parts.netloc:
        return ""
    return parts._replace(scheme=parts.scheme.lower(),
                          netloc=parts.netloc.lower(),
                          path=parts.path or "/").geturl()


def host_is_allowed(host):
    """
    Stops people from using our server to open private/internal addresses
    like localhost or 192.168.x.x (set ALLOW_LOCAL_URLS=1 only for testing).
    """
    if not host:
        return False
    if os.environ.get("ALLOW_LOCAL_URLS") == "1":
        return True
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_multicast or ip.is_unspecified):
            return False
    return True


def fetch_html(url):
    """Download a page. Returns a dict with ok / error / html / status / load_time."""
    result = {"ok": False, "error": "", "final_url": url,
              "status": 0, "load_time": 0.0, "size_kb": 0.0, "html": b""}
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"}
    start = time.time()
    current = url
    hops = 0

    try:
        while True:
            if not host_is_allowed(urlparse(current).hostname):
                result["error"] = "Could not reach this address (unknown or private host)."
                return result

            resp = requests.get(current, headers=headers, timeout=TIMEOUT,
                                stream=True, allow_redirects=False)

            if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("Location"):
                hops += 1
                if hops > MAX_REDIRECTS:
                    result["error"] = "Too many redirects."
                    return result
                current = urljoin(current, resp.headers["Location"])
                resp.close()
                continue
            break

        result["status"] = resp.status_code
        result["final_url"] = current

        content_type = resp.headers.get("Content-Type", "").lower()
        if content_type and "html" not in content_type:
            result["error"] = "This url is not a web page (content type: %s)." % content_type.split(";")[0]
            return result

        chunks, size = [], 0
        for chunk in resp.iter_content(8192):
            chunks.append(chunk)
            size += len(chunk)
            if size > MAX_BYTES or time.time() - start > MAX_TOTAL:
                break
        result["html"] = b"".join(chunks)
        result["size_kb"] = round(size / 1024.0, 1)
        result["load_time"] = round(time.time() - start, 2)

        if resp.status_code >= 400:
            result["error"] = "The page returned HTTP error %d." % resp.status_code
            return result

        result["ok"] = True
        return result

    except requests.exceptions.SSLError:
        result["error"] = "SSL certificate problem while opening the site."
    except requests.exceptions.ConnectionError:
        result["error"] = "Could not connect. Check the url and your internet."
    except requests.exceptions.Timeout:
        result["error"] = "The site took too long to respond."
    except requests.exceptions.RequestException as e:
        result["error"] = "Could not fetch the page (%s)." % type(e).__name__
    return result


def _meta_content(soup, name):
    tag = soup.find("meta", attrs={"name": re.compile("^%s$" % name, re.I)})
    return (tag.get("content") or "").strip() if tag else ""


def parse_page(html, final_url, status=200, load_time=0.0, size_kb=0.0):
    """Pull the useful things out of the html."""
    soup = BeautifulSoup(html, "html.parser")
    host = urlparse(final_url).netloc.lower()

    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    html_tag = soup.find("html")

    h1s = [h.get_text(" ", strip=True) for h in soup.find_all("h1")]
    h2s = [h.get_text(" ", strip=True) for h in soup.find_all("h2")]
    h1s = [h for h in h1s if h]
    h2s = [h for h in h2s if h]

    # outline of the page: h1, h2, h3 in the order they appear
    outline = []
    for h in soup.find_all(["h1", "h2", "h3"]):
        text = h.get_text(" ", strip=True)
        if text:
            outline.append({"level": int(h.name[1]), "text": text[:120]})
    outline = outline[:40]

    images = soup.find_all("img")
    images_no_alt = [i for i in images if not (i.get("alt") or "").strip()]

    internal, external = 0, 0
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        link_host = urlparse(urljoin(final_url, href)).netloc.lower()
        if link_host == host:
            internal += 1
        else:
            external += 1

    # paragraphs are good for making a description suggestion
    paragraphs = []
    for p in soup.find_all("p"):
        text = p.get_text(" ", strip=True)
        if len(text.split()) >= 8:
            paragraphs.append(text)

    # visible text - throw away scripts and styles first
    for tag in soup(["script", "style", "noscript", "template", "svg", "iframe"]):
        tag.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))

    return {
        "url": final_url,
        "status": status,
        "load_time": load_time,
        "size_kb": size_kb,
        "title": title,
        "description": _meta_content(soup, "description"),
        "keywords": _meta_content(soup, "keywords"),
        "noindex": "noindex" in _meta_content(soup, "robots").lower(),
        "outline": outline,
        "viewport": bool(soup.find("meta", attrs={"name": re.compile("^viewport$", re.I)})),
        "canonical": bool(soup.find("link", rel="canonical")),
        "og_title": bool(soup.find("meta", attrs={"property": "og:title"})),
        "lang": (html_tag.get("lang") or "").strip() if html_tag else "",
        "https": final_url.lower().startswith("https://"),
        "h1s": h1s,
        "h2s": h2s,
        "images_total": len(images),
        "images_no_alt": len(images_no_alt),
        "internal_links": internal,
        "external_links": external,
        "word_count": len(text.split()),
        "text": text[:30000],
        "paragraphs": " ".join(paragraphs)[:4000],
    }


def scan(url):
    """
    Fetch + parse + analyse one url.
    Returns (features, report, error). If error is not empty, the other two are None.
    """
    from seo import analyze   # imported here to avoid a circular import

    url = clean_url(url)
    if not url:
        return None, None, "That does not look like a valid url."

    fetched = fetch_html(url)
    if not fetched["ok"]:
        return None, None, fetched["error"]

    features = parse_page(fetched["html"], fetched["final_url"],
                          fetched["status"], fetched["load_time"], fetched["size_kb"])
    report = analyze(features)
    return features, report, ""
