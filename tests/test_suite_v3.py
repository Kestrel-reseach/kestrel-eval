"""Hardware-free tests for Suite v3 probe generators and corpus splitting."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def _load(name: str) -> object:
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


probes = _load("build_suite_v3_probes")
builder = _load("build_suite_v3")


def test_probe_targets_recompute_independently() -> None:
    items = probes.generate(123, per_type=30, depths=(2, 3, 5, 8))
    assert len(items) == 90
    for item in items:
        if item["probe_type"] == "modular_chain":
            expr = item["prompt"].removeprefix("Compute ").removesuffix(". Answer:")
            assert eval(expr) == int(item["target"])  # noqa: S307 - generated arithmetic only
        elif item["probe_type"] == "variable_binding":
            env: dict[str, int] = {}
            for line in item["prompt"].splitlines()[:-1]:
                name, rhs = [part.strip() for part in line.split("=", 1)]
                env[name] = eval(rhs, {}, dict(env))  # noqa: S307 - generated assignments only
            query = item["prompt"].splitlines()[-1].removeprefix("What is ")
            assert env[query.rstrip("?")] == int(item["target"])
        elif item["probe_type"] == "bracket_depth":
            expr = item["prompt"].removeprefix("Evaluate ").removesuffix(". Answer:")
            assert eval(expr) == int(item["target"])  # noqa: S307 - generated arithmetic only
        else:  # pragma: no cover
            raise AssertionError(item["probe_type"])


def test_probe_generation_is_deterministic() -> None:
    first = probes.generate(7, per_type=5, depths=(3,))
    second = probes.generate(7, per_type=5, depths=(3,))
    assert first == second


def test_suite_v3_split_is_deterministic_and_complete(tmp_path: Path) -> None:
    corpus = tmp_path / "corpus.jsonl"
    corpus.write_text(
        "".join(
            json.dumps({"text": f"document number {i} about topic {i % 7}"}) + "\n"
            for i in range(2000)
        ),
        encoding="utf-8",
    )
    docs = builder.load_documents(corpus)
    splits = builder.build_splits(docs, "test-seed", heldout_frac=0.1, locked_frac=0.05)
    total = sum(len(rows) for rows in splits.values())
    assert total == 2000
    assert set(splits) == {"train", "heldout", "locked"}
    again = builder.build_splits(docs, "test-seed", heldout_frac=0.1, locked_frac=0.05)
    assert {k: len(v) for k, v in splits.items()} == {k: len(v) for k, v in again.items()}
    with pytest.raises(ValueError, match="depth"):
        probes.modular_chain(__import__("random").Random(1), 1)
