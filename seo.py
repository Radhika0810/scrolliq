"""
seo.py
Checks a parsed page for seo errors, gives it a score out of 100
and makes suggestions (title, description, keywords).
"""
import re
from collections import Counter
from urllib.parse import urlparse

from textutils import WORD_RE, STOPWORDS


def _grade(score):
    if score >= 90:
        return "A", "Excellent"
    if score >= 75:
        return "B", "Good"
    if score >= 60:
        return "C", "Average"
    if score >= 40:
        return "D", "Poor"
    return "E", "Very poor"


def top_keywords(text, limit=10):
    """Most used words (without stopwords) and how much of the page they cover."""
    words = WORD_RE.findall((text or "").lower())
    total = len(words) or 1
    good = [w for w in words if len(w) >= 3 and w not in STOPWORDS and not w.isdigit()]
    counts = Counter(good).most_common(limit)
    return [{"word": w, "count": c, "density": round(c * 100.0 / total, 2)} for w, c in counts]


def top_phrases(text, limit=5):
    """Two word phrases that repeat on the page."""
    words = WORD_RE.findall((text or "").lower())
    pairs = []
    for a, b in zip(words, words[1:]):
        ok = all(len(w) >= 3 and w not in STOPWORDS and not w.isdigit() for w in (a, b))
        if ok and a != b:
            pairs.append("%s %s" % (a, b))
    return [{"phrase": p, "count": c} for p, c in Counter(pairs).most_common(limit) if c >= 2]


def _cut(text, limit):
    """Cut text to a limit without breaking a word in the middle."""
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-")


def _suggest_description(paragraphs, text):
    source = paragraphs or text or ""
    sentences = re.split(r"(?<=[.!?])\s+", source)
    result = ""
    for s in sentences:
        s = s.strip()
        if len(s) < 40:
            continue
        if len(result) + len(s) + 1 > 155:
            if not result:
                result = _cut(s, 155)
            break
        result = (result + " " + s).strip()
        if len(result) >= 110:
            break
    if not result:
        result = _cut(source, 155)
    return result


def _suggest_title(features, keywords):
    host = urlparse(features["url"]).netloc.replace("www.", "")
    if features["h1s"]:
        base = features["h1s"][0]
    elif keywords:
        base = " ".join(k["word"].capitalize() for k in keywords[:3])
    else:
        base = host
    if len(base) < 30 and host and host.lower() not in base.lower():
        base = "%s | %s" % (base, host)
    return _cut(base, 60)


