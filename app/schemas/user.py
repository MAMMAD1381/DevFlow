from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, field_validator

import re


class UserCreate(BaseModel):
    username: str
    email: EmailStr
    password: str
    phone: str | None = None

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not re.fullmatch(r"09\d{9}", v):
            raise ValueError("phone must be Iranian format: 09xxxxxxxxx")
        return v


class UserUpdate(BaseModel):
    username: str | None = None
    phone: str | None = None
    password: str | None = None
    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not re.fullmatch(r"09\d{9}", v):
            raise ValueError("phone must be Iranian format: 09xxxxxxxxx")
        return v


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: EmailStr
    created_at: datetime
    phone: str | None
    role: str


class UserLogin(BaseModel):
    email: EmailStr
    password: str
