from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class EmbeddingResult:
    vectors: list[list[float]]
    provider: str
    model: str
    dimension: int


class EmbeddingProvider(ABC):
    """Common interface every embedding backend implements. Providers are
    swappable via platform_settings, but switching one is a re-embed
    operation, not a live toggle — see app/services/embeddings/registry.py."""

    provider_name: str

    @abstractmethod
    def embed(self, texts: list[str], *, input_type: Literal["document", "query"] = "document") -> EmbeddingResult:
        """input_type lets asymmetric-embedding providers (Mistral, Voyage)
        use their query-vs-document embedding mode where supported. Must
        return vectors already truncated/projected to the shared target
        dimension (see registry.TARGET_DIMENSION)."""
        raise NotImplementedError
