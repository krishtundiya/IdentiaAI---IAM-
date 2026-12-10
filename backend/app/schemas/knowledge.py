from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Audience = Literal["all", "staff"]


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    category: str
    description: str | None
    audience: str
    source_type: str
    file_type: str
    original_filename: str | None
    file_size: int | None
    page_count: int | None
    chunk_count: int
    uploaded_by_name: str | None
    created_at: datetime


class ChunkOut(BaseModel):
    id: int
    chunk_index: int
    page_number: int | None
    section: str | None
    content: str


class DocumentDetail(DocumentOut):
    chunks: list[ChunkOut]


class QuestionIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)

    @field_validator("question")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 3:
            raise ValueError("Question is too short.")
        return v


class SourceOut(BaseModel):
    n: int
    chunk_id: int
    document_id: int
    title: str
    category: str
    page_number: int | None
    section: str | None
    excerpt: str
    score: float
    cited: bool


class AnswerOut(BaseModel):
    question: str
    answer: str
    insufficient_evidence: bool
    provider: str
    model_name: str | None
    fallback_reason: str | None
    label: str = "AI-generated from the documents listed below. Check the cited sources."
    sources: list[SourceOut]


class SearchOut(BaseModel):
    query: str
    results: list[SourceOut]
