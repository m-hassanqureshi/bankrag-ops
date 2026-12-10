"""Groq provider. Base URL is fixed; key and model come from the environment."""

from __future__ import annotations

from .openai_compat import OpenAICompatibleProvider

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


class GroqProvider(OpenAICompatibleProvider):
    def __init__(self, api_key: str, model: str, **kwargs) -> None:
        super().__init__(
            name="groq",
            model=model,
            base_url=GROQ_BASE_URL,
            api_key=api_key,
            **kwargs,
        )
