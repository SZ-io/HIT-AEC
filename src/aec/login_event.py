"""The one definition of a login, shared by the generator, notebook, detection service and dashboard.

See LOGIN_FORMAT.md for the meaning of each field.
"""

from datetime import datetime
from ipaddress import IPv4Address, IPv6Address
from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

# Text that is not empty. Spaces at the start and end are removed.
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class StrictRecord(BaseModel):
    # extra="forbid": unexpected fields are rejected.
    # strict=True: wrong types are rejected, not converted ("3" is not 3).
    # frozen=True: a record can't be changed after it is created.
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class LoginEvent(StrictRecord):
    """Raw data of one successful login. It must never contain labels or calculated features."""

    login_id: UUID
    user_id: Text
    # A time without a time zone is rejected. strict=False lets pydantic read the time from text
    # after check_timestamp_format has run.
    timestamp: Annotated[AwareDatetime, Field(strict=False)]
    city: Text
    country: Annotated[str, Field(pattern=r"^[A-Z]{2}$")]
    device: Text
    browser: Text
    isp: Text
    ip_address: IPv4Address | IPv6Address
    failed_attempts: Annotated[int, Field(ge=0)]

    @field_validator("timestamp", mode="before")
    @classmethod
    def check_timestamp_format(cls, value):
        # Without this check, pydantic reads numbers like "1778567400" as seconds since 1970, in UTC.
        if isinstance(value, datetime) or (isinstance(value, str) and "T" in value):
            return value
        raise ValueError("timestamp must look like 2026-05-12T09:30:00+03:00")


class LoginLabel(StrictRecord):
    """The true answer for one login. Stored separately and never sent to the detection service."""

    login_id: UUID
    is_attack: bool
    attack_type: Text | None  # None for a normal login
    scenario: Text

    @model_validator(mode="after")
    def check_attack_type(self):
        if self.is_attack and self.attack_type is None:
            raise ValueError("an attack must have an attack_type")
        if not self.is_attack and self.attack_type is not None:
            raise ValueError("a normal login must not have an attack_type")
        return self
