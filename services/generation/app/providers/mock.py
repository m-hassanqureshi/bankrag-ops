"""Local OpenAI-compatible mock provider.

Enabled only when LLM_BASE_URL or MOCK_LLM_URL is set, which the load test and
the offline demo use. No API key is sent and the provider is never part of a
live chain.
"""

from __future__ import annotations

from .openai_compat import OpenAICompatibleProvider

MOCK_PROVIDER_NAME = "mock"


class MockProvider(OpenAICompatibleProvider):
    def __init__(self, base_url: str, model: str, **kwargs) -> None:
        super().__init__(
            name=MOCK_PROVIDER_NAME,
            model=model,
            base_url=base_url,
            api_key=None,
            **kwargs,
        )
