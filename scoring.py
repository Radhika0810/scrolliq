"""
scoring.py
The brain of ScrollIQ.

SEARCH
  1. get the top web results for the query (providers.py)
  2. open every result page at the same time and read it (crawler.py)
  3. give each page three scores and rank them by the final score
        relevance   - does the page really talk about the query?
        quality     - SEO score + speed + depth of content
        prominence  - search engine position + https + trusted domain

ANALYSE A LINK
  open one url, score it the same way, check if it is visible in the search
  results and describe its content.
"""
import math
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, wait
from urllib.parse import urlparse

from markupsafe import Markup, escape

import content
import crawler
import providers
from textutils import tokenize, stem_all, WORD_RE

RESULT_LIMIT = 10

# final score = 45% relevance + 30% quality + 25% prominence
W_RELEVANCE, W_QUALITY, W_PROMINENCE = 0.45, 0.30, 0.25

# a word in the title is worth more than a word in the body
FIELD_WEIGHTS = {"title": 5, "headings": 3, "description": 2, "url": 2, "snippet": 2, "body": 1}

UNKNOWN_QUALITY = 35      # used when a page could not be opened (we can't verify it)


# ------------------------------------------------------------ small scorers
def host_of(url):
    return (urlparse(url).hostname or "").replace("www.", "")


def domain_trust(host):
    """Government / education sites are trusted more than random domains."""
    host = host.lower()
    if host.endswith((".gov", ".gov.in", ".nic.in", ".edu", ".edu.in", ".ac.in", ".ac.uk", ".mil")):
        return 100
    if host.endswith(".org"):
        return 70
    if host.endswith((".com", ".net", ".io", ".in", ".co", ".dev")):
        return 55
    return 40


def position_score(position):
    """Position 1 = 100 points, every next position loses 9 points."""
    return max(0, 100 - (position - 1) * 9)


def performance_score(load_time, size_kb):
    if load_time <= 0.8:
        score = 100
    elif load_time <= 1.5:
        score = 90
    elif load_time <= 2.5:
        score = 75
    elif load_time <= 4:
        score = 55
    elif load_time <= 6:
        score = 35
    else:
        score = 15
    if size_kb > 1500:
        score -= 15
    elif size_kb > 800:
        score -= 8
    return max(0, score)


def depth_score(words):
    if words >= 1500:
        return 100
    if words >= 800:
        return 85
    if words >= 400:
        return 65
    if words >= 200:
        return 40
    return 20


def quality_score(seo_score, performance, depth):
    """Quality / efficiency = 50% SEO + 30% speed + 20% content depth."""
    return int(round(0.5 * seo_score + 0.3 * performance + 0.2 * depth))


def prominence_from_search(position, https, trust):
    return int(round(0.7 * position_score(position) + 0.15 * (100 if https else 0) + 0.15 * trust))


# --------------------------------------------------------------- relevance
def build_tf(fields):
    """{word: weighted count} for one page."""
    tf = defaultdict(float)
    for name, text in fields.items():
        weight = FIELD_WEIGHTS[name]
        for term in stem_all(tokenize(text)):
            tf[term] += weight
    return tf


