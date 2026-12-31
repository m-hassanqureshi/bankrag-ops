"""Request and response schemas for the generation service (contract mirror)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RetrievedChunk(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str = Field(min_length=1)
    doc_id: str = Field(min_length=1)
    bank: str = Field(min_length=1)
    doc_type: Literal[
        "circular", "terms", "schedule_of_charges", "wallet_terms", "other"
    ]
    title: str = Field(min_length=1)
    url: str = Field(min_length=1)
    effective_date: str | None = None
    page: int = Field(ge=1)
    section: str | None = None
    chunk_index: int = Field(ge=0)
    text: str = Field(min_length=1)
    score: float
    parent_chunk_id: str | None = None
    prev_chunk_id: str | None = None
    next_chunk_id: str | None = None


class AnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=2000)
    chunks: list[RetrievedChunk]
    config_id: str | None = None
    prompt_version: str | None = None


class TextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=2000)
