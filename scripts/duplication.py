#!/usr/bin/env python3
"""Self-written duplication measurement and CI gate.

Measures exact duplicate lines (raw and filtered), repeated six-line
blocks, near-duplicate function pairs and duplicate-extra absolute count
over src/ and tests/. Ceilings ratchet down only; a red gate stays red.
CI runs ``--ratchet``: the measured baseline in
``scripts/duplication-baseline.json`` may only fall, so duplication
cannot regress while the debt is paid down toward the ceilings.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import itertools
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Ceilings: set at first measured level, ratchet down only.
CEILINGS = {"filtered_pct": 18.0, "blocks": 3, "extra": 800, "near_dup": 2}
# Pure punctuation / structural lines carry no logic; counting them would
# measure formatter expansion of declared rows, not duplicated code.
TRIVIAL = {
    "",
    ")",
    "),",
    "(",
    "]",
    "],",
    "[",
    "}",
    "},",
    "{",
    "else:",
    "try:",
    "return",
    "pass",
    "from __future__ import annotations",
}


def python_files() -> list[Path]:
    files: list[Path] = []
    for base in (ROOT / "src", ROOT / "tests"):
        files.extend(sorted(base.rglob("*.py")))
    return files


def normalised(line: str) -> str:
    return re.sub(r"\s+", " ", line.strip())


def filtered_lines(path: Path) -> list[str]:
    out: list[str] = []
    in_docstring = False
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = normalised(raw)
        if line.count('"""') % 2 == 1:
            in_docstring = not in_docstring
            continue
        if in_docstring or not line or line.startswith("#"):
            continue
        if line in TRIVIAL or line.startswith(("import ", "from ")):
            continue
        out.append(line)
    return out


def measure() -> dict[str, object]:
    files = python_files()
    raw_lines: list[str] = []
    filtered: list[str] = []
    blocks: Counter[str] = Counter()
    functions: list[tuple[str, set[str]]] = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        raw_lines.extend(normalised(line) for line in text.splitlines() if line.strip())
        lines = filtered_lines(path)
        filtered.extend(lines)
        for start in range(len(lines) - 5):
            block = "\n".join(lines[start : start + 6])
            blocks[hashlib.sha256(block.encode()).hexdigest()] += 1
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                body = {
                    normalised(ast.unparse(stmt))
                    for stmt in node.body
                    if not isinstance(stmt, ast.Expr)
                }
                if len(body) >= 4:
                    functions.append((f"{path.name}:{node.name}", body))
    raw_counts = Counter(raw_lines)
    filtered_counts = Counter(filtered)
    raw_dup = sum(count - 1 for count in raw_counts.values() if count > 1)
    extra = sum(count - 1 for count in filtered_counts.values() if count > 1)
    repeated_blocks = sum(1 for count in blocks.values() if count > 1)
    near_dup = 0
    by_size: dict[int, list[tuple[str, set[str]]]] = defaultdict(list)
    for name, body in functions:
        by_size[len(body)].append((name, body))
    for size, group in by_size.items():
        for (_, left), (_, right) in itertools.combinations(group, 2):
            union = left | right
            if union and len(left & right) / len(union) >= 0.80:
                near_dup += 1
        # Adjacent sizes can still reach 0.80 similarity.
        for (_, left), (_, right) in itertools.product(group, by_size.get(size + 1, [])):
            union = left | right
            if union and len(left & right) / len(union) >= 0.80:
                near_dup += 1
    total_filtered = len(filtered)
    return {
        "files": len(files),
        "raw_lines": len(raw_lines),
        "raw_duplicate_pct": round(raw_dup * 100 / len(raw_lines), 2) if raw_lines else 0,
        "filtered_lines": total_filtered,
        "filtered_pct": round(extra * 100 / total_filtered, 2) if total_filtered else 0,
        "extra": extra,
        "blocks": repeated_blocks,
        "near_dup": near_dup,
        "ceilings": CEILINGS,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail when a ceiling is breached")
    parser.add_argument(
        "--ratchet", action="store_true", help="fail when duplication exceeds the recorded baseline"
    )
    args = parser.parse_args()
    result = measure()
    print(json.dumps(result, indent=2, sort_keys=True))
    if args.ratchet:
        baseline = json.loads(
            (ROOT / "scripts" / "duplication-baseline.json").read_text(encoding="utf-8")
        )
        regressions = [
            name
            for name in ("extra", "blocks", "filtered_pct", "near_dup")
            if float(result[name]) > float(baseline[name])  # type: ignore[arg-type]
        ]
        if regressions:
            print(
                f"duplication ratchet RED: {', '.join(regressions)} above baseline", file=sys.stderr
            )
            return 1
        print("duplication ratchet green (baseline may only fall)")
    if args.check:
        breaches = [
            name
            for name, ceiling in CEILINGS.items()
            if float(result[name]) > float(ceiling)  # type: ignore[arg-type]
        ]
        if breaches:
            print(f"duplication gate RED: {', '.join(breaches)}", file=sys.stderr)
            return 1
        print("duplication gate green")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