def score_relevance(query, docs):
    """
    docs = {id: {"title": .., "headings": .., "body": ..}}
    Returns ({id: info}, query_terms). info has a score from 0 to 100.
    """
    words = tokenize(query) or tokenize(query, drop_stopwords=False)
    terms = list(dict.fromkeys(stem_all(words)))
    if not terms or not docs:
        return {k: {"score": 0, "matched": 0, "terms": len(terms), "title_hits": [], "phrase": False}
                for k in docs}, terms

    tfs = {k: build_tf(fields) for k, fields in docs.items()}
    n = len(tfs)
    df = defaultdict(int)
    for tf in tfs.values():
        for t in terms:
            if t in tf:
                df[t] += 1

    raw = {}
    for k, tf in tfs.items():
        raw[k] = sum((1 + math.log(tf[t])) * math.log(1 + n / df[t]) for t in terms if t in tf)
    best = max(raw.values()) or 1.0

    query_text = " ".join(WORD_RE.findall(query.lower()))
    info = {}
    for k, fields in docs.items():
        tf = tfs[k]
        title_words = WORD_RE.findall(fields.get("title", "").lower())
        title_terms = set(stem_all(title_words))
        matched = sum(1 for t in terms if t in tf)
        title_hits = [w for w in dict.fromkeys(words) if stem_all([w])[0] in title_terms]
        score = 100 * (0.4 * raw[k] / best + 0.3 * matched / len(terms)
                       + 0.3 * len([t for t in terms if t in title_terms]) / len(terms))

        # the exact phrase written together in the title / text is a strong signal
        text_norm = " ".join(WORD_RE.findall((fields.get("title", "") + " " + fields.get("body", "")).lower()))
        phrase = len(query_text.split()) >= 2 and query_text in text_norm
        if phrase:
            score += 10
        info[k] = {"score": min(100, score), "matched": matched, "terms": len(terms),
                   "title_hits": title_hits, "phrase": phrase}
    return info, terms


# ---------------------------------------------------------- download pages
def fetch_all(urls, deadline=16):
    """Open all urls at the same time. Slow pages are given up after the deadline."""
    pool = ThreadPoolExecutor(max_workers=8)
    futures = {pool.submit(crawler.scan, url): url for url in urls}
    done, _ = wait(futures, timeout=deadline)
    pool.shutdown(wait=False, cancel_futures=True)

    out = {}
    for future, url in futures.items():
        if future in done:
            try:
                out[url] = future.result()
            except Exception:
                out[url] = (None, None, "Could not analyse this page.")
        else:
            out[url] = (None, None, "The site took too long to respond.")
    return out


# ----------------------------------------------------------------- snippets
def highlight(text, words):
    """Escape the text and put <mark> around the searched words."""
    if not words or not text:
        return Markup(escape(text or ""))
    options = "|".join(re.escape(w) for w in sorted(set(words), key=len, reverse=True))
    pattern = re.compile(r"(\b(?:%s)\w*)" % options, re.I)
    parts = []
    for i, piece in enumerate(pattern.split(text)):
        parts.append(Markup("<mark>%s</mark>") % piece if i % 2 == 1 else escape(piece))
    return Markup("").join(parts)


def is_broken(error):
    """True when the page is really gone (404, server error, dead site) - not just blocking bots."""
    return bool(re.search(r"HTTP error (404|410|5\d\d)|Could not connect|SSL certificate|unknown or private", error or ""))


# ------------------------------------------------------------------ reasons
def build_reasons(row, info):
    reasons = []

    if info["terms"] and info["matched"] == info["terms"]:
        text = "All %d search words found in the page" % info["terms"]
        if info["title_hits"]:
            text += " (%s in the title)" % ", ".join(info["title_hits"][:3])
        reasons.append(("good", text))
    elif info["matched"]:
        reasons.append(("warn", "Only %d of %d search words found" % (info["matched"], info["terms"])))
    else:
        reasons.append(("bad", "The search words were not found in the page"))
    if info["phrase"]:
        reasons.append(("good", "Your exact phrase appears in the page"))

    reasons.append(("good" if row["position"] <= 3 else "warn",
                    "Ranked #%d by the search engine" % row["position"]))

    if row["ok"]:
        if row["load_time"] <= 1.5:
            reasons.append(("good", "Fast - responded in %.1f s" % row["load_time"]))
        elif row["load_time"] > 4:
            reasons.append(("bad", "Slow - took %.1f s to respond" % row["load_time"]))
        if row["words"] >= 800:
            reasons.append(("good", "In-depth content (%d words)" % row["words"]))
        elif row["words"] < 200:
            reasons.append(("bad", "Thin content (%d words)" % row["words"]))
        if row["seo"] >= 75:
            reasons.append(("good", "Well optimised - SEO score %d/100" % row["seo"]))
        elif row["seo"] < 50:
            reasons.append(("bad", "Weak SEO - score %d/100" % row["seo"]))
    else:
        if row["broken"]:
            reasons.append(("bad", "Page seems broken or unreachable (%s)" % row["error"].rstrip(".")))
        else:
            reasons.append(("bad", "Page could not be opened (%s)" % row["error"].rstrip(".")))
            reasons.append(("warn", "Score is based only on the search result snippet"))

    if not row["https"]:
        reasons.append(("bad", "Not secure - the site does not use HTTPS"))
    if row["trust"] == 100:
        reasons.append(("good", "Trusted domain type (government / education)"))
    return reasons[:6]


