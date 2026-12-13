#!/usr/bin/env python3
"""Build the owner-approved reserve test set from private reserve credentials.

Hardware-free here; A runs this on his machine. Reuses Suite v2 loaders and
generators with a NEW seed/salt/personas, writes only to
``KESTREL_PRIVATE_DIR/reserve_test`` (outside git), and never touches the frozen
train, validation or locked_test files. Prints hashes and overlap counts only;
no item text leaves the private directory.

Required private files:
  reserve_seed.env      RESERVE_SEED=<int>\nRESERVE_SALT=<str>
  reserve_personas.json JSON list of new retired personas (D17 style)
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

from evaluation.suite import compute_file_sha256, compute_root_hash, get_private_dir  # noqa: E402
from scripts import build_suite_v2 as bsv  # noqa: E402

RESERVE_GROUPS = (
    "math",
    "science_mcq",
    "knowledge_mcq",
    "code",
    "knowledge_qa",
    "memory_probe",
)
EXPECTED_TOTAL = 1250
CHECKABLE_GROUPS = ("math", "science_mcq", "knowledge_mcq", "code")
EXPECTED_CHECKABLE_TOTAL = 800


def parse_reserve_credentials(text: str) -> tuple[int, str]:
    """Parse RESERVE_SEED and RESERVE_SALT from an env-style text blob."""
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    if "RESERVE_SEED" not in values or "RESERVE_SALT" not in values:
        raise ValueError("reserve_seed.env must define RESERVE_SEED and RESERVE_SALT")
    return int(values["RESERVE_SEED"]), values["RESERVE_SALT"]


def finalize(
    items: list[dict[str, Any]],
    group: str,
    *,
    split: str = "reserve_test",
    id_prefix: str | None = None,
) -> list[dict[str, Any]]:
    """Assign partition-specific canonical IDs so they cannot collide with v2 or reserve IDs."""
    prefix = id_prefix or ("reserve" if split == "reserve_test" else split)
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(items, 1):
        item = dict(raw)
        canonical = f"{group}_{prefix}_{idx:04d}"
        item["id"] = canonical
        item["item_id"] = canonical
        item["split"] = split
        if "arm" not in item:
            item["arm"] = item.get("metadata", {}).get("arm", "public")
        if "template_family" not in item:
            item["template_family"] = item.get("metadata", {}).get("template_family", "general")
        out.append(item)
    return out


def prompt_fingerprints(items: list[dict[str, Any]]) -> set[str]:
    return {hashlib.sha256(str(it.get("prompt", "")).encode("utf-8")).hexdigest() for it in items}


def frozen_fingerprints(
    private_dir: Path,
    *,
    include_reserves: bool = False,
    exclude_dir: Path | None = None,
) -> tuple[set[str], set[str], set[str]]:
    """Return (ids, prompt hashes, prompt texts) from every frozen partition."""
    ids: set[str] = set()
    hashes: set[str] = set()
    texts: set[str] = set()
    sources = {
        "train": REPO_ROOT / "suite" / "train",
        "validation": REPO_ROOT / "suite" / "validation",
        "locked_test": private_dir / "locked_test",
    }
    if include_reserves:
        for existing in sorted(private_dir.glob("*_test")):
            if existing.is_dir() and existing != exclude_dir:
                sources[existing.name] = existing
    for existing in sorted(private_dir.glob("*_test")):
        if existing.is_dir():
            sources[existing.name] = existing
    for directory in sources.values():
        if not directory.is_dir():
            continue
        for group in RESERVE_GROUPS:
            path = directory / f"{group}.jsonl"
            if not path.is_file():
                continue
            with path.open("r", encoding="utf-8") as handle:
                items = [json.loads(line) for line in handle if line.strip()]
            for item in items:
                for key in (
                    item.get("item_id"),
                    item.get("id"),
                    item.get("metadata", {}).get("original_id"),
                ):
                    if key:
                        ids.add(str(key))
                text = str(item.get("prompt") or item.get("question") or "")
                if text:
                    texts.add(text)
                    hashes.add(hashlib.sha256(text.encode("utf-8")).hexdigest())
    return ids, hashes, texts


def is_fresh(
    item: dict[str, Any],
    frozen_ids: set[str],
    frozen_hashes: set[str],
    *,
    check_item_id: bool = True,
) -> bool:
    """True when an item's ids and prompt are absent from every frozen partition.

    Pre-finalize raw items get reserve-only IDs later, so their temporary
    ``item_id``/``id`` must not be compared with frozen canonical IDs.
    """
    keys = [item.get("metadata", {}).get("original_id")]
    if check_item_id:
        keys += [item.get("item_id"), item.get("id")]
    for key in keys:
        if key and str(key) in frozen_ids:
            return False
    text = str(item.get("prompt") or item.get("question") or "")
    if text and hashlib.sha256(text.encode("utf-8")).hexdigest() in frozen_hashes:
        return False
    return True


def load_reserve_wikipedia_qa(
    *,
    frozen_ids: set[str],
    frozen_hashes: set[str],
    reserve_salt: str,
    exposed_titles: set[str],
) -> dict[str, list[dict[str, Any]]]:
    """Select 200 fresh Wikipedia QA items, filtering frozen prompts first.

    Reuses the Suite v2 generator/verifier but does its own reserve-salted
    selection so temporary ``kqa_lock_*`` IDs cannot collide with the frozen
    ones and already-frozen prompts are excluded before the 200-item slice.
    """
    from evaluation.generators.knowledge_qa_generator import (
        extract_qa_from_article,
        verify_qa_span,
    )

    corpus_path = bsv.REPO_ROOT / "data" / "wikipedia_abstracts_5k.jsonl"
    pool: list[dict[str, Any]] = []
    seen_prompts: set[str] = set()
    with corpus_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            article = json.loads(line)
            if str(article.get("title", "")).lower() in exposed_titles:
                continue
            for qa in extract_qa_from_article(article):
                question_norm = str(qa["question"]).strip().lower()
                if question_norm in seen_prompts:
                    continue
                seen_prompts.add(question_norm)
                prompt = f"Passage:\n{qa['passage']}\n\n" f"Question: {qa['question']}\nAnswer:"
                fingerprint = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
                if fingerprint in frozen_hashes or str(qa["passage_id"]) in frozen_ids:
                    continue
                pool.append(qa)
    pool.sort(
        key=lambda x: bsv.deterministic_sort_key(x["passage_id"], x["question"], salt=reserve_salt)
    )
    max_per_family = 60  # 200 * 0.30, same cap as Suite v2
    selected: list[dict[str, Any]] = []
    family_counts: dict[str, int] = {}
    for candidate in pool:
        family = str(candidate["rule_family"])
        if family_counts.get(family, 0) >= max_per_family:
            continue
        selected.append(candidate)
        family_counts[family] = family_counts.get(family, 0) + 1
        if len(selected) == 200:
            break
    if len(selected) != 200:
        raise ValueError(
            f"Only {len(selected)} fresh Wikipedia QA items; choose a new reserve salt"
        )
    formatted: list[dict[str, Any]] = []
    for idx, qa in enumerate(selected, 1):
        assert verify_qa_span(qa["passage"], qa["answer"], qa["answer_span"])
        item_id = f"kqa_reserve_{idx:04d}"
        formatted.append(
            {
                "item_id": item_id,
                "id": item_id,
                "group": "knowledge_qa",
                "prompt": (f"Passage:\n{qa['passage']}\n\n" f"Question: {qa['question']}\nAnswer:"),
                "question": qa["question"],
                "target": qa["answer"],
                "answer_check": "normalized_exact_match",
                "choices": None,
                "arm": "real_wikipedia",
                "template_family": qa["rule_family"],
                "split": "reserve_test",
                "metadata": {
                    "source": "Wikipedia English Abstracts 5k (2026-11)",
                    "passage_id": qa["passage_id"],
                    "passage_title": qa["passage_title"],
                    "passage": qa["passage"],
                    "answer_span": qa["answer_span"],
                    "rule_family": qa["rule_family"],
                    "template_family": qa["rule_family"],
                    "arm": "real_wikipedia",
                    "license": "CC BY-SA 4.0",
                },
            }
        )
    return {"locked_test": formatted}


def build_reserve(
    private_dir: Path,
    reserve_seed: int,
    reserve_salt: str,
    personas: list[Any],
    *,
    out_name: str = "reserve_test",
    out_dir: Path | None = None,
    checkable_only: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """Select one fresh partition using reserve credentials.

    With ``checkable_only`` the partition holds only the four checkable
    groups (800 items) and skips the Wikipedia knowledge_qa pool, whose
    unused remainder is below the full build's requirement.
    """
    groups = CHECKABLE_GROUPS if checkable_only else RESERVE_GROUPS
    frozen_ids, frozen_hashes, frozen_texts = frozen_fingerprints(
        private_dir, include_reserves=True, exclude_dir=out_dir
    )
    # Generators deduplicate on " ".join(prompt.lower().split()); pass frozen
    # texts in that same normalised form.
    generator_seen = {" ".join(text.lower().split()) for text in frozen_texts}

    def fresh(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [it for it in items if is_fresh(it, frozen_ids, frozen_hashes, check_item_id=False)]

    gsm_test, gsm_train = bsv.load_raw_gsm8k()
    gsm_test.sort(key=lambda x: bsv.deterministic_sort_key(x["metadata"]["original_id"]))
    gsm_train.sort(key=lambda x: bsv.deterministic_sort_key(x["metadata"]["original_id"]))
    gsm_used = {str(x["metadata"]["original_id"]) for x in gsm_test[100:200] + gsm_train[:100]}
    gsm_remaining = [
        x
        for x in gsm_test
        if str(x["metadata"]["original_id"]) not in gsm_used
        and is_fresh(x, frozen_ids, frozen_hashes)
    ]
    gsm_remaining.sort(
        key=lambda x: bsv.deterministic_sort_key(x["metadata"]["original_id"], salt=reserve_salt)
    )
    math = fresh(gsm_remaining[:100])

    seen_math: set[str] = set()
    _ = bsv.generate_math_suite(100, seed=bsv.BASE_SEED + 101, seen_prompts=seen_math)
    _ = bsv.generate_math_suite(100, seed=bsv.BASE_SEED + 102, seen_prompts=seen_math)
    _ = bsv.generate_math_suite(100, seed=bsv.BASE_SEED + 103, seen_prompts=seen_math)
    math += fresh(
        bsv.generate_math_suite(
            100,
            seed=reserve_seed + 101,
            seen_prompts=set(generator_seen),
        )
    )

    arc_eval, arc_train = bsv.load_raw_arc_challenge()
    arc_eval.sort(key=lambda x: bsv.deterministic_sort_key(x["metadata"]["original_id"]))
    arc_train.sort(key=lambda x: bsv.deterministic_sort_key(x["metadata"]["original_id"]))
    sci_used = {str(x["metadata"]["original_id"]) for x in arc_eval[200:400] + arc_train[:200]}
    sci_remaining = [
        x
        for x in arc_eval
        if str(x["metadata"]["original_id"]) not in sci_used
        and is_fresh(x, frozen_ids, frozen_hashes)
    ]
    sci_remaining.sort(
        key=lambda x: bsv.deterministic_sort_key(x["metadata"]["original_id"], salt=reserve_salt)
    )
    science = fresh(sci_remaining[:200])

    mmlu = bsv.load_raw_mmlu_by_subject()
    pools: dict[str, list[dict[str, Any]]] = {}
    for subject in bsv.MMLU_10_SUBJECTS:
        items = list(mmlu[subject])
        items.sort(key=lambda x: bsv.deterministic_sort_key(x["metadata"]["original_id"]))
        used = {str(x["metadata"]["original_id"]) for x in items[30:60] + items[60:90]}
        remaining = [
            x
            for x in items
            if str(x["metadata"]["original_id"]) not in used
            and is_fresh(x, frozen_ids, frozen_hashes)
        ]
        remaining.sort(
            key=lambda x: bsv.deterministic_sort_key(
                x["metadata"]["original_id"], salt=reserve_salt
            )
        )
        pools[subject] = fresh(remaining)

    # Strict 30/subject is impossible after excluding three frozen partitions
    # from the smaller MMLU subjects. Take up to 30 per subject, then
    # redistribute the remainder deterministically over subjects with spare
    # capacity so all 300 items are fresh and all 10 subjects remain present.
    knowledge: list[dict[str, Any]] = []
    per_subject = {s: min(30, len(pools[s])) for s in bsv.MMLU_10_SUBJECTS}
    for subject in bsv.MMLU_10_SUBJECTS:
        knowledge.extend(pools[subject][: per_subject[subject]])
    left = 300 - len(knowledge)
    while left > 0:
        progressed = False
        for subject in bsv.MMLU_10_SUBJECTS:
            if left == 0:
                break
            if per_subject[subject] < len(pools[subject]):
                knowledge.append(pools[subject][per_subject[subject]])
                per_subject[subject] += 1
                left -= 1
                progressed = True
        if not progressed:
            break
    print(f"  reserve knowledge_mcq subject counts: {per_subject}")

    mbpp = bsv.load_raw_mbpp()
    mbpp.sort(key=lambda x: bsv.deterministic_sort_key(str(x["metadata"]["original_id"])))
    code_used = {str(x["metadata"]["original_id"]) for x in mbpp[50:100] + mbpp[100:150]}
    code_remaining = [
        x
        for x in mbpp
        if str(x["metadata"]["original_id"]) not in code_used
        and is_fresh(x, frozen_ids, frozen_hashes)
    ]
    code_remaining.sort(
        key=lambda x: bsv.deterministic_sort_key(
            str(x["metadata"]["original_id"]), salt=reserve_salt
        )
    )
    code = fresh(code_remaining[:50])
    seen_code: set[str] = set()
    _ = bsv.generate_code_suite(50, seed=bsv.BASE_SEED + 301, seen_prompts=seen_code)
    _ = bsv.generate_code_suite(50, seed=bsv.BASE_SEED + 302, seen_prompts=seen_code)
    _ = bsv.generate_code_suite(50, seed=bsv.BASE_SEED + 303, seen_prompts=seen_code)
    code += fresh(
        bsv.generate_code_suite(50, seed=reserve_seed + 301, seen_prompts=set(generator_seen))
    )

    raw = {
        "math": math,
        "science_mcq": science,
        "knowledge_mcq": knowledge,
        "code": code,
    }
    if not checkable_only:
        real_kqa = load_reserve_wikipedia_qa(
            frozen_ids=frozen_ids,
            frozen_hashes=frozen_hashes,
            reserve_salt=reserve_salt,
            exposed_titles=bsv.get_50_exposed_v1_titles(),
        )
        corpus, fictional = bsv.generate_fictional_locked_items(personas)
        corpus_name = (
            "reserve_fictional_passages.jsonl"
            if out_name == "reserve_test"
            else f"{out_name}_fictional_passages.jsonl"
        )
        corpus_path = private_dir / corpus_name
        with corpus_path.open("w", encoding="utf-8") as handle:
            for doc in corpus:
                handle.write(json.dumps(doc) + "\n")
        raw["knowledge_qa"] = fresh(real_kqa["locked_test"]) + fresh(fictional)

        seen_mem: set[str] = set()
        for seed in (bsv.BASE_SEED + 502, bsv.BASE_SEED + 503):
            bsv.generate_memory_probe_suite(
                150, stale_fact_count=100, seed=seed, seen_prompts=seen_mem
            )
        raw["memory_probe"] = fresh(
            bsv.generate_memory_probe_suite(
                150,
                stale_fact_count=100,
                seed=reserve_seed + 501,
                seen_prompts=set(generator_seen),
            )
        )
    for group, items in raw.items():
        expected = {
            "math": 200,
            "science_mcq": 200,
            "knowledge_mcq": 300,
            "code": 100,
            "knowledge_qa": 300,
            "memory_probe": 150,
        }[group]
        if len(items) != expected:
            raise ValueError(
                f"Reserve {group} has {len(items)} fresh items, expected {expected}. "
                "Choose a new reserve salt/seed to avoid frozen overlaps."
            )
    id_prefix = "reserve" if out_name == "reserve_test" else out_name
    partitions = {
        group: finalize(raw[group], group, split=out_name, id_prefix=id_prefix) for group in groups
    }
    total = sum(len(items) for items in partitions.values())
    expected_total = EXPECTED_CHECKABLE_TOTAL if checkable_only else EXPECTED_TOTAL
    if total != expected_total:
        raise ValueError(f"Reserve partition has {total} items, expected {expected_total}")
    for group, items in partitions.items():
        print(f"  reserve/{group}.jsonl: {len(items)} items")
    return partitions


def check_no_overlap(
    partitions: dict[str, list[dict[str, Any]]], private_dir: Path, *, out_dir: Path | None = None
) -> dict[str, int]:
    """Fail if reserve IDs or prompts appear in any frozen partition."""
    reserve_ids = {str(item["item_id"]) for items in partitions.values() for item in items}
    reserve_prompts: set[str] = set()
    for items in partitions.values():
        reserve_prompts |= prompt_fingerprints(items)
    overlaps: dict[str, int] = {}
    sources = {
        "train": REPO_ROOT / "suite" / "train",
        "validation": REPO_ROOT / "suite" / "validation",
        "locked_test": private_dir / "locked_test",
    }
    for existing in sorted(private_dir.glob("*_test")):
        if existing.is_dir() and existing != out_dir:
            sources[existing.name] = existing
    for name, directory in sources.items():
        if not directory.is_dir():
            continue
        ids: set[str] = set()
        prompts: set[str] = set()
        for group in RESERVE_GROUPS:
            path = directory / f"{group}.jsonl"
            if not path.is_file():
                continue
            with path.open("r", encoding="utf-8") as handle:
                items = [json.loads(line) for line in handle if line.strip()]
            ids |= {str(it.get("item_id") or it.get("id", "")) for it in items}
            prompts |= prompt_fingerprints(items)
        overlaps[name] = len(reserve_ids & ids) + len(reserve_prompts & prompts)
    if any(count for count in overlaps.values()):
        raise ValueError(f"Reserve overlaps frozen partitions: {overlaps}")
    print(f"Overlap vs frozen partitions: {overlaps}")
    return overlaps


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-dir", type=Path, default=None)
    parser.add_argument("--out-name", default="reserve_test")
    parser.add_argument("--checkable-only", action="store_true")
    args = parser.parse_args()

    private_dir = (args.private_dir or get_private_dir()).resolve()
    env_path = private_dir / "reserve_seed.env"
    personas_path = private_dir / "reserve_personas.json"
    if not env_path.is_file() or not personas_path.is_file():
        raise FileNotFoundError(f"Need reserve_seed.env and reserve_personas.json in {private_dir}")
    reserve_seed, reserve_salt = parse_reserve_credentials(env_path.read_text(encoding="utf-8"))
    personas = json.loads(personas_path.read_text(encoding="utf-8"))
    if not isinstance(personas, list) or not personas:
        raise ValueError("reserve_personas.json must be a non-empty list")

    out_dir = private_dir / args.out_name
    print("Building reserve set with fresh credentials (outside git)...")
    partitions = build_reserve(
        private_dir,
        reserve_seed,
        reserve_salt,
        personas,
        out_name=args.out_name,
        out_dir=out_dir,
        checkable_only=args.checkable_only,
    )
    bsv.verify_suite_leakage_and_integrity(
        {
            "reserve_test": partitions,
            "ignored_train": {},
            "ignored_validation": {},
        }
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    check_no_overlap(partitions, private_dir, out_dir=out_dir)

    hashes: dict[str, str] = {}
    for group in partitions:
        path = out_dir / f"{group}.jsonl"
        with path.open("w", encoding="utf-8") as handle:
            for item in partitions[group]:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")
        hashes[group] = compute_file_sha256(path)
        print(f"Wrote {path.name}: SHA-256 {hashes[group]}")
    root_hash = compute_root_hash(hashes)
    print(f"RESERVE ROOT HASH: {root_hash}")
    print(f"Reserve seed: {reserve_seed}; salt: {reserve_salt}")
    print("Done. Reserve set is never sent to any external API.")


if __name__ == "__main__":
    main()
