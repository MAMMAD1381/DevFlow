import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


def validate_iranian_phone(v: str | None) -> str | None:
    if v is None:
        return v
    if not re.fullmatch(r"09\d{9}", v):
        raise ValueError("phone must be Iranian format: 09xxxxxxxxx")
    return v

class UserCreate(BaseModel):
    username: str
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    phone: str | None = None

    _validate_phone = field_validator("phone")(validate_iranian_phone)


class UserUpdate(BaseModel):
    username: str | None = None
    phone: str | None = None
    password: str | None = Field(None, min_length=8, max_length=128)

    _validate_phone = field_validator("phone")(validate_iranian_phone)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: EmailStr
    created_at: datetime
    phone: str | None
    role: str

    _validate_phone = field_validator("phone")(validate_iranian_phone)


class UserLogin(BaseModel):
    email: EmailStr
    password: str
