from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


def reject_nul_bytes(value: str | None) -> str | None:
    if value is not None and "\x00" in value:
        raise ValueError("must not contain null bytes")
    return value


def strip_ws(value):
    if isinstance(value, str):
        reject_nul_bytes(value)
        return value.strip()
    return value


def reject_none(value):
    if value is None:
        raise ValueError("must not be null")
    return value


class WordCreate(BaseModel):
    word: str = Field(min_length=1, max_length=100)
    meaning: str = Field(min_length=1, max_length=1000)
    example_sentence: str | None = Field(None, min_length=1, max_length=500)

    _strip = field_validator("word", "meaning", "example_sentence", mode="before")(
        strip_ws
    )  # helper: s.strip() if str else s


class WordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    word: str
    meaning: str
    example_sentence: str | None
    user_id: int
    created_at: datetime


class DueWordResponse(WordResponse):
    interval_days: int
    next_review_at: datetime | None


class WordUpdate(BaseModel):
    word: str | None = Field(None, min_length=1, max_length=100)
    meaning: str | None = Field(None, min_length=1, max_length=1000)
    example_sentence: str | None = Field(None, min_length=1, max_length=500)

    _strip = field_validator("word", "meaning", "example_sentence", mode="before")(
        strip_ws
    )
    _no_explicit_null = field_validator("word", "meaning")(reject_none)


class WordPaginatedResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    items: list[WordResponse]
    total: int
    offset: int
    limit: int


class DueWordPaginatedResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    items: list[DueWordResponse]
    total: int
    offset: int
    limit: int
