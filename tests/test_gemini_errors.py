"""A busy Gemini must be retried; a bad request must not."""

from types import SimpleNamespace

import pytest
from google.genai import errors

from agent.llm import LLMClient, LLMError
from agent.schemas import Classification
from common.config import get_settings
from common.errors import TransientError
from retrieval.embedder import Embedder, EmbedderError


def failing_client(code: int) -> SimpleNamespace:
    """A fake Gemini client whose every call fails with this status code."""

    async def fail(**kwargs: object) -> None:
        raise errors.APIError(code, {"error": {"code": code, "message": "nope"}})

    models = SimpleNamespace(generate_content=fail, embed_content=fail)
    return SimpleNamespace(aio=SimpleNamespace(models=models))


@pytest.mark.parametrize(("code", "temporary"), [(503, True), (429, True), (400, False)])
async def test_only_temporary_errors_are_retried(
    monkeypatch: pytest.MonkeyPatch, code: int, temporary: bool
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    get_settings.cache_clear()
    llm = LLMClient(get_settings())
    embedder = Embedder(get_settings())
    llm.client = embedder.client = failing_client(code)

    with pytest.raises(LLMError) as llm_error:
        await llm.structured(system="s", user="u", schema=Classification)
    with pytest.raises(EmbedderError) as embed_error:
        await embedder.embed_query("text")

    assert isinstance(llm_error.value, TransientError) is temporary
    assert isinstance(embed_error.value, TransientError) is temporary
