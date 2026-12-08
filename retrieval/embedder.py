"""Turn code chunks and search queries into 768-dimension vectors using Gemini."""

from google import genai
from google.genai import types

from common.config import Settings
from common.errors import TransientError, is_temporary
from retrieval.chunker import CodeChunk

EMBEDDING_MODEL = "gemini-embedding-2"
EMBEDDING_DIM = 768
# Safe character cap per request so a chunk with very long lines stays under 8,192 tokens.
MAX_INPUT_CHARS = 20000
BATCH_SIZE = 50


class EmbedderError(Exception):
    """Raised when the embedding API fails or returns unexpected output."""


class TransientEmbedderError(EmbedderError, TransientError):
    """The API was busy or rate limited, so the job should be tried again."""


class Embedder:
    """Async client for embedding code chunks and issue queries."""

    def __init__(self, settings: Settings) -> None:
        """Create the Gemini client from settings (never read os.environ directly)."""
        api_key = settings.gemini_api_key.get_secret_value()
        if not api_key:
            raise EmbedderError("GEMINI_API_KEY is not set")
        self.client = genai.Client(api_key=api_key)
        self.model = EMBEDDING_MODEL
        self.config = types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIM)

    async def embed_documents(self, chunks: list[CodeChunk]) -> list[list[float]]:
        """Return one 768-float vector per CodeChunk, in the same order."""
        if not chunks:
            return []

        vectors: list[list[float]] = []
        for start in range(0, len(chunks), BATCH_SIZE):
            batch = chunks[start : start + BATCH_SIZE]
            contents = [
                types.Content(
                    parts=[
                        types.Part(text=f"title: {c.path} | text: {c.content}"[:MAX_INPUT_CHARS])
                    ]
                )
                for c in batch
            ]
            try:
                response = await self.client.aio.models.embed_content(
                    model=self.model,
                    contents=contents,
                    config=self.config,
                )
            except Exception as exc:
                error = TransientEmbedderError if is_temporary(exc) else EmbedderError
                raise error(f"Gemini embed_content failed: {exc}") from exc

            embeddings = response.embeddings or []
            if len(embeddings) != len(batch):
                raise EmbedderError(f"Expected {len(batch)} embeddings, got {len(embeddings)}")
            for emb in embeddings:
                values = list(emb.values or [])
                if len(values) != EMBEDDING_DIM:
                    raise EmbedderError(f"Expected {EMBEDDING_DIM} dimensions, got {len(values)}")
                vectors.append(values)

        return vectors

    async def embed_query(self, text: str) -> list[float]:
        """Return one 768-float vector for a search query (e.g. an issue title + body)."""
        prompt = f"task: code retrieval | query: {text}"[:MAX_INPUT_CHARS]
        try:
            response = await self.client.aio.models.embed_content(
                model=self.model,
                contents=prompt,
                config=self.config,
            )
        except Exception as exc:
            error = TransientEmbedderError if is_temporary(exc) else EmbedderError
            raise error(f"Gemini embed_content failed: {exc}") from exc

        embeddings = response.embeddings or []
        if len(embeddings) != 1:
            raise EmbedderError(f"Expected 1 embedding, got {len(embeddings)}")
        values = list(embeddings[0].values or [])
        if len(values) != EMBEDDING_DIM:
            raise EmbedderError(f"Expected {EMBEDDING_DIM} dimensions, got {len(values)}")
        return values
