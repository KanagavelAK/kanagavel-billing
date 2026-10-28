from typing import Self

from email_validator import EmailNotValidError, validate_email
from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

from app.billing.gstin import validate_gstin
from app.billing.states import STATES, state_name


class PartyIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    address1: str = Field(min_length=1, max_length=80)
    address2: str = Field(default="", max_length=80)
    address3: str = Field(default="", max_length=80)
    state_code: str
    gstin: str = Field(default="", max_length=20)
    contact_name: str = Field(default="", max_length=100)
    email: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=100)
    notes: str = Field(default="", max_length=1000)

    @field_validator("state_code")
    @classmethod
    def _known_state(cls, value: str) -> str:
        if value not in STATES:
            raise ValueError("Choose a state")
        return value

    @field_validator("gstin")
    @classmethod
    def _valid_gstin(cls, value: str) -> str:
        return validate_gstin(value) if value else ""

    @field_validator("email")
    @classmethod
    def _valid_email(cls, value: str) -> str:
        if not value:
            return ""
        try:
            return validate_email(value, check_deliverability=False).normalized
        except EmailNotValidError:
            raise ValueError("Enter a valid email address") from None

    @model_validator(mode="after")
    def _gstin_matches_state(self) -> Self:
        gstin_state = self.gstin[:2]
        if self.gstin and gstin_state != self.state_code:
            raise ValueError(
                f"The GSTIN starts with {gstin_state} ({state_name(gstin_state) or 'unknown'}), "
                f"but the state is {state_name(self.state_code)} ({self.state_code})"
            )
        return self


class PartyOut(PartyIn):
    model_config = ConfigDict(from_attributes=True)

    id: int

    @computed_field
    @property
    def state_name(self) -> str:
        return state_name(self.state_code)