# ------------------------------------------------------------------ ranking
def rank_results(query, engine_results, analysed):
    docs = {}
    for pos, r in enumerate(engine_results, 1):
        features, report, error = analysed.get(r["url"], (None, None, "Not analysed"))
        if features:
            docs[pos] = {
                "title": features["title"] or r["title"],
                "headings": " ".join(h["text"] for h in features["outline"]),
                "description": features["description"] + " " + features["keywords"],
                "url": r["url"],
                "snippet": r["snippet"],
                "body": features["text"],
            }
        else:
            docs[pos] = {"title": r["title"], "url": r["url"], "snippet": r["snippet"]}

    relevance, terms = score_relevance(query, docs)
    words = tokenize(query) or tokenize(query, drop_stopwords=False)

    rows = []
    for pos, r in enumerate(engine_results, 1):
        features, report, error = analysed.get(r["url"], (None, None, "Not analysed"))
        info = relevance[pos]
        host = host_of(r["url"])
        https = r["url"].lower().startswith("https://")
        trust = domain_trust(host)
        prominence = prominence_from_search(pos, https, trust)

        row = {"position": pos, "title": (features["title"] if features and features["title"] else r["title"]),
               "url": r["url"], "host": host, "snippet": r["snippet"], "ok": bool(features),
               "error": error, "https": https, "trust": trust, "prominence": prominence,
               "broken": (not features) and is_broken(error),
               "relevance": int(round(info["score"])), "seo": None, "performance": None,
               "depth": None, "quality": None, "words": 0, "load_time": 0.0, "size_kb": 0.0}

        if features:
            row["seo"] = report["score"]
            row["performance"] = performance_score(features["load_time"], features["size_kb"])
            row["depth"] = depth_score(features["word_count"])
            row["quality"] = quality_score(report["score"], row["performance"], row["depth"])
            row["words"] = features["word_count"]
            row["load_time"] = features["load_time"]
            row["size_kb"] = features["size_kb"]
            row["https"] = features["https"]

        quality_for_rank = row["quality"] if row["quality"] is not None else UNKNOWN_QUALITY
        final = W_RELEVANCE * info["score"] + W_QUALITY * quality_for_rank + W_PROMINENCE * prominence
        if row["broken"]:
            final *= 0.5                      # a dead page should never beat a working one
        row["final"] = round(final, 1)
        row["reasons"] = build_reasons(row, info)
        row["snippet_html"] = highlight(r["snippet"] or (features["description"] if features else ""), words)
        row["badges"] = []
        rows.append(row)

    rows.sort(key=lambda x: x["final"], reverse=True)
    for rank, row in enumerate(rows, 1):
        row["rank"] = rank
        row["moved"] = row["position"] - rank           # positive = moved up

    # small awards, only when there are enough pages to compare
    opened = [r for r in rows if r["ok"]]
    if rows:
        rows[0]["badges"].append("Best overall")
    if len(opened) >= 3:
        min(opened, key=lambda x: x["load_time"])["badges"].append("Fastest")
        max(opened, key=lambda x: x["words"])["badges"].append("Most in-depth")
        max(opened, key=lambda x: x["seo"])["badges"].append("Best SEO")
    return rows


def search_and_rank(query):
    """Full search: web results -> open pages -> score -> rank."""
    start = time.time()
    engine_results, provider, error = providers.web_search(query, RESULT_LIMIT)
    if not engine_results:
        return {"results": [], "provider": provider, "error": error,
                "took": round(time.time() - start, 1), "opened": 0}

    analysed = fetch_all([r["url"] for r in engine_results])
    results = rank_results(query, engine_results, analysed)
    return {"results": results, "provider": provider, "error": "",
            "took": round(time.time() - start, 1),
            "opened": sum(1 for r in results if r["ok"])}


