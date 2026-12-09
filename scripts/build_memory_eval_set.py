#!/usr/bin/env python3
"""Build a fresh, never-exposed knowledge-QA partition for the memory branch.

Hardware-free; A runs on his machine with new private credentials. Writes only
to KESTREL_PRIVATE_DIR/memory_eval_set (outside git). No item text is printed.
Target n=1200 gives ~3 pp paired resolution for the +2.14 pp screen.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from evaluation.generators.knowledge_qa_generator import (  # noqa: E402
    extract_qa_from_article,
)
from evaluation.suite import compute_file_sha256, compute_root_hash, get_private_dir  # noqa: E402
from scripts import build_suite_v2 as bsv  # noqa: E402
from scripts.build_reserve_set import (  # noqa: E402
    frozen_fingerprints,
    is_fresh,
    parse_reserve_credentials,
    prompt_fingerprints,
)

TARGET = 1200
REAL_ITEMS = 400
# After train/validation/locked_test/reserve_test (800 real items) and exposed v1 titles,
# wikipedia_abstracts_5k.jsonl retains 421 unused prompt-fresh QAs (180 born_date).
FAMILY_CAP = 180


def load_real(
    private_dir: Path,
    salt: str,
    frozen_ids: set[str],
    frozen_hashes: set[str],
    *,
    target: int = REAL_ITEMS,
) -> list[dict[str, Any]]:
    corpus_path = REPO_ROOT / "data" / "wikipedia_abstracts_5k.jsonl"
    exposed = bsv.get_50_exposed_v1_titles()
    pool: list[dict[str, Any]] = []
    seen: set[str] = set()
    with corpus_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            article = json.loads(line)
            if str(article.get("title", "")).lower() in exposed:
                continue
            for qa in extract_qa_from_article(article):
                norm = str(qa["question"]).strip().lower()
                if norm in seen:
                    continue
                seen.add(norm)
                prompt = f"Passage:\n{qa['passage']}\n\n" f"Question: {qa['question']}\nAnswer:"
                fingerprint = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
                if fingerprint in frozen_hashes or str(qa["passage_id"]) in frozen_ids:
                    continue
                pool.append(qa)
    pool.sort(key=lambda x: bsv.deterministic_sort_key(x["passage_id"], x["question"], salt=salt))
    selected: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    for qa in pool:
        family = str(qa["rule_family"])
        if counts.get(family, 0) >= FAMILY_CAP:
            continue
        selected.append(qa)
        counts[family] = counts.get(family, 0) + 1
        if len(selected) == target:
            break
    if len(selected) != target:
        raise ValueError(
            f"Only {len(selected)} fresh real items; lower FAMILY_CAP or use a new salt"
        )
    return selected


def _qa_fields(qa: dict[str, Any]) -> tuple[str, str, str, str, str, Any, str, str, str]:
    """Normalize raw extract_qa_from_article dicts and SuiteItem dicts for finalize."""
    meta = qa.get("metadata", {})
    passage = str(qa["passage"] if "passage" in qa else meta["passage"])
    question = str(qa.get("question") or qa["prompt"])
    answer = str(qa["answer"] if "answer" in qa else qa["target"])
    passage_id = str(qa["passage_id"] if "passage_id" in qa else meta["passage_id"])
    passage_title = str(qa["passage_title"] if "passage_title" in qa else meta["passage_title"])
    answer_span = qa["answer_span"] if "answer_span" in qa else meta["answer_span"]
    rule_family = str(
        qa.get("rule_family") or meta.get("rule_family") or qa.get("template_family", "")
    )
    source = str(qa.get("source") or meta.get("source", "public"))
    license_name = str(qa.get("license") or meta.get("license", "CC BY-SA 4.0"))
    return (
        passage,
        question,
        answer,
        passage_id,
        passage_title,
        answer_span,
        rule_family,
        source,
        license_name,
    )


def finalize(raw: list[dict[str, Any]], *, arm: str, start: int = 1) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for idx, qa in enumerate(raw, start):
        (
            passage,
            question,
            answer,
            passage_id,
            passage_title,
            answer_span,
            rule_family,
            source,
            license_name,
        ) = _qa_fields(qa)
        item_id = f"kqa_mem_{arm}_{idx:04d}"
        out.append(
            {
                "item_id": item_id,
                "id": item_id,
                "group": "knowledge_qa",
                "prompt": f"Passage:\n{passage}\n\nQuestion: {question}\nAnswer:",
                "question": question,
                "target": answer,
                "answer_check": "normalized_exact_match",
                "choices": None,
                "arm": arm,
                "template_family": rule_family,
                "split": "memory_eval",
                "metadata": {
                    "source": source,
                    "passage_id": passage_id,
                    "passage_title": passage_title,
                    "passage": passage,
                    "answer_span": answer_span,
                    "rule_family": rule_family,
                    "template_family": rule_family,
                    "arm": arm,
                    "license": license_name,
                },
            }
        )
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-dir", type=Path, default=None)
    args = parser.parse_args()

    private_dir = (args.private_dir or get_private_dir()).resolve()
    env_path = private_dir / "memory_eval_seed.env"
    personas_path = private_dir / "memory_eval_personas.json"
    if not env_path.is_file() or not personas_path.is_file():
        raise FileNotFoundError(
            f"Need memory_eval_seed.env and memory_eval_personas.json in {private_dir}"
        )
    seed, salt = parse_reserve_credentials(env_path.read_text(encoding="utf-8"))
    personas = json.loads(personas_path.read_text(encoding="utf-8"))
    if len(personas) * 4 < TARGET - REAL_ITEMS:
        raise ValueError(f"Need at least {(TARGET - REAL_ITEMS) // 4} personas")

    frozen_ids, frozen_hashes, _ = frozen_fingerprints(private_dir)
    for group in ("knowledge_qa",):
        reserve_dir = private_dir / "reserve_test"
        path = reserve_dir / f"{group}.jsonl"
        if path.is_file():
            with path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    if not line.strip():
                        continue
                    item = json.loads(line)
                    for key in (
                        item.get("item_id"),
                        item.get("id"),
                        item.get("metadata", {}).get("original_id"),
                    ):
                        if key:
                            frozen_ids.add(str(key))
                    text = str(item.get("prompt") or item.get("question") or "")
                    if text:
                        frozen_hashes.add(hashlib.sha256(text.encode("utf-8")).hexdigest())

    real = load_real(private_dir, salt, frozen_ids, frozen_hashes, target=REAL_ITEMS)
    corpus, fictional = bsv.generate_fictional_locked_items(
        personas, expected_count=len(personas) * 4
    )
    fictional = [
        it for it in fictional if is_fresh(it, frozen_ids, frozen_hashes, check_item_id=False)
    ]
    if len(fictional) < TARGET - REAL_ITEMS:
        raise ValueError(f"Only {len(fictional)} fresh fictional items")
    items = finalize(real, arm="real_wikipedia", start=1) + finalize(
        fictional[: TARGET - REAL_ITEMS], arm="fictional_entity", start=1
    )
    if len(items) != TARGET:
        raise ValueError(f"Built {len(items)} items, expected {TARGET}")
    if prompt_fingerprints(items) & frozen_hashes:
        raise ValueError("Fresh partition still overlaps frozen prompts")

    out_dir = private_dir / "memory_eval_set"
    out_dir.mkdir(parents=True, exist_ok=True)
    corpus_path = out_dir / "fictional_passages.jsonl"
    corpus_path.write_text("".join(json.dumps(doc) + "\n" for doc in corpus), encoding="utf-8")
    path = out_dir / "knowledge_qa.jsonl"
    path.write_text(
        "".join(json.dumps(it, ensure_ascii=False) + "\n" for it in items),
        encoding="utf-8",
    )
    digest = compute_file_sha256(path)
    print(f"Wrote {path.name}: {len(items)} items, SHA-256 {digest}")
    print(f"Root hash: {compute_root_hash({'knowledge_qa': digest})}")
    print(f"Seed: {seed}; salt: {salt}")


if __name__ == "__main__":
    main()
