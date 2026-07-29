import httpx

from app.services.embeddings.base import EmbeddingProvider, EmbeddingResult
from app.services.embeddings.registry import TARGET_DIMENSION

_API_URL = "https://api.voyageai.com/v1/embeddings"


class VoyageEmbeddingProvider(EmbeddingProvider):
    """This is the "Claude" embeddings option — Anthropic has no native
    embeddings endpoint and recommends Voyage AI as its embeddings partner."""

    provider_name = "voyage"

    def __init__(self, api_key: str, model: str = "voyage-4"):
        self.api_key = api_key
        self.model = model

    def embed(self, texts: list[str], *, input_type: str = "document") -> EmbeddingResult:
        response = httpx.post(
            _API_URL,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "input": texts,
                "input_type": input_type,
                "output_dimension": TARGET_DIMENSION,
            },
            timeout=60.0,
        )
        response.raise_for_status()
        payload = response.json()

        vectors = [item["embedding"] for item in sorted(payload["data"], key=lambda item: item["index"])]
        dimension = len(vectors[0]) if vectors else 0
        if vectors and dimension != TARGET_DIMENSION:
            raise ValueError(
                f"Voyage returned {dimension}-dim embeddings despite requesting "
                f"output_dimension={TARGET_DIMENSION} — check the model's supported dimensions."
            )
        return EmbeddingResult(vectors=vectors, provider=self.provider_name, model=self.model, dimension=dimension)
