from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class GenerationResult:
    text: str
    provider: str
    model: str


class GenerationProvider(ABC):
    provider_name: str

    @abstractmethod
    def generate(self, *, system_prompt: str, user_prompt: str, max_tokens: int = 1024) -> GenerationResult:
        raise NotImplementedError
