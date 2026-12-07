"""Tests for the scorers. Each expected value is worked out by hand."""

import pytest

from evals.scorers import accuracy

TRUTH = ["bug", "bug", "bug", "feature", "feature", "question"]
BOT = ["bug", "bug", "feature", "bug", "feature", "bug"]


def test_accuracy() -> None:
    """3 of the 6 answers match."""
    assert accuracy(TRUTH, BOT) == pytest.approx(3 / 6)
