"""Score the agent's answers against the hand-labelled answers.

Plain functions: no network, no database, no LLM.

In every function:
    truth      your labels, for example ["bug", "feature"]
    predicted  the bot's labels, for the same issues in the same order
"""


def accuracy(truth: list[str], predicted: list[str]) -> float:
    """Share of all issues where the bot's label equals yours."""
    if not truth:
        return 0.0
    correct = 0
    for t, p in zip(truth, predicted, strict=True):
        if t == p:
            correct += 1
    return correct / len(truth)


def precision(truth: list[str], predicted: list[str], label: str) -> float:
    """Of the issues the bot called `label`, the share that really are `label`."""
    bottom = 0
    top = 0
    for t, p in zip(truth, predicted, strict=True):
        if p == label:
            bottom += 1
            if t == label:
                top += 1
    if bottom == 0:
        return 0.0
    return top / bottom


def recall(truth: list[str], predicted: list[str], label: str) -> float:
    """Of the issues that really are `label`, the share the bot found."""
    top = 0
    bottom = 0
    for t, p in zip(truth, predicted, strict=True):
        if t == label:
            bottom += 1
            if p == label:
                top += 1
    if bottom == 0:
        return 0.0
    return top / bottom


def f1(truth: list[str], predicted: list[str], label: str) -> float:
    """One score from precision and recall. It stays low if either is low."""
    p = precision(truth, predicted, label)
    r = recall(truth, predicted, label)
    if p + r == 0:
        return 0.0
    return 2 * p * r / (p + r)


def macro_f1(truth: list[str], predicted: list[str], labels: list[str]) -> float:
    """Average F1 over all categories, so rare ones count as much as common ones."""

    if not labels:
        return 0.0
    scores = [f1(truth, predicted, label) for label in labels]
    return sum(scores) / len(labels)


def hit_rate(retrieved: list[list[str]], relevant: list[list[str]], k: int = 5) -> float:
    """Share of issues where a file the fix changed is among the top k search results.

    retrieved  for each issue, the paths search returned, best first
    relevant   for each issue, the files the fix changed (empty if unknown)
    """
    hits = 0
    counted = 0

    for ret, rel in zip(retrieved, relevant, strict=True):
        if not rel:
            continue
        counted += 1
        if set(ret[:k]) & set(rel):
            hits += 1
    if counted == 0:
        return 0.0
    return hits / counted
