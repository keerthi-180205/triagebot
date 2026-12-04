"""Structured output models for the triage agent's LLM calls."""

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class Category(str, Enum):
    """Allowed issue labels that TriageBot can apply."""

    BUG = "bug"
    FEATURE = "feature"
    QUESTION = "question"
    DOCS = "docs"
    SPAM = "spam"


class Classification(BaseModel):
    """Output of the classify node."""

    category: Category
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str


class Decision(BaseModel):
    """Output of the decide node."""

    action: Literal["label_only", "ask_for_info", "point_to_files"]
    files: list[str]
    comment: str
