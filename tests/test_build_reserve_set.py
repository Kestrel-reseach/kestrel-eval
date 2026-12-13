"""Hardware-free tests for the reserve-set builder wrapper."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scripts import build_reserve_set as reserve_builder
from scripts import build_suite_v2 as bsv
from scripts.build_reserve_set import (
    RESERVE_GROUPS,
    build_reserve,
    check_no_overlap,
    finalize,
    frozen_fingerprints,
    is_fresh,
    parse_reserve_credentials,
    prompt_fingerprints,
)


def test_parse_reserve_credentials() -> None:
    text = "# comment\nRESERVE_SEED=42\nRESERVE_SALT='a b c'\n"
    assert parse_reserve_credentials(text) == (42, "a b c")
    with pytest.raises(ValueError, match="RESERVE_SEED"):
        parse_reserve_credentials("RESERVE_SALT=x\n")


def test_finalize_assigns_reserve_only_ids() -> None:
    items = finalize([{"prompt": "a", "arm": "synthetic"}], "math")
    assert items[0]["item_id"] == "math_reserve_0001"
    assert items[0]["split"] == "reserve_test"
    assert items[0]["arm"] == "synthetic"
    assert items[0]["template_family"] == "general"


def test_prompt_fingerprints_ignore_item_id() -> None:
    a = [{"item_id": "x", "prompt": "same"}, {"item_id": "y", "prompt": "other"}]
    b = [{"item_id": "z", "prompt": "same"}]
    assert prompt_fingerprints(a) & prompt_fingerprints(b) != set()


def test_check_no_overlap_detects_frozen_prompt_reuse(tmp_path: Path) -> None:
    private = tmp_path / "private"
    locked = private / "locked_test"
    locked.mkdir(parents=True)
    (locked / "math.jsonl").write_text(
        json.dumps({"item_id": "math_lock_0001", "prompt": "frozen prompt"}) + "\n",
        encoding="utf-8",
    )
    reserve = {"math": [{"item_id": "math_reserve_0001", "prompt": "fresh prompt"}]}
    assert check_no_overlap(reserve, private) == {
        "train": 0,
        "validation": 0,
        "locked_test": 0,
    }
    reserve["math"][0]["prompt"] = "frozen prompt"
    with pytest.raises(ValueError, match="overlaps"):
        check_no_overlap(reserve, private)


def _items(prefix: str, count: int, start: int = 0) -> list[dict[str, Any]]:
    return [
        {
            "prompt": f"{prefix} {i}",
            "metadata": {"original_id": f"{prefix}-{i}"},
        }
        for i in range(start, start + count)
    ]


def _synthetic(n: int, *, seed: int, seen_prompts: set[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    i = 0
    while len(out) < n:
        prompt = f"synthetic {seed} {i}"
        i += 1
        normalised = " ".join(prompt.lower().split())
        if normalised in seen_prompts:
            continue
        out.append({"prompt": prompt, "metadata": {"original_id": prompt}})
        seen_prompts.add(normalised)
    return out


def test_build_reserve_exercises_real_selection_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    private = tmp_path / "private"
    locked = private / "locked_test"
    locked.mkdir(parents=True)
    # Frozen conflicts: one public prompt and one synthetic prompt.
    conflicts = [
        {"item_id": "math_lock_0001", "prompt": "gsm 250"},
        {"item_id": "math_lock_0002", "prompt": "synthetic 20261205 3"},
    ]
    (locked / "math.jsonl").write_text(
        "".join(json.dumps(it) + "\n" for it in conflicts), encoding="utf-8"
    )

    monkeypatch.setattr(
        bsv, "load_raw_gsm8k", lambda: (_items("gsm", 400), _items("gsmtrain", 200))
    )
    monkeypatch.setattr(
        bsv, "load_raw_arc_challenge", lambda: (_items("arc", 500), _items("arctrain", 300))
    )
    monkeypatch.setattr(
        bsv,
        "load_raw_mmlu_by_subject",
        lambda: {
            s: _items(f"mmlu-{s}", 25 if i < 3 else 120) for i, s in enumerate(bsv.MMLU_10_SUBJECTS)
        },
    )
    monkeypatch.setattr(bsv, "load_raw_mbpp", lambda: _items("mbpp", 200))
    monkeypatch.setattr(
        reserve_builder,
        "load_reserve_wikipedia_qa",
        lambda **kwargs: {"locked_test": _items("wikipedia", 200)},
    )
    monkeypatch.setattr(bsv, "get_50_exposed_v1_titles", lambda: set())
    monkeypatch.setattr(
        bsv,
        "generate_math_suite",
        lambda n, seed, seen_prompts: _synthetic(n, seed=seed, seen_prompts=seen_prompts),
    )
    monkeypatch.setattr(
        bsv,
        "generate_code_suite",
        lambda n, seed, seen_prompts: _synthetic(n, seed=seed, seen_prompts=seen_prompts),
    )
    monkeypatch.setattr(
        bsv,
        "generate_memory_probe_suite",
        lambda n, stale_fact_count, seed, seen_prompts: _synthetic(
            n, seed=seed, seen_prompts=seen_prompts
        ),
    )
    monkeypatch.setattr(
        bsv,
        "generate_fictional_locked_items",
        lambda personas: ([{"id": "doc"}], _items("fictional", 100)),
    )

    partitions = build_reserve(private, 20261205, "reserve_salt", [{"name": "x"}])
    assert set(partitions) == set(RESERVE_GROUPS)
    assert sum(len(items) for items in partitions.values()) == 1250
    frozen_ids, frozen_hashes, _ = frozen_fingerprints(private)
    assert (
        not prompt_fingerprints([it for group in partitions.values() for it in group])
        & frozen_hashes
    )
    assert check_no_overlap(partitions, private)["locked_test"] == 0
    assert len(partitions["knowledge_mcq"]) == 300
    assert {it["prompt"].split(" ")[0] for it in partitions["knowledge_mcq"]} >= {
        f"mmlu-{s}" for s in bsv.MMLU_10_SUBJECTS
    }
    assert frozen_ids


def test_is_fresh_ignores_temporary_ids_before_finalize() -> None:
    item = {"item_id": "kqa_lock_0001", "prompt": "fresh prompt"}
    frozen = {"kqa_lock_0001"}
    assert is_fresh(item, frozen, set(), check_item_id=False)
    assert not is_fresh(item, frozen, set())


def test_build_reserve_with_custom_out_name_excludes_consumed_reserve(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    private = tmp_path / "private"
    consumed = private / "reserve_test"
    consumed.mkdir(parents=True)
    # Mark gsm-0..199 as already consumed in reserve_test (same prompts that
    # gsm_remaining would otherwise re-select).
    (consumed / "math.jsonl").write_text(
        "".join(
            json.dumps(
                {
                    "item_id": f"math_reserve_{idx:04d}",
                    "prompt": f"gsm {i}",
                    "metadata": {"original_id": f"gsm-{i}"},
                }
            )
            + "\n"
            for idx, i in enumerate(range(200), 1)
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        bsv, "load_raw_gsm8k", lambda: (_items("gsm", 500), _items("gsmtrain", 200))
    )
    monkeypatch.setattr(
        bsv, "load_raw_arc_challenge", lambda: (_items("arc", 500), _items("arctrain", 300))
    )
    monkeypatch.setattr(
        bsv,
        "load_raw_mmlu_by_subject",
        lambda: {
            s: _items(f"mmlu-{s}", 25 if i < 3 else 120) for i, s in enumerate(bsv.MMLU_10_SUBJECTS)
        },
    )
    monkeypatch.setattr(bsv, "load_raw_mbpp", lambda: _items("mbpp", 200))
    monkeypatch.setattr(
        reserve_builder,
        "load_reserve_wikipedia_qa",
        lambda **kwargs: {"locked_test": _items("wikipedia", 200)},
    )
    monkeypatch.setattr(bsv, "get_50_exposed_v1_titles", lambda: set())
    monkeypatch.setattr(
        bsv,
        "generate_math_suite",
        lambda n, seed, seen_prompts: _synthetic(n, seed=seed, seen_prompts=seen_prompts),
    )
    monkeypatch.setattr(
        bsv,
        "generate_code_suite",
        lambda n, seed, seen_prompts: _synthetic(n, seed=seed, seen_prompts=seen_prompts),
    )
    monkeypatch.setattr(
        bsv,
        "generate_memory_probe_suite",
        lambda n, stale_fact_count, seed, seen_prompts: _synthetic(
            n, seed=seed, seen_prompts=seen_prompts
        ),
    )
    monkeypatch.setattr(
        bsv,
        "generate_fictional_locked_items",
        lambda personas: ([{"id": "doc"}], _items("fictional", 100)),
    )

    out_dir = private / "falcon_test"
    partitions = build_reserve(
        private, 20261210, "falcon_salt", [{"name": "x"}], out_name="falcon_test", out_dir=out_dir
    )
    assert partitions["math"][0]["item_id"] == "math_falcon_test_0001"
    assert partitions["math"][0]["split"] == "falcon_test"
    assert check_no_overlap(partitions, private, out_dir=out_dir) == {
        "train": 0,
        "validation": 0,
        "reserve_test": 0,
    }


def test_build_reserve_checkable_only_skips_wikipedia_pool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    private = tmp_path / "private"
    private.mkdir(parents=True)

    def _no_wikipedia(**kwargs: object) -> None:
        raise AssertionError("checkable-only build must not load Wikipedia QA")

    monkeypatch.setattr(
        bsv, "load_raw_gsm8k", lambda: (_items("gsm", 400), _items("gsmtrain", 200))
    )
    monkeypatch.setattr(
        bsv, "load_raw_arc_challenge", lambda: (_items("arc", 500), _items("arctrain", 300))
    )
    monkeypatch.setattr(
        bsv,
        "load_raw_mmlu_by_subject",
        lambda: {
            s: _items(f"mmlu-{s}", 25 if i < 3 else 120) for i, s in enumerate(bsv.MMLU_10_SUBJECTS)
        },
    )
    monkeypatch.setattr(bsv, "load_raw_mbpp", lambda: _items("mbpp", 200))
    monkeypatch.setattr(reserve_builder, "load_reserve_wikipedia_qa", _no_wikipedia)
    monkeypatch.setattr(bsv, "get_50_exposed_v1_titles", lambda: set())
    monkeypatch.setattr(
        bsv,
        "generate_math_suite",
        lambda n, seed, seen_prompts: _synthetic(n, seed=seed, seen_prompts=seen_prompts),
    )
    monkeypatch.setattr(
        bsv,
        "generate_code_suite",
        lambda n, seed, seen_prompts: _synthetic(n, seed=seed, seen_prompts=seen_prompts),
    )

    out_dir = private / "synth_test"
    partitions = build_reserve(
        private,
        20261213,
        "synth_salt",
        [{"name": "x"}],
        out_name="synth_test",
        out_dir=out_dir,
        checkable_only=True,
    )
    assert set(partitions) == {"math", "science_mcq", "knowledge_mcq", "code"}
    assert sum(len(items) for items in partitions.values()) == 800


def test_check_no_overlap_excludes_prior_named_test_partitions(tmp_path: Path) -> None:
    private = tmp_path / "private"
    consumed = private / "falcon_test"
    consumed.mkdir(parents=True)
    (consumed / "knowledge_qa.jsonl").write_text(
        json.dumps({"item_id": "kqa_falcon_test_0001", "prompt": "already used"}) + "\n",
        encoding="utf-8",
    )
    partitions = {"knowledge_qa": [{"item_id": "kqa_selector_test_0001", "prompt": "already used"}]}
    with pytest.raises(ValueError, match="falcon_test"):
        check_no_overlap(partitions, private, out_dir=private / "selector_test")
