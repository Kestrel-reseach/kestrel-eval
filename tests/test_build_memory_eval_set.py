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


def test_finalize_accepts_fictional_suite_items() -> None:
    from evaluation.generators.fictional_qa_generator import generate_fictional_locked_items

    personas = [["Test Persona One", "1 January 1850", "2 February 1920", "chemist", "Alpha Prize"]]
    _, raw_fictional = generate_fictional_locked_items(personas, expected_count=4)
    items = finalize(raw_fictional, arm="fictional_entity", start=1)
    assert len(items) == 4
    assert items[0]["item_id"] == "kqa_mem_fictional_entity_0001"
    assert items[0]["target"] == "1 January 1850"
    assert items[0]["question"] == "When was Test Persona One born?"
    assert items[0]["metadata"]["passage_title"] == "Test Persona One"


def test_reserve_sibling_passage_id_does_not_block_fresh_question(
    tmp_path: Path, monkeypatch: object
) -> None:
    import hashlib
    import sys

    (tmp_path / "data").mkdir()
    articles = [
        {
            "title": "Scholar A",
            "abstract": "Scholar A (1900 – 1980) was a botanist. Scholar A won the Green Medal.",
            "article_id": "art-scholar-a",
        }
    ]
    (tmp_path / "data" / "wikipedia_abstracts_5k.jsonl").write_text(
        "\n".join(json.dumps(a) for a in articles) + "\n", encoding="utf-8"
    )
    reserve_dir = tmp_path / "reserve_test"
    reserve_dir.mkdir()
    used_prompt = (
        "Passage:\nScholar A (1900 – 1980) was a botanist. Scholar A won the Green Medal.\n\n"
        "Question: When was Scholar A born?\nAnswer:"
    )
    (reserve_dir / "knowledge_qa.jsonl").write_text(
        json.dumps(
            {
                "item_id": "kqa_res_0001",
                "prompt": used_prompt,
                "metadata": {"passage_id": "art-scholar-a"},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / "memory_eval_seed.env").write_text(
        "RESERVE_SEED=20261209\nRESERVE_SALT=test_salt\n", encoding="utf-8"
    )
    personas = [
        [f"Fict Person {i}", "1 May 1840", "2 June 1910", "painter", f"Prize {i}"] for i in range(2)
    ]
    (tmp_path / "memory_eval_personas.json").write_text(json.dumps(personas), encoding="utf-8")

    monkeypatch.setattr(builder, "REPO_ROOT", tmp_path)  # type: ignore[attr-defined]
    monkeypatch.setattr(builder, "TARGET", 10)  # type: ignore[attr-defined]
    monkeypatch.setattr(builder, "REAL_ITEMS", 2)  # type: ignore[attr-defined]
    monkeypatch.setattr(bsv, "get_50_exposed_v1_titles", lambda: set())  # type: ignore[attr-defined]
    monkeypatch.setattr(sys, "argv", ["build_memory_eval_set.py", "--private-dir", str(tmp_path)])
    builder.main()

    out_path = tmp_path / "memory_eval_set" / "knowledge_qa.jsonl"
    built = [json.loads(line) for line in out_path.read_text(encoding="utf-8").splitlines()]
    assert len(built) == 10
    assert hashlib.sha256(used_prompt.encode("utf-8")).hexdigest() not in {
        hashlib.sha256(it["prompt"].encode("utf-8")).hexdigest() for it in built
    }
