"""Split the labelled issues into a dev set and a held-out test set.

Use: python -m evals.split
Each label is split in half, so both sets have the same mix. A fixed seed gives the same
split every time.
"""

import json
import random
from collections import Counter
from typing import Any

from evals.label import DATASET_DIR, load

SEED = 42


def split(
    rows: list[dict[str, Any]], seed: int = SEED
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (dev, test), with each label's issues shared equally between them.

    A label with an odd number of issues gives the extra one to dev.
    """
    shuffler = random.Random(seed)
    dev: list[dict[str, Any]] = []
    test: list[dict[str, Any]] = []

    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(row["label"], []).append(row)

    # Sorted, so the same seed always shuffles the labels in the same order.
    for label in sorted(groups):
        items = groups[label]
        shuffler.shuffle(items)
        half = len(items) // 2
        test.extend(items[:half])
        dev.extend(items[half:])

    return dev, test


def main() -> None:
    """Read the labelled issues, split them and save the two files."""
    rows = [row for path in sorted(DATASET_DIR.glob("raw_*.jsonl")) for row in load(path)]
    paths = {"dev": DATASET_DIR / "dev.jsonl", "test": DATASET_DIR / "test.jsonl"}
    if any(path.exists() and path.stat().st_size for path in paths.values()):
        raise SystemExit("The split already exists. Empty both files first to make a new one.")

    dev, test = split(rows)
    for name, part in (("dev", dev), ("test", test)):
        paths[name].write_text("".join(json.dumps(row) + "\n" for row in part), encoding="utf-8")
        print(name, len(part), dict(Counter(row["label"] for row in part)))


if __name__ == "__main__":
    main()
