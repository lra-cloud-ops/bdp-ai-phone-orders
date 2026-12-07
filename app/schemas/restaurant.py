from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class RestaurantCreate(BaseModel):
    restaurant_id: str = Field(
        min_length=1,
        max_length=63,
        pattern=r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$",
    )
    name: Annotated[
        str, StringConstraints(min_length=1, max_length=120, strip_whitespace=True)
    ]
    phone_number: str | None = Field(default=None, min_length=3, max_length=32)
    retell_agent_id: str | None = Field(default=None, min_length=1, max_length=128)
    monthly_order_limit: int | None = Field(default=None, ge=0, le=10_000_000)


class RestaurantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    phone_number: str | None
    retell_agent_id: str | None
    monthly_order_limit: int | None
    is_active: bool


class RestaurantCredentialCreate(BaseModel):
    role: Literal["restaurant_admin", "restaurant_operator"]


class RestaurantCredentialResponse(BaseModel):
    id: str
    restaurant_id: str
    role: str
    is_active: bool


class ProvisionedRestaurant(BaseModel):
    restaurant: RestaurantResponse
    credential_id: str
    role: str
    api_key: str


class ProvisionedCredential(BaseModel):
    credential_id: str
    restaurant_id: str
    role: str
    api_key: str


class PlatformAdminCreate(BaseModel):
    operator_id: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._@-]*$",
    )


class ProvisionedPlatformAdmin(BaseModel):
    operator_id: str
    api_key: str
