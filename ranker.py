"""
ranker.py
The search part of ScrollIQ.

1. Every page is turned into  {word: weighted count}  (an index).
   Words in the title count more than words in the body.
2. A query is matched with the index using TF-IDF.
3. Final order of results = relevance + meta score + visits.
"""
import math
import re
from collections import defaultdict

from flask import g
from markupsafe import Markup, escape
from sqlalchemy import func

from models import db, Page
from textutils import tokenize, stem_all

# a word found in the title is worth more than a word found in the body
FIELD_WEIGHTS = {"title": 5, "keywords": 3, "headings": 3, "description": 2, "content": 1}

# how the final result order is decided
RELEVANCE_W = 0.65
META_W = 0.25
VISITS_W = 0.10


# ---------------------------------------------------------------- page rank
def get_max_visits():
    """Highest visit count in the database (cached for the current request)."""
    if "max_visits" not in g:
        g.max_visits = db.session.query(func.max(Page.visits)).scalar() or 0
    return g.max_visits


def visit_score(visits, max_visits):
    """Turn visits into 0-100. Log scale so one very popular page doesn't kill the rest."""
    if visits <= 0 or max_visits <= 0:
        return 0.0
    return 100.0 * math.log(1 + visits) / math.log(1 + max_visits)


def calc_page_rank(meta_score, visits, max_visits=None):
    """Page rank (0-100) = 70% meta score + 30% visit score."""
    if max_visits is None:
        max_visits = get_max_visits()
    return round(0.7 * meta_score + 0.3 * visit_score(visits, max_visits), 1)


# ------------------------------------------------------------------- index
class SearchIndex:
    def __init__(self):
        self.signature = None
        self.docs = {}                  # page id -> {term: weighted count}
        self.df = defaultdict(int)      # term -> in how many pages it appears

    def build(self, pages):
        self.docs = {}
        self.df = defaultdict(int)
        for p in pages:
            fields = {
                "title": p.title,
                "keywords": "%s %s" % (p.keywords, p.extra_keywords),
                "headings": p.headings,
                "description": p.description,
                "content": p.content,
            }
            tf = defaultdict(float)
            for field, text in fields.items():
                for term in stem_all(tokenize(text)):
                    tf[term] += FIELD_WEIGHTS[field]
            self.docs[p.id] = tf
            for term in tf:
                self.df[term] += 1

    def refresh_if_needed(self):
        """Rebuild only when pages were added / removed / re-crawled."""
        count, latest = (db.session.query(func.count(Page.id), func.max(Page.last_crawled))
                         .filter(Page.is_active.is_(True)).one())
        signature = (count, str(latest))
        if signature != self.signature:
            self.build(Page.query.filter(Page.is_active.is_(True)).all())
            self.signature = signature

    def score(self, terms):
        """TF-IDF score for every page that contains at least one query word."""
        n = len(self.docs)
        scores = {}
        for page_id, tf in self.docs.items():
            total, matched = 0.0, 0
            for term in terms:
                if term in tf:
                    idf = math.log(1 + n / self.df[term])
                    total += (1 + math.log(tf[term])) * idf
                    matched += 1
            if matched:
                # pages that contain all the words should come first
                coverage = matched / float(len(terms))
                scores[page_id] = total * (coverage ** 1.5)
        return scores


index = SearchIndex()


# ---------------------------------------------------------------- snippets
def highlight(text, words):
    """Escape the text and wrap the matching words in <mark>."""
    if not words:
        return Markup(escape(text))
    options = "|".join(re.escape(w) for w in sorted(set(words), key=len, reverse=True))
    pattern = re.compile(r"(\b(?:%s)\w*)" % options, re.I)
    out = []
    for i, part in enumerate(pattern.split(text)):
        out.append(Markup("<mark>%s</mark>") % part if i % 2 == 1 else escape(part))
    return Markup("").join(out)


def make_snippet(page, words, size=220):
    description = page.description or ""
    if any(w in description.lower() for w in words):
        return highlight(description[:size], words)

    text = page.content or ""
    lower = text.lower()
    positions = [lower.find(w) for w in words if lower.find(w) != -1]
    if positions:
        begin = max(0, min(positions) - 60)
        piece = ("... " if begin > 0 else "") + text[begin:begin + size] + " ..."
        return highlight(piece, words)
    return highlight(description or text[:size], words)


# ------------------------------------------------------------------ search
def search(query, limit=30):
    """Returns (list of result dicts, the words that were searched)."""
    index.refresh_if_needed()

    words = tokenize(query)
    if not words:                       # user typed only stopwords like "the"
        words = tokenize(query, drop_stopwords=False)
    terms = list(dict.fromkeys(stem_all(words)))
    if not terms:
        return [], words

    scores = index.score(terms)
    if not scores:
        return [], words

    pages = {p.id: p for p in Page.query.filter(Page.id.in_(list(scores))).all()}
    best = max(scores.values())
    max_visits = get_max_visits()

    results = []
    for page_id, raw in scores.items():
        page = pages.get(page_id)
        if page is None:
            continue
        relevance = raw / best
        visits_part = visit_score(page.visits, max_visits) / 100.0
        final = RELEVANCE_W * relevance + META_W * (page.meta_score / 100.0) + VISITS_W * visits_part
        results.append({
            "page": page,
            "match": int(round(relevance * 100)),
            "page_rank": calc_page_rank(page.meta_score, page.visits, max_visits),
            "final": final,
            "snippet": make_snippet(page, words),
        })

    results.sort(key=lambda r: r["final"], reverse=True)
    return results[:limit], words
