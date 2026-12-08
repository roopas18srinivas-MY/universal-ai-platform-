"""Schemas for signup, login and token responses."""

import re

from pydantic import BaseModel, Field, field_validator

_EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
_USERNAME_PATTERN = r"^[A-Za-z0-9_.-]+$"


class SignupRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255, pattern=_EMAIL_PATTERN)
    username: str = Field(min_length=3, max_length=50, pattern=_USERNAME_PATTERN)
    # repr=False keeps the password out of logs and error messages.
    password: str = Field(min_length=8, max_length=128, repr=False)

    @field_validator("password")
    @classmethod
    def _password_strength(cls, value: str) -> str:
        if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
            raise ValueError("Password must contain at least one letter and one number.")
        return value


class LoginRequest(BaseModel):
    identifier: str = Field(
        min_length=3, max_length=255, description="Email address or username."
    )
    password: str = Field(min_length=1, max_length=128, repr=False)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Seconds until the token expires.")
