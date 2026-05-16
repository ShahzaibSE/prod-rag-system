from typing import Protocol


class LLMProvider(Protocol):
    model_name: str

    async def generate(self, prompt: list[dict], max_tokens: int) -> str: ...
