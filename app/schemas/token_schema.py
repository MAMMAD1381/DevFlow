from pydantic import BaseModel, ConfigDict, Field

from app.schemas.user import UserResponse


class TokenResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserResponse


class RefreshRequest(BaseModel):
    refresh_token: str


class OAuthExchangeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=256)
