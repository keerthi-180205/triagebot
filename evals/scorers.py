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
