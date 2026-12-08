# Evaluation

Not run yet. Record only measured numbers.

## Dataset

114 closed issues: 38 from `pallets/click`, 36 from `pallets/flask` and 40 from `psf/requests`. 40 per repository were collected, newest first, on 2026-12-07 with `evals/collect.py`, and 6 were then removed (see below). The dev / held-out test split is not done yet.

| Label | Issues |
| --- | --- |
| `bug` | 70 |
| `spam` | 16 |
| `feature` | 15 |
| `docs` | 12 |
| `question` | 1 |

The classes are very uneven. Always answering `bug` would already score 61% accuracy (70 / 114), so report macro F1 and per-class results next to accuracy. One `question` issue is too few to say anything about that class.

### How labels were assigned

The labels are not purely hand-made. The author wrote the rules below and labelled by hand, without looking at output from the model under test (Gemini). An AI assistant (Claude) reviewed the labels against the rules, reading each title and the first 420 characters of each body:

1. After the first pass over 120 issues, it flagged 36. Those, and 12 whose titles had given away the answer, were cleared and labelled again by hand.
2. After the second pass, 30 of the 114 labels (26%) still did not match. On 2026-12-08 the assistant's corrections were applied with the author's approval.

| Corrected to | Issues |
| --- | --- |
| `bug` | `click` 3760, 3838, 3894; `flask` 6120, 6123, 6139, 6143, 6172, 6174; `requests` 7274, 7432, 7465, 7592, 7615 |
| `feature` | `click` 3718, 3822, 3882; `flask` 6180; `requests` 7284, 7601, 7621, 7641 |
| `spam` | `click` 3875; `flask` 6059, 6126; `requests` 7299, 7504 |
| `docs` | `requests` 7352, 7353, 7359 |

### Removed issues

| Issues | Reason |
| --- | --- |
| `flask` 6049, 6050, 6051, 6163 | The body was replaced after opening (`LLM junk removed`, or probably so for `spam`), so the original input is not in the data. |
| `click` 3786, 3907 | Maintainer release checklists. None of the five labels fits them.

### Labelling rules

Judge only the title and body, as they were when the issue was opened. That is all the bot sees, so comments, the maintainers' decision and the later fix are ignored.

| Label | Rule |
| --- | --- |
| `bug` | The author says something is broken, crashes or behaves differently from what is expected. |
| `feature` | The author asks for new behaviour or an improvement. |
| `question` | The author asks how to use or configure something, or why it works that way. |
| `docs` | The change asked for is in the documentation, README or examples. |
| `spam` | Advertising, gibberish, test or placeholder issues, or content unrelated to the project. |

Doubtful cases:

- A report of broken behaviour is `bug`, even if it turns out to be the author's own mistake.
- "How do I...?" is `question`. "It does not work when I..." is `bug`.
- A confusing or unhelpful error message is `feature`. A wrong error message is `bug`.
- A bug in an example inside the documentation is `docs`.
- A detailed report that looks AI-written is labelled by its content, not as `spam`.

### Titles changed after opening

Maintainers rename some issues after judging them. Such a title gives the model a hint it would never have on a new issue.

- 33 titles started with `[rejected AI]` (19 from click, 14 from flask). The tag was removed on 2026-12-07.
- 16 titles had been replaced with `AI junk`, `AI spam`, `spam` or `<spam>`. This was missed on 2026-12-07 and found during the label review. 4 of these issues were removed, and the other 12 got their opening title back on 2026-12-08, confirmed from GitHub's rename history.
- 4 other titles (`click` 3802, 3922, 3923, 3925) were also restored to their opening text.

Limit: the rename history was not checked for every issue, because of GitHub's rate limit without a token. Bodies edited after opening were not checked either, apart from the removed ones.

## Metrics

- Classification: accuracy, per-class precision and recall, macro F1
- Retrieval: hit rate@5
- Reliability: tool-call success rate, failure rate, fallback rate
- Efficiency: average cost per run, p50 and p95 latency

## Results

None yet.

## Ablation

None yet.

## Error analysis

None yet.
