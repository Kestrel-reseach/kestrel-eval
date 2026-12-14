#!/usr/bin/env python3
"""Split a downloaded public corpus into private Suite v3 partitions.

Hardware-free prep: A supplies a local corpus file (JSONL with a ``text``
field, or plain text, e.g. a FineWeb-Edu sample) and a private seed. Documents
are assigned train/heldout/locked by a seeded hash of their content, so the
split is reproducible without storing the seed in git. Writes private JSONL
splits plus a manifest with counts and file hashes only — no spent
partition is read or reused.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def load_documents(path: Path) -> list[dict[str, Any]]:
    """Load corpus documents from JSONL (``text`` field) or plain text."""
    docs: list[dict[str, Any]] = []
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    for idx, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
            text = str(record.get("text", ""))
        except json.JSONDecodeError:
            text = line
        if text.strip():
            docs.append({"doc_id": f"doc_{idx:06d}", "text": text})
    return docs


def assign_split(text: str, seed: str, *, heldout_frac: float, locked_frac: float) -> str:
    """Deterministic content-hash split assignment."""
    digest = hashlib.sha256(f"{seed}:{text}".encode()).hexdigest()
    bucket = int(digest[:8], 16) / 0xFFFFFFFF
    if bucket < locked_frac:
        return "locked"
    if bucket < locked_frac + heldout_frac:
        return "heldout"
    return "train"


def build_splits(
    docs: list[dict[str, Any]],
    seed: str,
    *,
    heldout_frac: float = 0.02,
    locked_frac: float = 0.01,
) -> dict[str, list[dict[str, Any]]]:
    """Partition documents by seeded content hash."""
    splits: dict[str, list[dict[str, Any]]] = {"train": [], "heldout": [], "locked": []}
    for doc in docs:
        name = assign_split(doc["text"], seed, heldout_frac=heldout_frac, locked_frac=locked_frac)
        splits[name].append(doc)
    return splits


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--seed", required=True, help="Private Suite v3 seed string.")
    parser.add_argument("--heldout-frac", type=float, default=0.02)
    parser.add_argument("--locked-frac", type=float, default=0.01)
    args = parser.parse_args()

    docs = load_documents(args.corpus)
    if not docs:
        raise RuntimeError(f"No documents loaded from {args.corpus}")
    splits = build_splits(
        docs, args.seed, heldout_frac=args.heldout_frac, locked_frac=args.locked_frac
    )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {"counts": {}, "sha256": {}}
    for name, rows in splits.items():
        path = args.out_dir / f"{name}.jsonl"
        path.write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
            encoding="utf-8",
        )
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest["counts"][name] = len(rows)
        manifest["sha256"][name] = digest
        print(f"{name}: {len(rows)} docs sha256={digest}")
    (args.out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
