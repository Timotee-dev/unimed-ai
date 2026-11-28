"""
Recognise symptoms in what a user types, e.g.
    "my head dey pain me since yesterday and my feet is swollen, no fever"

Two passes:
  1. Exact phrase matching against each symptom's name and everyday synonyms
     (including Nigerian English and Pidgin), with simple negation handling.
  2. Character n-gram TF-IDF similarity over short word windows, which catches
     misspellings such as "diarea" or "headach".
"""
import re
from functools import lru_cache

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .knowledge import get_snapshot

NEGATIONS = {"no", "not", "without", "never", "dont", "don't", "doesnt", "doesn't", "didnt", "didn't", "none", "nor", "neither", "no-"}
NEGATION_PHRASES = ("i don't have", "i dont have", "i do not have", "there is no", "there's no", "not having")
FUZZY_THRESHOLD = 0.72
STOPWORDS = {"i", "my", "me", "and", "the", "a", "is", "am", "are", "have", "has", "been", "since", "for", "it", "of", "with", "dey", "de", "na", "o", "so", "very", "too", "also", "feel", "feeling", "get", "got", "some", "when", "in", "on", "at", "to"}


def normalise(text):
    text = (text or "").lower()
    text = text.replace("’", "'")
    text = re.sub(r"[^a-z0-9'\s-]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _phrases(snapshot):
    rows = []
    for code, info in snapshot.symptoms.items():
        for phrase in {info["name"], *info["synonyms"]}:
            norm = normalise(phrase)
            if len(norm) >= 3:
                rows.append((norm, code))
    rows.sort(key=lambda r: -len(r[0]))  # longest phrases first
    return rows


@lru_cache(maxsize=4)
def _index(fingerprint):
    snapshot = get_snapshot()
    rows = _phrases(snapshot)
    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 4), min_df=1)
    matrix = vectorizer.fit_transform([phrase for phrase, _ in rows])
    return rows, vectorizer, matrix


def _is_negated(tokens_before):
    window = tokens_before[-4:]
    if any(tok in NEGATIONS for tok in window):
        return True
    joined = " ".join(tokens_before[-5:])
    return any(joined.endswith(p) or p in joined for p in NEGATION_PHRASES)


def extract_symptoms(text):
    """Return {symptom_code: True/False}. False means the user said they don't have it."""
    snapshot = get_snapshot()
    rows, vectorizer, matrix = _index(snapshot.fingerprint)
    clean = normalise(text)
    if not clean:
        return {}

    found = {}
    consumed = clean
    for phrase, code in rows:
        pattern = r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])"
        for match in re.finditer(pattern, consumed):
            before = consumed[: match.start()].split()
            # a sentence break resets negation
            clause = re.split(r"\b(but|and|however|though)\b", " ".join(before))[-1].split()
            present = not _is_negated(clause)
            if code not in found or present:
                found[code] = present
        consumed = re.sub(pattern, " " + "_" * len(phrase) + " ", consumed)

    # Fuzzy pass over the words not yet matched
    words = [w for w in consumed.split() if not w.startswith("_")]
    windows = []
    for size in (1, 2, 3):
        for i in range(len(words) - size + 1):
            chunk = words[i : i + size]
            if all(w in STOPWORDS for w in chunk):
                continue
            windows.append((" ".join(chunk), i))
    if windows:
        sims = cosine_similarity(vectorizer.transform([w for w, _ in windows]), matrix)
        for (window, idx), row in zip(windows, sims):
            best = row.argmax()
            if row[best] >= FUZZY_THRESHOLD and len(window) >= 4:
                code = rows[best][1]
                if code not in found:
                    found[code] = not _is_negated(words[:idx])
    return found


def search_symptoms(query, limit=10):
    """Rank symptom codes for a search box query."""
    snapshot = get_snapshot()
    rows, vectorizer, matrix = _index(snapshot.fingerprint)
    q = normalise(query)
    if not q:
        return []
    scores = {}
    sims = cosine_similarity(vectorizer.transform([q]), matrix)[0]
    for (phrase, code), sim in zip(rows, sims):
        bonus = 0.5 if phrase.startswith(q) else (0.25 if q in phrase else 0)
        score = sim + bonus
        if score > scores.get(code, 0):
            scores[code] = score
    ranked = sorted((c for c, s in scores.items() if s >= 0.3), key=lambda c: -scores[c])
    return ranked[:limit]
