"""Hardware-free tests for the train-record audit aggregates."""

from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "audit_train_records.py"
spec = importlib.util.spec_from_file_location("audit_train_records", SCRIPT)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def _item(prompt: str, target: str = "42") -> dict[str, object]:
    return {
        "prompt": prompt,
        "target": target,
        "answer_check": "exact",
        "arm": "public",
    }


def test_audit_counts_duplicates_and_overlap() -> None:
    train = {"math": [_item("q1"), _item("q1"), _item("q2", "7")]}
    reference = {"math": [_item("q2"), _item("q3")]}
    report = module.audit(train, reference)
    assert report["totals"] == {
        "items": 3,
        "duplicate_prompts": 1,
        "overlap_with_reference": 1,
    }
    math = report["groups"]["math"]
    assert math["prompt_chars"]["median"] == 2
    assert math["answer_check"] == {"exact": 3}


def test_audit_no_item_text_leaks() -> None:
    report = module.audit({"math": [_item("secret prompt text")]}, {})
    serialized = str(report)
    assert "secret prompt text" not in serialized
