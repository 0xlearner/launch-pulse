"""Scores the labelled evaluation set (seed sentiment_gold) with the production scorer, plus a
baseline without the domain lexicon, so the lexicon's effect is measurable."""

import pyarrow as pa

from launch_pulse.sentiment import Scorer


def _table(rel):
    t = rel.arrow()
    return t.read_all() if hasattr(t, "read_all") else t


def model(dbt, session):
    dbt.config(materialized="table")
    gold = _table(dbt.ref("sentiment_gold"))
    lex = _table(dbt.ref("sentiment_lexicon_overrides"))
    tuned = Scorer(zip(lex.column("token").to_pylist(), lex.column("valence").to_pylist(), strict=True))
    baseline = Scorer()

    out = {
        k: []
        for k in (
            "content_id",
            "platform",
            "content_type",
            "label",
            "predicted",
            "predicted_baseline",
            "compound",
        )
    }
    for cid, platform, ctype, text, lab in zip(
        *(gold.column(c).to_pylist() for c in ("content_id", "platform", "content_type", "text", "label")),
        strict=True,
    ):
        t = tuned.score(text) or (0.0, "neutral")
        b = baseline.score(text) or (0.0, "neutral")
        for k, v in zip(out, (cid, platform, ctype, lab, t[1], b[1], t[0]), strict=True):
            out[k].append(v)
    return pa.table(out)
