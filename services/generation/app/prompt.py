"""Prompt assembly.

The prompt template is versioned. Context is rendered as numbered blocks that
carry the source metadata needed by the citation contract. The model is told to
answer from the context only and to emit the NO_ANSWER token when the context
does not support an answer.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .budget import TokenCounter, context_budget_tokens, rank_chunks

NO_ANSWER_TOKEN = "NO_ANSWER"

SYSTEM_TEMPLATE = """You are a banking policy question answering assistant.
Answer only using the CONTEXT blocks supplied in the user message.
Rules:
1. Use no outside knowledge: no memory, no assumptions, no invented fees, dates or limits.
2. If the CONTEXT does not contain enough information, reply with exactly {no_answer} and nothing else.
3. When you answer, refer to the context blocks you used by their number in square brackets, for example [2].
4. Never cite a block number that is not present in the CONTEXT.
5. Keep the answer short and quote the relevant condition or number exactly as written.
6. When the question compares banks or documents, answer per bank and cite each bank's blocks under its own name.
7. If the question names a bank or product with no supporting CONTEXT block, state that the indexed documents do not cover it for that bank. Do not guess its fees.
8. Do not recommend a best bank and do not give financial advice.
9. For a multi-part question, answer each part briefly.
Prompt template version: {version}"""

USER_TEMPLATE = """QUESTION:
{question}

CONTEXT:
{context}"""

CHUNK_TEMPLATE = """[{number}]
doc_id: {doc_id}
title: {title}
page: {page}
section: {section}
text:
{text}"""

NO_CONTEXT_TEXT = "(no context supplied)"


@dataclass(frozen=True)
class PromptBuild:
    messages: list[dict]
    used_chunks: list[dict]
    dropped_chunks: list[dict]
    prompt_tokens: int
    budget_tokens: int
    prompt_version: str

    @property
    def context_text(self) -> str:
        return "\n\n".join(str(chunk.get("text", "")) for chunk in self.used_chunks)

    @property
    def block_count(self) -> int:
        return len(self.used_chunks)


def _render_chunk(number: int, chunk: dict) -> str:
    section = chunk.get("section")
    return CHUNK_TEMPLATE.format(
        number=number,
        doc_id=chunk.get("doc_id", ""),
        title=chunk.get("title", ""),
        page=chunk.get("page", ""),
        section=section if section else "-",
        text=chunk.get("text", ""),
    )


@dataclass
class PromptBuilder:
    version: str
    counter: TokenCounter = field(default_factory=TokenCounter)

    def build(
        self,
        question: str,
        chunks: list[dict],
        budget_tokens: int | None = None,
        window_tokens: int = 8192,
        utilization_max: float = 0.8,
    ) -> PromptBuild:
        if budget_tokens is None:
            budget_tokens = context_budget_tokens(window_tokens, utilization_max)

        system = SYSTEM_TEMPLATE.format(
            no_answer=NO_ANSWER_TOKEN, version=self.version
        )
        header = USER_TEMPLATE.format(question=question, context="")
        header_tokens = self.counter.count(system) + self.counter.count(header)

        kept: list[dict] = []
        dropped: list[dict] = []
        blocks: list[str] = []
        seen: set[str] = set()
        total = header_tokens

        for chunk in rank_chunks(chunks):
            chunk_id = str(chunk.get("chunk_id", ""))
            if chunk_id in seen:
                continue
            seen.add(chunk_id)
            block = _render_chunk(len(kept) + 1, chunk)
            separator = "\n\n" if blocks else ""
            block_tokens = self.counter.count(separator + block)
            if total + block_tokens > budget_tokens:
                dropped.append(chunk)
                continue
            kept.append(chunk)
            blocks.append(block)
            total += block_tokens

        user = USER_TEMPLATE.format(
            question=question,
            context="\n\n".join(blocks) if blocks else NO_CONTEXT_TEXT,
        )
        prompt_tokens = self.counter.count(system) + self.counter.count(user)
        return PromptBuild(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            used_chunks=kept,
            dropped_chunks=dropped,
            prompt_tokens=prompt_tokens,
            budget_tokens=budget_tokens,
            prompt_version=self.version,
        )
