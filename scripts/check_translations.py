"""Check that every translation file has the same keys and the same {placeholders} as en.json.

Run it as: python scripts/check_translations.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "custom_components" / "in_flight" / "translations"
PLACEHOLDER = re.compile(r"{[^{}]*}")


def flatten(node: object, prefix: str = "") -> dict[str, str]:
    """Map every key path ("config.step.user.title") to its text."""
    if isinstance(node, dict):
        out: dict[str, str] = {}
        for key, value in node.items():
            out.update(flatten(value, f"{prefix}.{key}" if prefix else key))
        return out
    return {prefix: str(node)}


def problems(folder: Path = FOLDER) -> list[str]:
    if not (folder / "en.json").exists():
        return []
    reference = flatten(json.loads((folder / "en.json").read_text(encoding="utf-8")))
    found: list[str] = []
    for path in sorted(folder.glob("*.json")):
        if path.name == "en.json":
            continue
        other = flatten(json.loads(path.read_text(encoding="utf-8")))
        found += [f"{path.name}: missing {key}" for key in sorted(reference.keys() - other.keys())]
        found += [f"{path.name}: extra {key}" for key in sorted(other.keys() - reference.keys())]
        for key in sorted(reference.keys() & other.keys()):
            if sorted(PLACEHOLDER.findall(reference[key])) != sorted(PLACEHOLDER.findall(other[key])):
                found.append(f"{path.name}: placeholders differ in {key}")
    return found


def main() -> int:
    found = problems()
    for line in found:
        print(line, file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
