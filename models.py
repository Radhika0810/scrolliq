from datetime import datetime

from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class Admin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(60), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Page(db.Model):
    """One website / webpage that the admin has fed into the search engine."""
    id = db.Column(db.Integer, primary_key=True)
    url = db.Column(db.String(500), unique=True, nullable=False)

    # data pulled from the page
    title = db.Column(db.String(300), default="")
    description = db.Column(db.Text, default="")
    keywords = db.Column(db.Text, default="")
    headings = db.Column(db.Text, default="")      # h1/h2 text joined together
    content = db.Column(db.Text, default="")       # visible text of the page
    word_count = db.Column(db.Integer, default=0)
    status_code = db.Column(db.Integer, default=0)
    load_time = db.Column(db.Float, default=0.0)   # seconds

    # keywords typed in by the admin while adding the url (optional)
    extra_keywords = db.Column(db.String(300), default="")

    # scoring
    meta_score = db.Column(db.Integer, default=0)  # 0 - 100, based on page errors
    visits = db.Column(db.Integer, default=0)      # how many times users clicked it
    report_json = db.Column(db.Text, default="")   # full seo report saved as json

    crawl_error = db.Column(db.String(300), default="")
    is_active = db.Column(db.Boolean, default=True)
    added_on = db.Column(db.DateTime, default=datetime.utcnow)
    last_crawled = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def page_rank(self):
        """Rank out of 100 - 70% meta score, 30% visits (see ranker.py)."""
        from ranker import calc_page_rank
        return calc_page_rank(self.meta_score, self.visits)


class SearchLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    search_text = db.Column(db.String(300), nullable=False)
    result_count = db.Column(db.Integer, default=0)
    searched_at = db.Column(db.DateTime, default=datetime.utcnow)
