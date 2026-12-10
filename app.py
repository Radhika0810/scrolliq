"""
ScrollIQ - live web search that ranks pages by relevance, quality and prominence,
plus a website analyser with an SEO suggester.

Run it with:   python app.py
Then open:     http://localhost:5000
"""
import os
import time
from collections import defaultdict, deque
from datetime import datetime

from dotenv import load_dotenv
from flask import Flask, render_template, request, jsonify

load_dotenv()          # reads the .env file (api keys etc.) if it exists

import cache
import crawler
import scoring

app = Flask(__name__)

EXAMPLES = ["best python web framework", "how does gps work", "healthy breakfast ideas",
            "learn data structures online"]


# ------------------------------------------------------------ small helpers
@app.context_processor
def common_values():
    return {"year": datetime.utcnow().year}


hits = defaultdict(deque)


def too_many_requests(kind, limit=8, window=60):
    """Every search opens about 10 websites, so we allow only a few per minute per user."""
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "x").split(",")[0].strip()
    now = time.time()
    queue = hits[(kind, ip)]
    while queue and now - queue[0] > window:
        queue.popleft()
    if len(queue) >= limit:
        return True
    queue.append(now)
    return False


def get_search(query):
    """Search with a 10 minute cache. Returns (data, error_message)."""
    key = ("search", query.lower())
    data = cache.get(key)
    if data:
        return data, ""
    if too_many_requests("search"):
        return None, "Too many searches. Please wait a minute and try again."
    data = scoring.search_and_rank(query)
    if data["results"]:
        cache.put(key, data)
    return data, ""


def get_analysis(url):
    """Analyse a url with a 10 minute cache. Returns (result, error_message)."""
    url = crawler.clean_url(url)
    if not url:
        return None, "That does not look like a valid url."
    key = ("analyze", url)
    result = cache.get(key)
    if result:
        return result, ""
    if too_many_requests("analyze"):
        return None, "Too many requests. Please wait a minute and try again."
    result, error = scoring.analyze_site(url)
    if result:
        cache.put(key, result)
    return result, error


# -------------------------------------------------------------------- pages
@app.route("/")
def home():
    tab = "analyze" if request.args.get("tab") == "analyze" else "search"
    return render_template("index.html", tab=tab, examples=EXAMPLES)


@app.route("/search")
def search_page():
    q = request.args.get("q", "").strip()[:150]
    data, error = None, ""
    if q:
        data, error = get_search(q)
    return render_template("results.html", q=q, data=data, error=error)


@app.route("/analyze")
def analyze_page():
    url = request.args.get("url", "").strip()
    mode = "seo" if request.args.get("mode") == "seo" else "analyze"
    result, error = None, ""
    if url:
        result, error = get_analysis(url)
    return render_template("analyze.html", url=url, mode=mode, result=result, error=error)


@app.route("/how-it-works")
def how_it_works():
    return render_template("about.html", w=(scoring.W_RELEVANCE, scoring.W_QUALITY, scoring.W_PROMINENCE),
                           weights=scoring.FIELD_WEIGHTS)


# ---------------------------------------------------------------------- api
@app.route("/api/search")
def api_search():
    q = request.args.get("q", "").strip()[:150]
    if not q:
        return jsonify({"error": "missing q"}), 400
    data, error = get_search(q)
    if error:
        return jsonify({"error": error}), 429
    return jsonify({
        "query": q, "provider": data["provider"], "error": data["error"],
        "results": [{"rank": r["rank"], "engine_position": r["position"], "title": r["title"],
                     "url": r["url"], "scrolliq_score": r["final"], "relevance": r["relevance"],
                     "quality": r["quality"], "prominence": r["prominence"], "seo": r["seo"],
                     "load_time": r["load_time"]} for r in data["results"]],
    })


@app.route("/api/analyze")
def api_analyze():
    url = request.args.get("url", "").strip()
    if not url:
        return jsonify({"error": "missing url"}), 400
    result, error = get_analysis(url)
    if error:
        return jsonify({"error": error}), 400
    return jsonify({
        "url": result["features"]["url"], "verdict": result["verdict"], "scores": result["scores"],
        "visibility": result["visibility"], "strengths": result["strengths"],
        "weaknesses": result["weaknesses"],
        "seo_suggestions": result["report"]["suggestions"],
        "suggested_title": result["report"]["suggested_title"],
        "suggested_description": result["report"]["suggested_description"],
        "suggested_keywords": result["report"]["suggested_keywords"],
        "summary": result["content"]["summary"],
    })


# ------------------------------------------------------------------- errors
@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, message="We couldn't find that page."), 404


@app.errorhandler(500)
def server_error(e):
    return render_template("error.html", code=500, message="Something went wrong on our side."), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    if os.environ.get("WERKZEUG_RUN_MAIN") != "true":     # print only once
        print("\n  ScrollIQ is running ->  http://localhost:%d\n" % port)
    app.run(host="0.0.0.0", port=port, debug=True)
