"""Strict Pydantic v2 request/response contracts for /api/v1/workspaces (WR-A08 / WR-B05)."""

from datetime import datetime
import re
from typing import Literal
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

WorkspaceRole = Literal["owner", "admin", "analyst", "viewer"]
AssignableWorkspaceRole = Literal["admin", "analyst", "viewer"]

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$")
_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_LOCALE_RE = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")


def _validate_iana_timezone(value: str) -> str:
    tz = value.strip()
    if not tz or len(tz) > 64:
        raise ValueError("Invalid timezone.")
    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise ValueError("Unknown IANA timezone.") from exc
    return tz


class WorkspaceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=3, max_length=64)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    base_currency: str = Field(default="INR", min_length=3, max_length=3)
    timezone: str = Field(default="Asia/Kolkata", min_length=1, max_length=64)
    locale: str = Field(default="en-IN", min_length=2, max_length=16)
    fy_start_month: int = Field(default=4, ge=1, le=12)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, v: str) -> str:
        s = v.strip()
        if not s or len(s) > 120:
            raise ValueError("Workspace name must be 1 to 120 characters.")
        return s

    @field_validator("slug")
    @classmethod
    def _clean_slug(cls, v: str) -> str:
        s = v.strip().lower()
        if not _SLUG_RE.match(s):
            raise ValueError("Slug must be 3-64 lowercase alphanumeric characters or hyphens.")
        return s

    @field_validator("country_code")
    @classmethod
    def _clean_country(cls, v: str) -> str:
        s = v.strip().upper()
        if not _COUNTRY_RE.match(s):
            raise ValueError("Country code must be 2 uppercase ASCII letters.")
        return s

    @field_validator("base_currency")
    @classmethod
    def _clean_currency(cls, v: str) -> str:
        s = v.strip().upper()
        if not _CURRENCY_RE.match(s):
            raise ValueError("Base currency must be 3 uppercase ASCII letters.")
        return s

    @field_validator("timezone")
    @classmethod
    def _clean_tz(cls, v: str) -> str:
        return _validate_iana_timezone(v)

    @field_validator("locale")
    @classmethod
    def _clean_locale(cls, v: str) -> str:
        s = v.strip()
        if not _LOCALE_RE.match(s) or len(s) > 16:
            raise ValueError("Invalid locale format.")
        return s


class WorkspaceUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    locale: str | None = Field(default=None, min_length=2, max_length=16)
    fy_start_month: int | None = Field(default=None, ge=1, le=12)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        if not s or len(s) > 120:
            raise ValueError("Workspace name must be 1 to 120 characters.")
        return s

    @field_validator("timezone")
    @classmethod
    def _clean_tz(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _validate_iana_timezone(v)

    @field_validator("locale")
    @classmethod
    def _clean_locale(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        if not _LOCALE_RE.match(s) or len(s) > 16:
            raise ValueError("Invalid locale format.")
        return s

    @model_validator(mode="after")
    def _at_least_one_field(self) -> "WorkspaceUpdateRequest":
        if all(
            getattr(self, field) is None
            for field in ("name", "timezone", "locale", "fy_start_month")
        ):
            raise ValueError("At least one updatable field must be provided.")
        return self


class WorkspaceArchiveRequest(BaseModel):
    """WR-B05: Archival requires explicit confirm=true."""

    model_config = ConfigDict(extra="forbid")

    confirm: Literal[True]


class MemberAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    role: AssignableWorkspaceRole

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, v: str) -> str:
        s = v.strip().lower()
        if not s or len(s) > 320 or not _EMAIL_RE.match(s):
            raise ValueError("Invalid email address.")
        return s


class MemberRoleUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: AssignableWorkspaceRole


class OwnershipTransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_member_id: uuid.UUID


class WorkspaceResponse(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    country_code: str
    base_currency: str
    timezone: str
    locale: str
    fy_start_month: int
    status: str
    my_role: WorkspaceRole
    created_at: datetime
    updated_at: datetime


class WorkspaceListResponse(BaseModel):
    items: list[WorkspaceResponse]
    next_offset: int | None


class WorkspaceArchiveResponse(BaseModel):
    id: uuid.UUID
    status: Literal["archived"]
    archived_at: datetime


class MemberResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    role: WorkspaceRole
    status: str
    display_name: str | None
    email: str | None = None
    joined_at: datetime
    updated_at: datetime


class MemberListResponse(BaseModel):
    items: list[MemberResponse]
    total: int


class MemberRevokeResponse(BaseModel):
    id: uuid.UUID
    status: Literal["revoked"]


class OwnershipTransferResponse(BaseModel):
    workspace_id: uuid.UUID
    new_owner_member_id: uuid.UUID
    previous_owner_member_id: uuid.UUID
    previous_owner_role: Literal["admin"]
