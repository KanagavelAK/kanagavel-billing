from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, computed_field

from app.billing.gstin import validate_gstin

Gstin = Annotated[str, AfterValidator(validate_gstin)]


class BusinessProfileIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    address: str = Field(min_length=1, max_length=300)
    email: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=100)
    gstin: Gstin


class BusinessProfileOut(BusinessProfileIn):
    model_config = ConfigDict(from_attributes=True)

    @computed_field
    @property
    def state_code(self) -> str:
        return self.gstin[:2]
