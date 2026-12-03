"""Hardware-free tests for the reserve-set builder wrapper."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.build_reserve_set import (
    check_no_overlap,
    finalize,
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