def analyze(f):
    """f is the dict that crawler.parse_page() returns."""
    checks = []

    def add(key, name, max_pts, status, pts, message, tip=""):
        checks.append({"key": key, "name": name, "status": status, "points": pts,
                       "max_points": max_pts, "message": message, "tip": tip})

    # 1. title tag (15)
    n = len(f["title"])
    if n == 0:
        add("title", "Title tag", 15, "fail", 0, "The page has no title tag.",
            "Add a <title> of 30-60 characters with your main keyword in it.")
    elif n < 30:
        add("title", "Title tag", 15, "warn", 8, "Title is too short (%d characters)." % n,
            "Make the title 30-60 characters so it explains the page better.")
    elif n > 60:
        add("title", "Title tag", 15, "warn", 8,
            "Title is too long (%d characters), search results will cut it." % n,
            "Shorten the title to 60 characters or less.")
    else:
        add("title", "Title tag", 15, "pass", 15, "Title length is good (%d characters)." % n)

    # 2. meta description (15)
    n = len(f["description"])
    if n == 0:
        add("description", "Meta description", 15, "fail", 0, "The page has no meta description.",
            "Add a meta description of 70-160 characters that sums up the page.")
    elif n < 70:
        add("description", "Meta description", 15, "warn", 8,
            "Meta description is too short (%d characters)." % n,
            "Write 70-160 characters so users know what the page is about.")
    elif n > 160:
        add("description", "Meta description", 15, "warn", 8,
            "Meta description is too long (%d characters)." % n,
            "Keep it under 160 characters, the rest gets cut in search results.")
    else:
        add("description", "Meta description", 15, "pass", 15,
            "Meta description length is good (%d characters)." % n)

    # 3. meta keywords (5)
    if f["keywords"]:
        add("keywords", "Meta keywords", 5, "pass", 5, "Meta keywords are present.")
    else:
        add("keywords", "Meta keywords", 5, "warn", 0, "No meta keywords tag found.",
            "Add 5-10 comma separated keywords. Big search engines ignore them but ScrollIQ uses them.")

    # 4. h1 heading (10)
    n = len(f["h1s"])
    if n == 1:
        add("h1", "H1 heading", 10, "pass", 10, "The page has exactly one H1 heading.")
    elif n == 0:
        add("h1", "H1 heading", 10, "fail", 0, "The page has no H1 heading.",
            "Add one H1 heading that describes the main topic of the page.")
    else:
        add("h1", "H1 heading", 10, "warn", 5, "The page has %d H1 headings." % n,
            "Use only one H1 per page and use H2/H3 for the rest.")

    # 5. sub headings (5)
    n = len(f["h2s"])
    if n >= 2:
        add("h2", "Sub headings", 5, "pass", 5, "The page uses %d H2 sub headings." % n)
    elif n == 1:
        add("h2", "Sub headings", 5, "warn", 3, "Only one H2 sub heading found.",
            "Break the content into sections with more H2 headings.")
    else:
        add("h2", "Sub headings", 5, "warn", 0, "No H2 sub headings found.",
            "Break the content into sections with H2 headings.")

    # 6. image alt text (10)
    total, missing = f["images_total"], f["images_no_alt"]
    if total == 0:
        add("alt", "Image alt text", 10, "pass", 10, "No images on the page, nothing to fix.")
    elif missing == 0:
        add("alt", "Image alt text", 10, "pass", 10, "All %d images have alt text." % total)
    else:
        ratio = (total - missing) / float(total)
        add("alt", "Image alt text", 10, "warn" if ratio >= 0.5 else "fail", int(round(10 * ratio)),
            "%d of %d images have no alt text." % (missing, total),
            "Add a short alt description to every image (helps search and accessibility).")

    # 7. mobile viewport (8)
    if f["viewport"]:
        add("viewport", "Mobile friendly", 8, "pass", 8, "Viewport meta tag is present.")
    else:
        add("viewport", "Mobile friendly", 8, "fail", 0, "No viewport meta tag.",
            'Add <meta name="viewport" content="width=device-width, initial-scale=1">.')

    # 8. https (8)
    if f["https"]:
        add("https", "HTTPS", 8, "pass", 8, "The page is served over HTTPS.")
    else:
        add("https", "HTTPS", 8, "fail", 0, "The page is not using HTTPS.",
            "Install an SSL certificate and redirect http to https.")

    # 9. content length (10)
    n = f["word_count"]
    if n >= 300:
        add("content", "Content length", 10, "pass", 10, "The page has %d words." % n)
    elif n >= 150:
        add("content", "Content length", 10, "warn", 5, "The page has only %d words." % n,
            "Pages with 300+ words usually rank better. Add more useful content.")
    else:
        add("content", "Content length", 10, "fail", 0, "Thin content - only %d words." % n,
            "Add more useful text, aim for at least 300 words.")

    # 10. canonical (4)
    if f["canonical"]:
        add("canonical", "Canonical link", 4, "pass", 4, "Canonical link is present.")
    else:
        add("canonical", "Canonical link", 4, "warn", 0, "No canonical link found.",
            'Add <link rel="canonical" href="..."> to avoid duplicate content.')

    # 11. language (4)
    if f["lang"]:
        add("lang", "Language attribute", 4, "pass", 4, "Page language is set to '%s'." % f["lang"])
    else:
        add("lang", "Language attribute", 4, "warn", 0, "The <html> tag has no lang attribute.",
            'Use <html lang="en"> (or your language).')

    # 12. open graph (3)
    if f["og_title"]:
        add("og", "Social share tags", 3, "pass", 3, "Open Graph title is present.")
    else:
        add("og", "Social share tags", 3, "warn", 0, "No Open Graph tags found.",
            "Add og:title and og:description so the link looks good when shared.")

    # 13. speed (3)
    t = f["load_time"]
    if t < 2:
        add("speed", "Page speed", 3, "pass", 3, "Page loaded in %.2f seconds." % t)
    elif t < 4:
        add("speed", "Page speed", 3, "warn", 1, "Page took %.2f seconds to load." % t,
            "Compress images and use caching to load under 2 seconds.")
    else:
        add("speed", "Page speed", 3, "fail", 0, "Page was slow - %.2f seconds." % t,
            "Compress images, minify css/js and use caching.")

    score = sum(c["points"] for c in checks)
    grade, label = _grade(score)

    # keywords and suggestions
    keywords = top_keywords(f["text"])
    phrases = top_phrases(f["text"])

    suggestions = [c["tip"] for c in sorted(checks, key=lambda c: c["max_points"] - c["points"], reverse=True)
                   if c["status"] != "pass" and c["tip"]]

    if f.get("noindex"):
        suggestions.insert(0, "This page has a noindex robots tag, so search engines will not show it. "
                              "Remove it if you want the page to rank.")

    if keywords:
        main_word = keywords[0]["word"]
        if main_word not in f["title"].lower():
            suggestions.append("Your most used word is '%s' but it is not in the title. "
                               "Try to include it." % main_word)
        if f["description"] and main_word not in f["description"].lower():
            suggestions.append("Use the word '%s' in your meta description too." % main_word)
        if keywords[0]["density"] > 4 and keywords[0]["count"] >= 5:
            suggestions.append("The word '%s' covers %.1f%% of the text, which looks like keyword stuffing. "
                               "Keep it around 1-3%%." % (main_word, keywords[0]["density"]))

    suggested_keywords = [k["word"] for k in keywords[:6]] + [p["phrase"] for p in phrases[:2]]

    return {
        "score": score,
        "grade": grade,
        "label": label,
        "checks": checks,
        "suggestions": suggestions,
        "keywords": keywords,
        "phrases": phrases,
        "suggested_title": _suggest_title(f, keywords),
        "suggested_description": _suggest_description(f.get("paragraphs", ""), f["text"]),
        "suggested_keywords": suggested_keywords,
        "meta": {
            "url": f["url"],
            "title": f["title"],
            "description": f["description"],
            "keywords": f["keywords"],
            "h1s": f["h1s"][:5],
            "h2s": f["h2s"][:8],
            "images_total": f["images_total"],
            "images_no_alt": f["images_no_alt"],
            "internal_links": f["internal_links"],
            "external_links": f["external_links"],
            "word_count": f["word_count"],
            "load_time": f["load_time"],
            "lang": f["lang"],
            "https": f["https"],
        },
    }
