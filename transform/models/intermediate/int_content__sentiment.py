"""VADER sentiment per content row with the domain lexicon (seed sentiment_lexicon_overrides).
Scoring lives in launch_pulse.sentiment, shared with the evaluation model int_sentiment_gold_eval."""

import pyarrow as pa

from launch_pulse.sentiment import Scorer


def _table(rel):
    t = rel.arrow()
    return t.read_all() if hasattr(t, "read_all") else t  # newer duckdb returns a RecordBatchReader


def model(dbt, session):
    dbt.config(materialized="table")
    content = _table(dbt.ref("int_content__unified"))
    lex = _table(dbt.ref("sentiment_lexicon_overrides"))
    scorer = Scorer(zip(lex.column("token").to_pylist(), lex.column("valence").to_pylist(), strict=True))

    ids, compound, labels, scored = [], [], [], []
    for cid, text, lang in zip(
        content.column("content_id").to_pylist(),
        content.column("text").to_pylist(),
        content.column("language").to_pylist(),
        strict=True,
    ):
        result = scorer.score(text, lang)
        ids.append(cid)
        compound.append(result[0] if result else None)
        labels.append(result[1] if result else None)
        scored.append(result is not None)

    return pa.table(
        {
            "content_id": pa.array(ids, pa.string()),
            "sentiment_compound": pa.array(compound, pa.float64()),
            "sentiment_label": pa.array(labels, pa.string()),
            "is_scored": pa.array(scored, pa.bool_()),
        }
    )
