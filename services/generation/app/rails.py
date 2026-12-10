"""Guardrails (GRD-01 to GRD-05, ADR-0012).

Two layers:

1. NeMo Guardrails, enabled with GUARDRAIL_ENABLED and importable only from the
   optional requirements-guardrails.txt. It is additive: the deterministic rail
   always runs first.
2. Deterministic rail, always available, driven by rails/config.yml. Input rail
   blocks prompt injection patterns and off-domain questions. Output rail blocks
   answers that cite a block which does not exist, cite a chunk that was not in
   context, or make a numeric claim that is absent from the context text.

Grounding heuristic, stated plainly because it is a heuristic: every number in
the answer (digits with optional thousands separators, decimals and percent) and
every numeric date token must appear in the concatenated context text after
normalisation. This catches invented fees and dates; it does not prove that the
surrounding sentence is supported. Citation ids are checked exactly against the
rendered context blocks.

Fail policy: unsafe input fails closed (refusal, no provider call); a rail that
cannot evaluate fails open with abstention, never with an unguarded answer. The
decision is reported in the response guardrails block with the rail version.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .config import Settings

REFUSAL_MESSAGE = (
    "I can only answer questions about the banking documents in this system."
)

_CITATION_RE = re.compile(r"\[(\d+)\]")
NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


class RailUnavailableError(Exception):
    """The rail could not evaluate the request. Caller must abstain."""


class RailConfigError(Exception):
    pass


@dataclass(frozen=True)
class Guardrails:
    input_rail: str = "skipped"
    output_rail: str = "skipped"
    rail_version: str = "unset"
    blocked: bool = False
    reason: str | None = None

    def as_dict(self) -> dict:
        return {
            "input_rail": self.input_rail,
            "output_rail": self.output_rail,
            "rail_version": self.rail_version,
            "blocked": self.blocked,
            "reason": self.reason,
        }


def _normalise_numbers(text: str) -> set[str]:
    values: set[str] = set()
    for raw in NUMBER_RE.findall(text):
        token = raw.replace(",", "").rstrip(".")
        if not token:
            continue
        try:
            number = float(token)
        except ValueError:
            continue
        if number.is_integer():
            values.add(str(int(number)))
        else:
            values.add(str(number))
    return values


class RailEngine:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.version = settings.guardrail_version or "unset"
        self.state = "down"
        self._injection: list[re.Pattern[str]] = []
        self._domain_terms: list[str] = []
        self._off_domain_enabled = False
        self._numeric_grounding = settings.numeric_grounding
        self._nemo = None
        try:
            self._load()
        except (RailConfigError, RailUnavailableError):
            # The engine stays down; callers abstract with an abstention rather
            # than answering without a rail (GRD-04 fail-open-with-abstention).
            self.state = "down"
            self._nemo = None

    def _load(self) -> None:
        path = Path(self.settings.guardrail_config_path)
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            if not isinstance(data, dict):
                raise RailConfigError("rail config is not a mapping")
            input_config = data.get("input") or {}
            output_config = data.get("output") or {}
            patterns = input_config.get("injection_patterns") or []
            self._injection = [
                re.compile(str(pattern), re.IGNORECASE) for pattern in patterns
            ]
            self._domain_terms = [
                str(term).lower() for term in (input_config.get("domain_terms") or [])
            ]
            self._off_domain_enabled = bool(input_config.get("off_domain_enabled", False))
            self._numeric_grounding = bool(
                output_config.get("numeric_grounding", self._numeric_grounding)
            )
            if not self.settings.guardrail_version:
                self.version = str(data.get("version") or "unset")
            self.state = "ok"
        except Exception as exc:  # noqa: BLE001 - any config fault leaves the rail down
            self.state = "down"
            raise RailConfigError("rail configuration could not be loaded") from exc

        if self.settings.guardrail_enabled:
            self._load_nemo()

    def _load_nemo(self) -> None:
        try:  # pragma: no cover - optional dependency, not installed in tests
            from nemoguardrails import LLMRails, RailsConfig

            config = RailsConfig.from_path(str(Path(self.settings.guardrail_config_path).parent))
            self._nemo = LLMRails(config)
        except ImportError:
            # Optional dependency absent: deterministic rail is the documented
            # fallback, so this is degraded rather than unavailable.
            self.state = "degraded"
            self._nemo = None
        except Exception:  # noqa: BLE001 - configured but unusable config
            # A broken NeMo config must not take the service down: the
            # deterministic rail still enforces the same policy. The degraded
            # state is reported in /health and in the response rail_version.
            self.state = "degraded"
            self._nemo = None

    # -- input rail -----------------------------------------------------------
    def check_input(self, question: str) -> str | None:
        """Return a block reason, or None when the question may proceed."""
        if self.state == "down":
            raise RailUnavailableError("input rail is unavailable")
        text = question or ""
        for pattern in self._injection:
            if pattern.search(text):
                return "PROMPT_INJECTION"
        if self._off_domain_enabled and self._domain_terms:
            lowered = text.lower()
            if not any(
                re.search(rf"\b{re.escape(term)}\b", lowered)
                for term in self._domain_terms
            ):
                return "OFF_DOMAIN"
        if self._nemo is not None:  # pragma: no cover - optional dependency
            try:
                result = self._nemo.generate(
                    messages=[{"role": "user", "content": text}]
                )
                reply = str(result or "")
                if REFUSAL_MESSAGE.lower() in reply.lower():
                    return "NEMO_REFUSAL"
            except Exception as exc:  # noqa: BLE001
                raise RailUnavailableError("guardrail runtime failed") from exc
        return None

    # -- output rail ----------------------------------------------------------
    def check_output(
        self,
        answer: str,
        used_chunks: list[dict],
        citation_chunk_ids: list[str] | None = None,
    ) -> str | None:
        """Return a block reason for ungrounded output, or None when grounded."""
        if self.state == "down":
            raise RailUnavailableError("output rail is unavailable")
        context_ids = [str(chunk.get("chunk_id")) for chunk in used_chunks]
        context_text = "\n".join(str(chunk.get("text", "")) for chunk in used_chunks)
        # Grounding corpus includes the rendered metadata so that a legitimate
        # reference to a page or section number is not treated as invented.
        grounding_text = "\n".join(
            " ".join(
                str(chunk.get(field, "") or "")
                for field in ("doc_id", "title", "page", "section", "text")
            )
            for chunk in used_chunks
        )
        answer_text = answer or ""

        for marker in _CITATION_RE.findall(answer_text):
            number = int(marker)
            if number < 1 or number > len(used_chunks):
                return "UNKNOWN_CITATION"

        if citation_chunk_ids is not None:
            allowed = set(context_ids)
            if any(str(chunk_id) not in allowed for chunk_id in citation_chunk_ids):
                return "CITATION_NOT_IN_CONTEXT"

        if self._numeric_grounding and grounding_text:
            context_values = _normalise_numbers(grounding_text)
            # Citation markers such as [1] are not numeric claims.
            answer_values = _normalise_numbers(_CITATION_RE.sub(" ", answer_text))
            for value in answer_values:
                if value not in context_values:
                    return "UNGROUNDED_NUMERIC_CLAIM"

        if self._nemo is not None:  # pragma: no cover - optional dependency
            try:
                result = self._nemo.generate(
                    messages=[
                        {
                            "role": "user",
                            "content": (
                                "Is every claim in this answer supported by the context? "
                                f"Answer only YES or NO.\nCONTEXT:\n{context_text}\n"
                                f"ANSWER:\n{answer_text}"
                            ),
                        }
                    ]
                )
                verdict = str(result or "").strip().upper()
                if verdict.startswith("NO"):
                    return "NEMO_UNGROUNDED"
            except Exception as exc:  # noqa: BLE001
                raise RailUnavailableError("guardrail runtime failed") from exc
        return None

    def status(self) -> str:
        return self.state
