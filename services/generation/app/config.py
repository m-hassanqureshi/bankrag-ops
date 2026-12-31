"""Environment-driven configuration for the generation service.

Every tunable value comes from the environment. No model name, price or provider
credential is written into source. Defaults are safe placeholders only.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

SERVICE = "generation"
PORT = 8084

DEFAULT_RAIL_CONFIG = Path(__file__).resolve().parent.parent / "rails" / "config.yml"


def _str(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    if value is None:
        return default
    value = value.strip()
    return value or default


def _int(name: str, default: int) -> int:
    raw = _str(name)
    return default if raw is None else int(raw)


def _float(name: str, default: float) -> float:
    raw = _str(name)
    return default if raw is None else float(raw)


def _bool(name: str, default: bool) -> bool:
    raw = _str(name)
    if raw is None:
        return default
    return raw.lower() in {"1", "true", "yes", "on"}


def _csv(name: str, default: str) -> tuple[str, ...]:
    raw = _str(name, default) or default
    return tuple(part.strip() for part in raw.split(",") if part.strip())


@dataclass(frozen=True)
class Settings:
    prompt_version: str = "prompt-v2"
    supported_prompt_versions: tuple[str, ...] = ("prompt-v1", "prompt-v2")
    context_window_tokens: int = 8192
    context_budget_utilization_max: float = 0.8
    max_output_tokens: int = 512
    llm_timeout_s: float = 20.0
    llm_max_retries: int = 2
    llm_backoff_base_s: float = 0.5
    llm_backoff_max_s: float = 8.0
    retry_after_max_s: float = 60.0
    breaker_failure_threshold: int = 3
    breaker_cooldown_s: float = 30.0
    llm_provider_order: tuple[str, ...] = ("groq", "gemini")
    groq_api_key: str | None = None
    groq_model: str | None = None
    groq_models: tuple[str, ...] = ()
    gemini_api_key: str | None = None
    gemini_model: str | None = None
    gemini_models: tuple[str, ...] = ()
    mock_base_url: str | None = None
    mock_model: str = "local-model"
    guardrail_enabled: bool = False
    guardrail_version: str | None = None
    guardrail_rail_model: str | None = None
    guardrail_config_path: Path = field(default_factory=lambda: DEFAULT_RAIL_CONFIG)
    numeric_grounding: bool = True
    abstain_score_threshold: float = 0.0
    grounding_check_enabled: bool = False
    redaction_version: str = "pii-v1"
    app_version: str = "0.0.0"

    @classmethod
    def from_env(cls) -> "Settings":
        prompt_version = _str("PROMPT_VERSION", "prompt-v2") or "prompt-v2"
        supported = _csv("SUPPORTED_PROMPT_VERSIONS", prompt_version)
        mock_base_url = _str("LLM_BASE_URL") or _str("MOCK_LLM_URL")
        mock_model = (
            _str("MOCK_LLM_MODEL")
            or _str("LLM_MODEL")
            or "local-model"
        )
        return cls(
            prompt_version=prompt_version,
            supported_prompt_versions=supported,
            context_window_tokens=_int("CONTEXT_WINDOW_TOKENS", 8192),
            context_budget_utilization_max=_float("CONTEXT_BUDGET_UTILIZATION_MAX", 0.8),
            max_output_tokens=_int("LLM_MAX_OUTPUT_TOKENS", 512),
            llm_timeout_s=_float("LLM_TIMEOUT_S", 20.0),
            llm_max_retries=_int("LLM_MAX_RETRIES", 2),
            llm_backoff_base_s=_float("LLM_BACKOFF_BASE_S", 0.5),
            llm_backoff_max_s=_float("LLM_BACKOFF_MAX_S", 8.0),
            retry_after_max_s=_float("LLM_RETRY_AFTER_MAX_S", 60.0),
            breaker_failure_threshold=_int("LLM_BREAKER_FAILURE_THRESHOLD", 3),
            breaker_cooldown_s=_float("LLM_BREAKER_COOLDOWN_S", 30.0),
            llm_provider_order=_csv("LLM_PROVIDER_ORDER", "groq,gemini"),
            groq_api_key=_str("GROQ_API_KEY"),
            groq_model=_str("GROQ_MODEL"),
            groq_models=_csv("GROQ_MODELS", _str("GROQ_MODEL") or ""),
            gemini_api_key=_str("GEMINI_API_KEY"),
            gemini_model=_str("GEMINI_MODEL"),
            gemini_models=_csv("GEMINI_MODELS", _str("GEMINI_MODEL") or ""),
            mock_base_url=mock_base_url,
            mock_model=mock_model,
            guardrail_enabled=_bool("GUARDRAIL_ENABLED", False),
            guardrail_version=_str("GUARDRAIL_VERSION"),
            guardrail_rail_model=_str("GUARDRAIL_RAIL_MODEL"),
            guardrail_config_path=Path(
                _str("GUARDRAIL_CONFIG_PATH") or DEFAULT_RAIL_CONFIG
            ),
            numeric_grounding=_bool("RAIL_NUMERIC_GROUNDING", True),
            abstain_score_threshold=_float("ABSTAIN_SCORE_THRESHOLD", 0.0),
            grounding_check_enabled=_bool("GROUNDING_CHECK_ENABLED", False),
            redaction_version=_str("PII_PATTERN_VERSION", "pii-v1") or "pii-v1",
            app_version=_str("APP_VERSION", "0.0.0") or "0.0.0",
        )


def get_settings() -> Settings:
    return Settings.from_env()
