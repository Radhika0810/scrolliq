"""
content.py
Understands the content of a page: short summary, outline, reading time, readability.
"""
import re

from seo import top_keywords
from textutils import WORD_RE

SENT_RE = re.compile(r"(?<=[.!?])\s+")


def summarize(source, n=3):
    """Pick the n sentences that contain the most important words (extractive summary)."""
    sentences = [s.strip() for s in SENT_RE.split(source or "") if 40 <= len(s.strip()) <= 300]
    if not sentences:
        return []
    keywords = {k["word"]: k["count"] for k in top_keywords(source, 15)}
    scored = []
    for index, sentence in enumerate(sentences):
        words = WORD_RE.findall(sentence.lower())
        score = sum(keywords.get(w, 0) for w in set(words)) / (len(words) ** 0.5 or 1)
        scored.append((score, index))
    best = sorted(sorted(scored, reverse=True)[:n], key=lambda x: x[1])
    return [sentences[i] for _, i in best]


def count_syllables(word):
    word = word.lower()
    count = len(re.findall(r"[aeiouy]+", word))
    if word.endswith("e") and count > 1 and not word.endswith("le"):
        count -= 1
    return max(1, count)


def readability(text):
    """Flesch reading ease: higher score = easier to read."""
    words = re.findall(r"[A-Za-z']+", text or "")
    if len(words) < 30:
        return None
    sentences = max(1, len([s for s in SENT_RE.split(text) if s.strip()]))
    syllables = sum(count_syllables(w) for w in words)
    score = 206.835 - 1.015 * (len(words) / sentences) - 84.6 * (syllables / len(words))
    score = max(0, min(100, round(score)))
    if score >= 80:
        label = "Very easy to read"
    elif score >= 60:
        label = "Plain English, easy to read"
    elif score >= 50:
        label = "Fairly difficult"
    elif score >= 30:
        label = "Difficult"
    else:
        label = "Very difficult"
    return {"score": score, "label": label, "words_per_sentence": round(len(words) / sentences, 1)}


def _cut(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + " ..."


def describe(f):
    """Everything we show in the 'Content' tab."""
    source = f.get("paragraphs") or f["text"]
    return {
        "summary": summarize(source),
        "preview": _cut(source, 700),
        "outline": f.get("outline", []),
        "word_count": f["word_count"],
        "reading_minutes": max(1, round(f["word_count"] / 200.0)),
        "readability": readability(source),
    }
