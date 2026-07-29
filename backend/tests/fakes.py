from app.services.embeddings.base import EmbeddingResult
from app.services.generation.base import GenerationResult

FAKE_DIMENSION = 1024


class FakeEmbeddingProvider:
    """Deterministic, network-free stand-in for a real EmbeddingProvider.
    Tracks every call so RBAC tests can assert "never called" when a query
    should be denied before reaching a provider at all."""

    provider_name = "fake"
    model = "fake-embed-1"

    def __init__(self, vector_fn=None):
        self.calls: list[tuple[tuple[str, ...], str]] = []
        # Default: a text's vector is derived from its own hash, so distinct
        # texts get distinct (but deterministic, reproducible) vectors —
        # lets tests control retrieval ranking by controlling input text.
        self._vector_fn = vector_fn or _hash_vector

    def embed(self, texts: list[str], *, input_type: str = "document") -> EmbeddingResult:
        self.calls.append((tuple(texts), input_type))
        vectors = [self._vector_fn(text) for text in texts]
        return EmbeddingResult(vectors=vectors, provider=self.provider_name, model=self.model, dimension=FAKE_DIMENSION)


class FakeGenerationProvider:
    provider_name = "fake"
    model = "fake-gen-1"

    def __init__(self, answer: str = "This is a fake answer."):
        self.calls: list[tuple[str, str]] = []
        self.answer = answer

    def generate(self, *, system_prompt: str, user_prompt: str, max_tokens: int = 1024) -> GenerationResult:
        self.calls.append((system_prompt, user_prompt))
        return GenerationResult(text=self.answer, provider=self.provider_name, model=self.model)


def _hash_vector(text: str) -> list[float]:
    seed = sum(text.encode("utf-8")) or 1
    return [((seed * (i + 1)) % 997) / 997 for i in range(FAKE_DIMENSION)]
