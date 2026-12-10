"""Gemini provider through the OpenAI-compatible endpoint. Key and model from env."""

from __future__ import annotations

from .openai_compat import OpenAICompatibleProvider

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"


class GeminiProvider(OpenAICompatibleProvider):
    def __init__(self, api_key: str, model: str, **kwargs) -> None:
        super().__init__(
            name="gemini",
            model=model,
            base_url=GEMINI_BASE_URL,
            api_key=api_key,
            **kwargs,
        )
