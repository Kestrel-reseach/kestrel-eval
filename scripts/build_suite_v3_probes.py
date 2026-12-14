#!/usr/bin/env python3
"""Generate held-out-depth reasoning probes for Suite v3 (prep, hardware-free).

Three programmatic families, each at caller-specified depths:
- modular chains: left-folded +/-/* expressions under a modulus;
- variable binding: chained assignments referencing earlier variables;
- bracket depth: nested-parenthesis arithmetic.

Targets are computed during generation (never by evaluating the prompt), and
every item records its depth so depth-generalisation can be scored per depth.
Output is a private JSONL; nothing here reads spent partitions.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any


def modular_chain(rng: random.Random, depth: int, modulus: int = 97) -> dict[str, Any]:
    """Left-folded arithmetic chain of length ``depth`` under ``modulus``."""
    if depth < 2:
        raise ValueError("depth must be at least 2")
    value = rng.randint(2, 20)
    expr = str(value)
    for _ in range(depth - 1):
        op = rng.choice(("+", "*", "-"))
        operand = rng.randint(2, 20)
        if op == "*":
            value = value * operand
        elif op == "+":
            value = value + operand
        else:
            value = value - operand
        value %= modulus
        expr = f"({expr} {op} {operand}) % {modulus}"
    return {
        "probe_type": "modular_chain",
        "depth": depth,
        "prompt": f"Compute {expr}. Answer:",
        "target": str(value),
    }


def variable_binding(rng: random.Random, depth: int) -> dict[str, Any]:
    """Chained assignments x0..x{depth-1}; query the final variable."""
    if depth < 2:
        raise ValueError("depth must be at least 2")
    values: dict[str, int] = {}
    lines: list[str] = []
    for i in range(depth):
        name = f"x{i}"
        if i == 0:
            values[name] = rng.randint(2, 20)
            lines.append(f"{name} = {values[name]}")
        else:
            op = rng.choice(("+", "-"))
            operand = rng.randint(1, 9)
            prev = f"x{i - 1}"
            values[name] = values[prev] + operand if op == "+" else values[prev] - operand
            lines.append(f"{name} = {prev} {op} {operand}")
    prompt = "\n".join(lines) + f"\nWhat is x{depth - 1}?"
    return {
        "probe_type": "variable_binding",
        "depth": depth,
        "prompt": prompt,
        "target": str(values[f"x{depth - 1}"]),
    }


def bracket_depth(rng: random.Random, depth: int) -> dict[str, Any]:
    """Nested-parenthesis arithmetic with ``depth`` levels of nesting."""
    if depth < 1:
        raise ValueError("depth must be at least 1")
    expr = str(rng.randint(2, 9))
    value = int(expr)
    for _ in range(depth):
        op = rng.choice(("+", "*"))
        operand = rng.randint(2, 9)
        value = value + operand if op == "+" else value * operand
        expr = f"({expr} {op} {operand})"
    return {
        "probe_type": "bracket_depth",
        "depth": depth,
        "prompt": f"Evaluate {expr}. Answer:",
        "target": str(value),
    }


GENERATORS = {
    "modular_chain": modular_chain,
    "variable_binding": variable_binding,
    "bracket_depth": bracket_depth,
}


def generate(seed: int, *, per_type: int, depths: tuple[int, ...]) -> list[dict[str, Any]]:
    """Generate a deterministic probe set for a private seed."""
    rng = random.Random(seed)
    items: list[dict[str, Any]] = []
    for probe_type, fn in GENERATORS.items():
        for index in range(per_type):
            depth = depths[index % len(depths)]
            item = fn(rng, depth)
            item["item_id"] = f"{probe_type}_{index:04d}"
            items.append(item)
    return items


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, required=True, help="Private Suite v3 seed.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--per-type", type=int, default=200)
    parser.add_argument("--depths", default="2,3,4,6,8,10,12")
    args = parser.parse_args()

    depths = tuple(int(d) for d in args.depths.split(",") if d.strip())
    items = generate(args.seed, per_type=args.per_type, depths=depths)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("".join(json.dumps(item) + "\n" for item in items), encoding="utf-8")
    print(f"Wrote {len(items)} probes to {args.out}")


if __name__ == "__main__":
    main()
