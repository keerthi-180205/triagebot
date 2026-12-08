"""Label collected issues by hand, one at a time. You choose; this only saves your choice.

Use: python -m evals.label
Every answer is saved at once, so you can quit and continue later.
"""

import json
from pathlib import Path
from typing import Any

DATASET_DIR = Path("evals/dataset")
KEYS = {"b": "bug", "f": "feature", "q": "question", "d": "docs", "s": "spam"}
MENU = "b=bug f=feature q=question d=docs s=spam | m=more k=skip u=undo x=quit > "
PREVIEW_CHARS = 1500


def load(path: Path) -> list[dict[str, Any]]:
    """Read one JSON object per line."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def save(path: Path, rows: list[dict[str, Any]]) -> None:
    """Rewrite the file through a temporary one, so stopping midway cannot damage it."""
    temp = path.with_suffix(".tmp")
    temp.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    temp.replace(path)


def printable(text: str) -> str:
    """Drop control characters: issue text is untrusted and could mess up the terminal."""
    return "".join(char for char in text if char.isprintable() or char in "\n\t")


def main() -> None:
    """Show each unlabelled issue and save the label you pick."""
    files = {path: load(path) for path in sorted(DATASET_DIR.glob("raw_*.jsonl"))}
    issues = [(path, row) for path, rows in files.items() for row in rows]
    todo = [(path, row) for path, row in issues if not row["label"]]
    answered: list[int] = []  # positions in todo, for undo
    position = 0
    full = False

    while position < len(todo):
        path, row = todo[position]
        done = sum(bool(item["label"]) for _, item in issues)
        body = row["body"] if full else row["body"][:PREVIEW_CHARS]
        print("\n" + "=" * 80)
        print(f"{done} of {len(issues)} labelled    {row['repo']} #{row['number']}")
        print(f"\nTITLE: {printable(row['title'])}\n")
        print(printable(body))
        if len(body) < len(row["body"]):
            print("... (press m to read the rest)")
        full = False

        try:
            answer = input("\n" + MENU).strip().lower()
        except (EOFError, KeyboardInterrupt):
            break

        if answer in KEYS:
            row["label"] = KEYS[answer]
            save(path, files[path])
            answered.append(position)
            position += 1
        elif answer == "m":
            full = True
        elif answer == "k":
            position += 1
        elif answer == "u" and answered:
            position = answered.pop()
            previous_path, previous = todo[position]
            previous["label"] = ""
            save(previous_path, files[previous_path])
        elif answer == "x":
            break
        else:
            print("Not a choice.")

    done = sum(bool(row["label"]) for _, row in issues)
    print(f"\nSaved. {done} of {len(issues)} labelled.")


if __name__ == "__main__":
    main()
