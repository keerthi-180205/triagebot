"""Run the bot's classifier on the labelled issues and score its answers.

Use: python -m evals.runner --split dev --limit 5

Only the classify node runs: nothing is searched, and nothing can be posted to GitHub.
Each issue is one Gemini call.
"""

import argparse
import asyncio
import hashlib
import json
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from agent.graph import AgentDeps
from agent.llm import LLMClient, LLMError
from agent.nodes.classify import PROMPT_PATH, classify
from common.config import get_settings
from evals.label import DATASET_DIR, load
from evals.scorers import accuracy, f1, macro_f1, precision, recall

RESULTS_DIR = Path("evals/results")
# "question" has only one issue, too few to score.
SCORED_LABELS = ["bug", "feature", "docs", "spam"]


async def classify_issue(row: dict[str, Any], deps: AgentDeps) -> dict[str, Any]:
    """Ask the bot for one issue's label. A failed call is recorded, not raised."""
    answer = {"repo": row["repo"], "number": row["number"], "truth": row["label"]}

    # Only the title and body: giving the label would give the bot the answer.
    state = {"repo": row["repo"], "title": row["title"], "body": row["body"]}
    for attempt in range(3):
        try:
            result = await classify(state, deps)
        except LLMError as exc:
            # 503 means Gemini is busy: wait and retry. Other errors are recorded at once.
            if "503" in str(exc) and attempt < 2:
                await asyncio.sleep(5 * 2**attempt)  # 5s, then 10s
                continue
            answer.update(predicted=None, error=str(exc))
        else:
            classification = result["classification"]
            answer.update(
                predicted=classification.category.value,
                confidence=classification.confidence,
                reason=classification.reason,
            )
        break
    return answer


def score(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Turn the answers into scores. Failed calls are counted but not scored."""

    answered = [r for r in results if r["predicted"] is not None]
    truth = [r["truth"] for r in answered]
    predicted = [r["predicted"] for r in answered]

    per_label = {}
    for label in SCORED_LABELS:
        per_label[label] = {
            "count": truth.count(label),
            "precision": precision(truth, predicted, label),
            "recall": recall(truth, predicted, label),
            "f1": f1(truth, predicted, label),
        }

    return {
        "total": len(results),
        "answered": len(answered),
        "accuracy": accuracy(truth, predicted),
        "macro_f1": macro_f1(truth, predicted, SCORED_LABELS),
        "per_label": per_label,
    }


def git_commit() -> str:
    """Return the short hash of the current commit, to record which code was tested."""
    output = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True)
    return output.strip()


async def main() -> None:
    """Classify each issue, score the answers and save everything."""
    parser = argparse.ArgumentParser(description="Evaluate the classifier.")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--limit", type=int, help="Only the first N issues")
    parser.add_argument("--delay", type=float, default=5, help="Seconds between calls")
    args = parser.parse_args()

    settings = get_settings()
    rows = load(DATASET_DIR / f"{args.split}.jsonl")[: args.limit]
    # Only classify runs, so the tools are never needed.
    deps = AgentDeps(
        llm=LLMClient(settings),
        search_code=None,
        get_issue_history=None,
        post_comment_and_labels=None,
    )

    results = []
    for position, row in enumerate(rows, start=1):
        started = time.monotonic()
        answer = await classify_issue(row, deps)
        answer["seconds"] = round(time.monotonic() - started, 2)
        results.append(answer)
        print(
            f"{position}/{len(rows)} {row['repo']} #{row['number']} "
            f"truth={row['label']} bot={answer.get('predicted')} {answer.get('error', '')}"
        )
        if position < len(rows):
            await asyncio.sleep(args.delay)

    now = datetime.now()
    report = {
        "date": now.isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "model": settings.llm_model,
        "prompt_sha256": hashlib.sha256(PROMPT_PATH.read_bytes()).hexdigest()[:12],
        "split": args.split,
        "limit": args.limit,
        "input_tokens": deps.input_tokens,
        "output_tokens": deps.output_tokens,
        "scores": score(results),
        "results": results,
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    output = RESULTS_DIR / f"{now:%Y%m%d_%H%M%S}_{args.split}.json"
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["scores"], indent=2))
    print(f"Saved {output}")


if __name__ == "__main__":
    asyncio.run(main())
