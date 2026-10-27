from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.auth.passwords import MIN_PASSWORD_LENGTH

NewPassword = Annotated[str, Field(min_length=MIN_PASSWORD_LENGTH, max_length=200)]
Username = Annotated[str, Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9._-]+$")]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=200)


class Me(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    username: str
    recovery_email: str


class ForgotPasswordRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: NewPassword


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: NewPassword


class RecoveryEmailUpdate(BaseModel):
    recovery_email: EmailStr
    current_password: str = Field(min_length=1, max_length=200)


class Message(BaseModel):
    message: str