# --------------------------------------------------------- analyse one link
def search_query_for(features):
    """The words we search to find out if the page is visible on the search engine."""
    text = features["h1s"][0] if features["h1s"] else features["title"]
    text = re.split(r"\s[|\-\u2013\u2014]\s", text)[0]
    words = text.split()[:8]
    return " ".join(words) or host_of(features["url"])


def search_visibility(features):
    query = search_query_for(features)
    results, provider, error = providers.web_search(query, RESULT_LIMIT)
    info = {"available": bool(results), "query": query, "position": None, "same_page": False,
            "score": 0, "error": error}
    if not results:
        return info

    url = features["url"].rstrip("/").lower()
    host = host_of(features["url"])
    domain_position = None
    for pos, r in enumerate(results, 1):
        if r["url"].rstrip("/").lower() == url:
            info.update(position=pos, same_page=True, score=position_score(pos))
            return info
        if domain_position is None and host_of(r["url"]) == host:
            domain_position = pos
    if domain_position:
        info.update(position=domain_position, score=int(0.85 * position_score(domain_position)))
    return info


def analyze_site(url):
    """Returns (result_dict, error_text)."""
    features, report, error = crawler.scan(url)
    if error:
        return None, error

    performance = performance_score(features["load_time"], features["size_kb"])
    depth = depth_score(features["word_count"])
    quality = quality_score(report["score"], performance, depth)

    host = host_of(features["url"])
    trust = domain_trust(host)
    https = 100 if features["https"] else 0
    visibility = search_visibility(features)

    if visibility["available"]:
        prominence = int(round(0.6 * visibility["score"] + 0.2 * https + 0.2 * trust))
    else:                                            # no search data - only an estimate
        prominence = int(round(0.8 * (0.5 * https + 0.5 * trust)))
    overall = int(round(0.6 * quality + 0.4 * prominence))

    if quality >= 65 and prominence >= 50:
        verdict, tone = "Efficient and prominent", "good"
    elif quality >= 65:
        verdict, tone = "Efficient, but not very prominent", "warn"
    elif prominence >= 50:
        verdict, tone = "Prominent, but needs optimisation", "warn"
    else:
        verdict, tone = "Needs improvement", "bad"

    strengths, weaknesses = [], []
    if features["https"]:
        strengths.append("Secure - served over HTTPS")
    else:
        weaknesses.append("Not secure - the site does not use HTTPS")
    if features["load_time"] <= 1.5:
        strengths.append("Fast response (%.1f s)" % features["load_time"])
    elif features["load_time"] > 4:
        weaknesses.append("Slow response (%.1f s)" % features["load_time"])
    if features["word_count"] >= 800:
        strengths.append("In-depth content (%d words)" % features["word_count"])
    elif features["word_count"] < 200:
        weaknesses.append("Thin content (%d words)" % features["word_count"])
    if report["score"] >= 75:
        strengths.append("Well optimised for SEO (%d/100)" % report["score"])
    elif report["score"] < 50:
        weaknesses.append("Weak SEO (%d/100)" % report["score"])
    if visibility["available"]:
        if visibility["position"] and visibility["same_page"]:
            strengths.append("Found at position #%d when searching its own topic" % visibility["position"])
        elif visibility["position"]:
            strengths.append("The site appears at position #%d for its topic (a different page)" % visibility["position"])
        else:
            weaknesses.append("Not visible in the top %d results for its own topic" % RESULT_LIMIT)
    if trust == 100:
        strengths.append("Trusted domain type (government / education)")
    if features.get("noindex"):
        weaknesses.append("Blocked from search engines by a noindex tag")

    return {
        "features": features,
        "report": report,
        "content": content.describe(features),
        "visibility": visibility,
        "scores": {"overall": overall, "quality": quality, "prominence": prominence,
                   "seo": report["score"], "performance": performance, "depth": depth,
                   "https": https, "trust": trust},
        "verdict": verdict,
        "tone": tone,
        "strengths": strengths,
        "weaknesses": weaknesses,
    }, ""
