"""VADER sentiment for every content row, with a domain lexicon (seed sentiment_lexicon_overrides).

GTA talk is full of words VADER scores as very negative ("kill" -3.7, "crime" -2.5, "gun" -1.4) and
gaming slang it reads backwards ("sick", "insane" = praise). The overrides fix both. Non-English TikTok
comments get no score (VADER is English-only).
"""

import re

import pyarrow as pa
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

URL = re.compile(r"https?://\S+")
MENTION = re.compile(r"[@#](\w+)")
POS, NEG = 0.05, -0.05


def clean(text: str) -> str:
    text = URL.sub(" ", text)
    return MENTION.sub(r"\1", text).strip()


def model(dbt, session):
    dbt.config(materialized="table")
    content = dbt.ref("int_content__unified").arrow()
    if hasattr(content, "read_all"):  # newer duckdb returns a RecordBatchReader
        content = content.read_all()
    overrides = dbt.ref("sentiment_lexicon_overrides").arrow()
    if hasattr(overrides, "read_all"):
        overrides = overrides.read_all()

    analyzer = SentimentIntensityAnalyzer()
    for token, valence in zip(
        overrides.column("token").to_pylist(), overrides.column("valence").to_pylist(), strict=True
    ):
        analyzer.lexicon[str(token).lower()] = float(valence)

    ids, compound, label, scored = [], [], [], []
    for cid, text, lang in zip(
        content.column("content_id").to_pylist(),
        content.column("text").to_pylist(),
        content.column("language").to_pylist(),
        strict=True,
    ):
        cleaned = clean(text or "")
        if not cleaned or (lang is not None and lang not in ("en", "un")):
            ids.append(cid)
            compound.append(None)
            label.append(None)
            scored.append(False)
            continue
        c = analyzer.polarity_scores(cleaned)["compound"]
        ids.append(cid)
        compound.append(c)
        label.append("positive" if c >= POS else "negative" if c <= NEG else "neutral")
        scored.append(True)

    return pa.table(
        {
            "content_id": pa.array(ids, pa.string()),
            "sentiment_compound": pa.array(compound, pa.float64()),
            "sentiment_label": pa.array(label, pa.string()),
            "is_scored": pa.array(scored, pa.bool_()),
        }
    )
