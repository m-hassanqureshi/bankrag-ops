"""Query planner: turn a question into explicit retrieval tasks.

The planner keeps the existing bank detection rules, then exposes a small
structured plan. Each task carries its own filters and top-k value so the
gateway orchestration loop does not need to recompute routing decisions.
"""

from __future__ import annotations

from dataclasses import dataclass

try:
    from app.routing import COMPARE_PATTERN, banks_in_question, retrieval_banks
except ModuleNotFoundError:  # loaded as standalone modules in unit tests
    from routing import COMPARE_PATTERN, banks_in_question, retrieval_banks

DEFAULT_STRATEGY = "hybrid"
DEFAULT_RERANK = True


@dataclass(frozen=True)
class RetrievalTask:
    question: str
    filters: dict
    top_k: int


@dataclass(frozen=True)
class QueryPlan:
    question: str
    banks: tuple[str, ...]
    comparison: bool
    strategy: str
    rerank: bool
    tasks: tuple[RetrievalTask, ...]


def build_plan(
    question: str,
    *,
    filters: dict | None = None,
    top_k: int = 10,
    strategy: str | None = None,
    rerank: bool | None = None,
    default_strategy: str = DEFAULT_STRATEGY,
    default_rerank: bool = DEFAULT_RERANK,
) -> QueryPlan:
    """Build one retrieval task or per-bank fan-out tasks."""
    base_filters = dict(filters or {})
    explicit_bank = base_filters.get("bank")
    if explicit_bank:
        banks = (str(explicit_bank),)
        comparison = bool(COMPARE_PATTERN.search(question))
        tasks = (
            RetrievalTask(
                question=question,
                filters=base_filters,
                top_k=top_k,
            ),
        )
    else:
        selected = list(retrieval_banks(question))
        named = banks_in_question(question)
        comparison = bool(COMPARE_PATTERN.search(question)) or len(named) >= 2
        banks = tuple(selected)
        if len(selected) >= 2:
            per_bank = max(4, top_k // len(selected))
            tasks = tuple(
                RetrievalTask(
                    question=question,
                    filters={**base_filters, "bank": bank},
                    top_k=per_bank,
                )
                for bank in selected
            )
        elif len(selected) == 1:
            tasks = (
                RetrievalTask(
                    question=question,
                    filters={**base_filters, "bank": selected[0]},
                    top_k=top_k,
                ),
            )
        else:
            tasks = (
                RetrievalTask(
                    question=question,
                    filters=base_filters,
                    top_k=top_k,
                ),
            )
    return QueryPlan(
        question=question,
        banks=banks,
        comparison=comparison,
        strategy=strategy or default_strategy,
        rerank=default_rerank if rerank is None else rerank,
        tasks=tasks,
    )
