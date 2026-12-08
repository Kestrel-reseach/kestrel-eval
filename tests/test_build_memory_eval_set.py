"""Hardware-free tests for the fresh memory-evaluation partition builder."""

from __future__ import annotations

import json
from pathlib import Path

from scripts import build_memory_eval_set as builder
from scripts import build_suite_v2 as bsv
from scripts.build_memory_eval_set import FAMILY_CAP, finalize, load_real


def test_finalize_assigns_fresh_ids_and_keeps_span() -> None:
    raw = [
        {
            "question": "When was X born?",
            "answer": "1900",
            "passage": "X (1900) was a painter.",
            "passage_id": "art-1",
            "passage_title": "X",
            "answer_span": [4, 8],
            "rule_family": "born_date",
            "source": "test",
        }
    ]
    items = finalize(raw, arm="real", start=1)
    assert items[0]["item_id"] == "kqa_mem_real_0001"
    assert items[0]["split"] == "memory_eval"
    assert items[0]["target"] == "1900"
    assert items[0]["metadata"]["answer_span"] == [4, 8]


def test_load_real_filters_frozen_and_caps_families(tmp_path: Path, monkeypatch: object) -> None:
    (tmp_path / "data").mkdir()
    corpus = tmp_path / "data" / "wikipedia_abstracts_5k.jsonl"
    corpus.write_text(
        json.dumps(
            {
                "title": "Person A",
                "abstract": "Person A (1900 – 1980) was a mathematician. Person A won prize P.",
                "article_id": "art-a",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(builder, "REPO_ROOT", tmp_path)  # type: ignore[attr-defined]
    monkeypatch.setattr(bsv, "get_50_exposed_v1_titles", lambda: set())  # type: ignore[attr-defined]
    items = load_real(tmp_path, "salt", set(), set(), target=3)
    assert items
    assert all(it["rule_family"] != "" for it in items)
    assert sum(1 for it in items if it["rule_family"] == "born_date") <= FAMILY_CAP
