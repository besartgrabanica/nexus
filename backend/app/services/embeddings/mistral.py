import httpx

from app.services.embeddings.base import EmbeddingProvider, EmbeddingResult
from app.services.embeddings.registry import TARGET_DIMENSION

_API_URL = "https://api.mistral.ai/v1/embeddings"


class MistralEmbeddingProvider(EmbeddingProvider):
    provider_name = "mistral"

    def __init__(self, api_key: str, model: str = "mistral-embed"):
        self.api_key = api_key
        self.model = model

    def embed(self, texts: list[str], *, input_type: str = "document") -> EmbeddingResult:
        # mistral-embed has no distinct query/document mode as of this
        # writing — input_type is accepted by the shared interface but has
        # no effect on the request. Verify against current Mistral docs if
        # that changes.
        response = httpx.post(
            _API_URL,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "input": texts},
            timeout=60.0,
        )
        response.raise_for_status()
        payload = response.json()

        vectors = [item["embedding"] for item in sorted(payload["data"], key=lambda item: item["index"])]
        dimension = len(vectors[0]) if vectors else 0
        if vectors and dimension != TARGET_DIMENSION:
            raise ValueError(
                f"Mistral returned {dimension}-dim embeddings, expected {TARGET_DIMENSION} "
                "(the shared pgvector column width) — check whether mistral-embed's native "
                "dimension has changed."
            )
        return EmbeddingResult(vectors=vectors, provider=self.provider_name, model=self.model, dimension=dimension)
