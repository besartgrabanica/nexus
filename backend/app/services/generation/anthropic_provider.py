import anthropic

from app.services.generation.base import GenerationProvider, GenerationResult


class AnthropicGenerationProvider(GenerationProvider):
    """This is the "Claude" generation option. Called via the official
    anthropic SDK, not raw HTTP, per this project's Claude-integration
    convention."""

    provider_name = "anthropic"

    def __init__(self, api_key: str, model: str = "claude-sonnet-5"):
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model

    def generate(self, *, system_prompt: str, user_prompt: str, max_tokens: int = 1024) -> GenerationResult:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )

        if response.stop_reason == "refusal":
            return GenerationResult(
                text="I can't answer that question.",
                provider=self.provider_name,
                model=self.model,
            )

        text = next((block.text for block in response.content if block.type == "text"), "")
        return GenerationResult(text=text, provider=self.provider_name, model=self.model)
