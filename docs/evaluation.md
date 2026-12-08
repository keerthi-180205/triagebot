# Evaluation

Classification was measured on 2026-12-08. On the held-out test set the bot labelled 50 of 56 issues correctly (89.3% accuracy, 0.83 macro F1). Read [How much the labels matter](#how-much-the-labels-matter) with that number. Retrieval has not been measured.

Record only measured numbers.

## Dataset

114 closed issues: 38 from `pallets/click`, 36 from `pallets/flask` and 40 from `psf/requests`. 40 per repository were collected, newest first, on 2026-12-07 with `evals/collect.py`, and 6 were then removed (see below). `evals/split.py` splits each label in half with a fixed seed, giving 58 dev issues and 56 test issues.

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

All label changes were made before the model was run for the first time.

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
| `click` 3786, 3907 | Maintainer release checklists. None of the five labels fits them. |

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

## How it was measured

```bash
python -m evals.runner --split test
```

The runner calls only the agent's `classify` node, with the issue's title and body. It searches no code and cannot post to GitHub. Each run is saved in `evals/results/` with its date, commit, model, prompt hash and every answer. Model: `gemini-3.5-flash-lite`. Macro F1 covers `bug`, `feature`, `docs` and `spam`; `question` is left out because it has one issue (in dev).

## Results

Test set, run once. File `20261208_215553_test.json`, commit `12c93f3`, prompt `d6203437951e`.

| Measure | Result |
| --- | --- |
| Accuracy | 89.3% (50 / 56) |
| Macro F1 | 0.83 |
| Baseline: always answer `bug` | 62.5% accuracy (35 / 56) |
| Calls that failed | 0 |
| Tokens per issue (average) | 750 input, 57 output |
| Time per issue | 9.6 s median, 29.6 s at p95 |

| Label | Issues | Precision | Recall | F1 |
| --- | --- | --- | --- | --- |
| `bug` | 35 | 0.89 | 0.97 | 0.93 |
| `feature` | 7 | 0.80 | 0.57 | 0.67 |
| `docs` | 6 | 0.80 | 0.67 | 0.73 |
| `spam` | 8 | 1.00 | 1.00 | 1.00 |

The time per issue includes any waiting between retries when the service was busy, and retries are not counted separately. Cost is not reported: there is no verified price for this model in the price table.

### How much the labels matter

The same answers, marked against the labels as they were before the 30 AI-assisted corrections:

| Run | Final labels | Before the corrections |
| --- | --- | --- |
| Dev (57 answered) | 94.7% accuracy, 0.92 macro F1 | 68.4% accuracy, 0.65 macro F1 |
| Test (56 answered) | 89.3% accuracy, 0.83 macro F1 | 83.9% accuracy, 0.74 macro F1 |

The reported scores depend heavily on those corrections. They follow the written rules and were made before any model run, but they were made by one AI and the model under test is another, so the two may lean the same way. A second human labeller would be the way to check this.

### Other limits

- The sets are small. One test issue is 1.8 points of accuracy, and 14 points of `feature` recall.
- All issues are recent ones from three Python libraries.
- Each prompt was run once per set, and a model can answer differently on another run.

## Ablation

One change: the classification prompt. Prompt B added the repository name and a longer definition of spam, with examples closely modelled on prompt A's three mistakes on dev. Dev set only.

| Measure | Prompt A (original) | Prompt B |
| --- | --- | --- |
| Correct | 54 / 57 answered (1 failed with a 503) | 54 / 58 answered |
| Correct on the 57 both answered | 54 | 53 |
| Macro F1 | 0.92 | 0.96 |
| `spam` recall | 5 / 8 | 8 / 8 |
| `bug` recall | 34 / 34 | 31 / 35 |
| Input tokens per issue | 736 | 894 |

**Prompt A was kept.** B raised macro F1, because `spam` is a small class and three fixes move its score a lot. But it called two reports about the project's own code `spam`, which for a triage bot means a real security or quality report is dropped. Its gain on `spam` is also probably inflated by the examples. Prompt B was never run on the test set.

## Error analysis

All six wrong answers on the test set. The causes are a reading of each case, not something tested.

| Issue | Expected | Got | Likely cause |
| --- | --- | --- | --- |
| `requests` 7615 | `bug` | `feature` | Written as a "proposed fix", so the bot followed the framing, not the broken behaviour described. |
| `requests` 7359 | `docs` | `bug` | The documentation site displays wrongly. The prompt does not say that a broken docs page counts as `docs`. |
| `requests` 7459 | `docs` | `bug` | A badly indented docstring breaks documentation builds. It is both documentation and a failure. |
| `click` 3718 | `feature` | `bug` | A missing test, worded like a defect report. The prompt does not say where tests and clean-up belong. |
| `flask` 6180 | `feature` | `bug` | Removing unused code. Same cause as above. |
| `requests` 7284 | `feature` | `docs` | Asks to clarify a warning message in the code. "Clarify" reads like a documentation request. |

Five of the six are among the 30 corrected labels, so they are borderline cases. The common cause is that the labelling rules decide doubtful cases that the prompt never mentions. Adding those rules to the prompt is the obvious next experiment. Because it would be inspired by test mistakes, it needs new test issues before its score can be trusted.

## Not measured

- Retrieval hit rate@5: needs the files changed by each fix, and an index of each repository from before it.
- Tool-call success rate, fallback rate and cost per run of the full agent.
