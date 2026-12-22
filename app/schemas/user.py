import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


def reject_nul_bytes(value):
    if isinstance(value, str) and "\x00" in value:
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


def validate_iranian_phone(v: str | None) -> str | None:
    if v is None:
        return v
    if not re.fullmatch(r"09\d{9}", v):
        raise ValueError("phone must be Iranian format: 09xxxxxxxxx")
    return v


class UserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    phone: str | None = None

    _strip_username = field_validator("username", mode="before")(strip_ws)
    _no_nul_password = field_validator("password", mode="before")(reject_nul_bytes)
    _validate_phone = field_validator("phone")(validate_iranian_phone)


class UserUpdate(BaseModel):
    username: str | None = Field(None, min_length=1, max_length=50)
    phone: str | None = None
    password: str | None = Field(None, min_length=8, max_length=128)

    _strip_username = field_validator("username", mode="before")(strip_ws)
    _no_explicit_null = field_validator("username", "password")(reject_none)
    _no_nul_password = field_validator("password", mode="before")(reject_nul_bytes)
    _validate_phone = field_validator("phone")(validate_iranian_phone)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: EmailStr
    email_verified: bool = False
    created_at: datetime
    phone: str | None
    phone_verified: bool = False
    has_password: bool = True
    role: str


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class SignupPendingResponse(BaseModel):
    message: str
    email: EmailStr
    expires_in: int
    resend_after: int


class SignupVerifyRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")

    _strip_code = field_validator("code", mode="before")(strip_ws)


class SignupResendRequest(BaseModel):
    email: EmailStr


class EmailChangeSendOtpRequest(BaseModel):
    new_email: EmailStr = Field(max_length=255)


class EmailChangeVerifyRequest(BaseModel):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")

    _strip_code = field_validator("code", mode="before")(strip_ws)


class OtpSentResponse(BaseModel):
    message: str
    expires_in: int
    resend_after: int


class PhoneSendOtpRequest(BaseModel):
    phone: str | None = None

    _strip_phone = field_validator("phone", mode="before")(strip_ws)
    _validate_phone = field_validator("phone")(validate_iranian_phone)


class PhoneVerifyRequest(BaseModel):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")

    _strip_code = field_validator("code", mode="before")(strip_ws)


class PasswordForgotRequest(BaseModel):
    email: EmailStr = Field(max_length=255)


class PasswordResetRequest(BaseModel):
    email: EmailStr = Field(max_length=255)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    new_password: str = Field(min_length=8, max_length=128)

    _strip_code = field_validator("code", mode="before")(strip_ws)
    _no_nul_password = field_validator("new_password", mode="before")(reject_nul_bytes)
