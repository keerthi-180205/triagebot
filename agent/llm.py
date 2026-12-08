"""Gemini client wrapper for structured outputs, token usage, and cost calculation."""

from dataclasses import dataclass
from decimal import Decimal
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from common.config import Settings
from common.errors import TransientError, is_temporary

T = TypeVar("T", bound=BaseModel)

# USD per 1,000,000 tokens: (input_price, output_price). Add verified prices only.
PRICE_TABLE: dict[str, tuple[Decimal, Decimal]] = {
    "gemini-3.8-flash": (Decimal("0.15"), Decimal("0.60")),
}


class LLMError(Exception):
    """Raised when the LLM call fails or returns unusable output."""


class TransientLLMError(LLMError, TransientError):
    """The LLM was busy or rate limited, so the job should be tried again."""


@dataclass(frozen=True)
class TokenUsage:
    """Token counts from one LLM call."""

    input_tokens: int
    output_tokens: int


def calculate_cost(model: str, input_tokens: int, output_tokens: int) -> Decimal | None:
    """Return cost in USD, or None if `model` is not in PRICE_TABLE."""
    prices = PRICE_TABLE.get(model)
    if prices is None:
        return None
    in_price, out_price = prices
    return (input_tokens * in_price + output_tokens * out_price) / Decimal(1_000_000)


class LLMClient:
    """Async Gemini client returning validated Pydantic objects."""

    def __init__(self, settings: Settings) -> None:
        """Create the Gemini client from settings (never read os.environ directly)."""
        api_key = settings.gemini_api_key.get_secret_value()
        if not api_key:
            raise LLMError("GEMINI_API_KEY is not set")
        self.client = genai.Client(api_key=api_key)
        self.model = settings.llm_model

    async def structured(
        self, *, system: str, user: str, schema: type[T]
    ) -> tuple[T, TokenUsage, str]:
        """Call Gemini and return `(parsed_model, TokenUsage, model_name)`."""
        config = types.GenerateContentConfig(
            system_instruction=system, response_mime_type="application/json", response_schema=schema
        )
        try:
            response = await self.client.aio.models.generate_content(
                model=self.model, contents=user, config=config
            )
        except Exception as exc:
            error = TransientLLMError if is_temporary(exc) else LLMError
            raise error(f"Failed to generate content: {exc}") from exc
        if not isinstance(response.parsed, schema):
            raise LLMError("Gemini returned no parsed output")
        usage = response.usage_metadata
        input_tokens = (usage.prompt_token_count if usage else 0) or 0
        output_tokens = (usage.candidates_token_count if usage else 0) or 0
        return (response.parsed, TokenUsage(input_tokens, output_tokens), self.model)
