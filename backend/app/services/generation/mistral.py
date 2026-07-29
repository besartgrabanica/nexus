import httpx

from app.services.generation.base import GenerationProvider, GenerationResult

_API_URL = "https://api.mistral.ai/v1/chat/completions"


class MistralGenerationProvider(GenerationProvider):
    provider_name = "mistral"

    def __init__(self, api_key: str, model: str = "mistral-large-latest"):
        self.api_key = api_key
        self.model = model

    def generate(self, *, system_prompt: str, user_prompt: str, max_tokens: int = 1024) -> GenerationResult:
        response = httpx.post(
            _API_URL,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "max_tokens": max_tokens,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=60.0,
        )
        response.raise_for_status()
        payload = response.json()
        text = payload["choices"][0]["message"]["content"]
        return GenerationResult(text=text, provider=self.provider_name, model=self.model)
