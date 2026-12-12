#!/usr/bin/env python3
"""CPU-only audit of the public train records for data-centric screen prep.

Reports aggregate structure only (counts, lengths, duplicate/overlap rates):
no item text, no targets, no per-item records leave the machine. Used to
decide whether a quality/difficulty-filtered training arm is worth a T4 run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
GROUPS = ("math", "science_mcq", "knowledge_mcq", "code", "knowledge_qa", "memory_probe")


def _prompt_hash(item: dict[str, Any]) -> str:
    text = str(item.get("prompt") or item.get("question") or "")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _percentiles(values: list[int]) -> dict[str, int]:
    if not values:
        return {"median": 0, "p90": 0, "max": 0}
    ordered = sorted(values)
    return {
        "median": ordered[len(ordered) // 2],
        "p90": ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))],
        "max": ordered[-1],
    }


def load_items(directory: Path) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for group in GROUPS:
        path = directory / f"{group}.jsonl"
        if not path.is_file():
            continue
        out[group] = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    return out


def audit(
    train: dict[str, list[dict[str, Any]]], reference: dict[str, list[dict[str, Any]]]
) -> dict[str, Any]:
    """Aggregate audit over train groups with prompt-overlap vs a reference split."""
    reference_hashes = {_prompt_hash(item) for items in reference.values() for item in items}
    groups: dict[str, Any] = {}
    total = 0
    dup_total = 0
    overlap_total = 0
    for group, items in train.items():
        hashes = [_prompt_hash(item) for item in items]
        duplicates = len(hashes) - len(set(hashes))
        overlap = sum(1 for h in hashes if h in reference_hashes)
        total += len(items)
        dup_total += duplicates
        overlap_total += overlap
        groups[group] = {
            "items": len(items),
            "duplicate_prompts": duplicates,
            "overlap_with_reference": overlap,
            "prompt_chars": _percentiles(
                [len(str(it.get("prompt") or it.get("question") or "")) for it in items]
            ),
            "target_chars": _percentiles(
                [len(str(it.get("target") or it.get("answer") or "")) for it in items]
            ),
            "answer_check": dict(Counter(str(it.get("answer_check", "")) for it in items)),
            "arms": dict(Counter(str(it.get("arm", "")) for it in items)),
        }
    return {
        "step": "train_records_audit",
        "totals": {
            "items": total,
            "duplicate_prompts": dup_total,
            "overlap_with_reference": overlap_total,
        },
        "groups": groups,
        "note": (
            "Aggregate structure only; no item text or targets reported. "
            "Reference split overlap is a prompt-hash intersection count."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-dir", type=Path, default=REPO_ROOT / "suite" / "train")
    parser.add_argument("--reference-dir", type=Path, default=REPO_ROOT / "suite" / "validation")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    report = audit(load_items(args.train_dir), load_items(args.reference_dir))
    text = json.dumps(report, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
