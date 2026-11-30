"""Sentiment scoring shared by the dbt models (int_content__sentiment, int_sentiment_gold_eval).

VADER with a domain lexicon: GTA talk is full of words VADER scores as very negative ("kill" -3.7,
"crime" -2.5, "gun" -1.4) and gaming slang it reads backwards ("sick", "insane" = praise).
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

URL = re.compile(r"https?://\S+")
TAG = re.compile(r"[@#](\w+)")
# VADER's customary ±0.05 band calls most jokes/emoji-laden neutral posts positive. On the labelled set
# (seed sentiment_gold) ±0.3 scores 0.57 vs 0.52, and a 2-fold check (tune on one half, score the other)
# confirmed the gain (+3-4 pts). See ops_sentiment_accuracy.
POSITIVE_AT, NEGATIVE_AT = 0.3, -0.3
SCORED_LANGUAGES = {None, "en", "un"}  # VADER is English-only; TikTok tags unknown text as "un"


def clean(text: str | None) -> str:
    return TAG.sub(r"\1", URL.sub(" ", text or "")).strip()


def label(compound: float) -> str:
    if compound >= POSITIVE_AT:
        return "positive"
    return "negative" if compound <= NEGATIVE_AT else "neutral"


class Scorer:
    def __init__(self, overrides: Iterable[tuple[str, float]] = ()):
        self._vader = SentimentIntensityAnalyzer()
        for token, valence in overrides:
            self._vader.lexicon[str(token).lower()] = float(valence)

    def score(self, text: str | None, language: str | None = None) -> tuple[float, str] | None:
        """(compound, label), or None when the text is empty or not English."""
        cleaned = clean(text)
        if not cleaned or language not in SCORED_LANGUAGES:
            return None
        compound = self._vader.polarity_scores(cleaned)["compound"]
        return compound, label(compound)
