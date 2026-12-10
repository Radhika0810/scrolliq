# ScrollIQ

**Webpage Ranking Search Engine with SEO Suggester** - built with Python and Flask.

Search anything like on Google. ScrollIQ takes the top web results, opens every page,
and ranks them by **relevance**, **quality (efficiency)** and **prominence**, and tells you why.
You can also paste any live link to see how efficient and prominent the website is,
what content is inside it, and how to improve its SEO.

## Features

- Live web search (DuckDuckGo by default, Brave / Google if you add a key)
- Every result is opened and scored: relevance, quality, prominence, final ScrollIQ score
- Results are re-ranked, with reasons ("All words in title", "Slow - 5 s", "No HTTPS" ...)
- Compare ScrollIQ ranking with the original search engine order
- Website analyser: efficiency, prominence, strengths and weaknesses
- Content inside the page: key points summary, outline, reading time, readability
- SEO suggester: 13 checks, fixes by importance, suggested title, description and keywords
- JSON api: `/api/search?q=python` and `/api/analyze?url=https://www.python.org`

## Run on Windows

1. Install Python 3.10+ (tick **Add Python to PATH**)
2. Double-click `SETUP.bat` (one time)
3. Double-click `START.bat`
4. Open http://localhost:5000

Or in a terminal:

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

## Optional: stable search with an api key

Copy `.env.example` to `.env` and paste a Brave or Google key. No key is needed to start.

## Deploy on Render (free)

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app --timeout 120`
- No database is needed. Optional environment variables: `BRAVE_API_KEY`, `GOOGLE_API_KEY`, `GOOGLE_CSE_ID`

## Project structure

```
scrolliq/
  app.py        routes: search, analyse, api
  providers.py  gets web results (DuckDuckGo / Brave / Google)
  crawler.py    opens a url and reads the page
  scoring.py    relevance, quality, prominence, ranking, analyser
  seo.py        13 seo checks + suggestions
  content.py    summary, outline, readability
  textutils.py  tokenizer, stop words, stemmer
  cache.py      10 minute cache
  templates/    html pages
  static/       css + js
```
