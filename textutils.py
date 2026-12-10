import re

# words that don't help in searching, so we skip them
STOPWORDS = set("""
a about above after again against all am an and any are as at be because been before being below
between both but by can did do does doing down during each few for from further had has have having
he her here hers him his how i if in into is it its just me more most my no nor not now of off on once
only or other our out over own same she should so some such than that the their them then there these
they this those through to too under until up very was we were what when where which while who whom why
will with you your yours would could also may might shall us one two get got like using use used new
""".split())

WORD_RE = re.compile(r"[a-z0-9]+")


def tokenize(text, drop_stopwords=True):
    """Lowercase the text and break it into words."""
    words = WORD_RE.findall((text or "").lower())
    words = [w for w in words if len(w) >= 2]
    if drop_stopwords:
        words = [w for w in words if w not in STOPWORDS]
    return words


def stem(word):
    """Very small stemmer so 'engines' and 'engine' (or 'ranking' and 'rank') match."""
    if len(word) <= 3 or word.endswith("ss"):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("ing") and len(word) >= 7:
        return word[:-3]
    if word.endswith("ed") and len(word) >= 6:
        return word[:-2]
    if word.endswith("es") and len(word) > 4 and word[:-2].endswith(("s", "x", "z", "ch", "sh")):
        return word[:-2]
    if word.endswith("s") and not word.endswith("us"):
        return word[:-1]
    return word


def stem_all(words):
    return [stem(w) for w in words]
