"""Pydantic request/response DTOs for the acquisition module (no float money anywhere)."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

Channel = Literal["QR", "PROMOTER"]
UnitsString = Annotated[str, StringConstraints(pattern=r"^(0|[1-9][0-9]{0,77})$")]
WalletAddress = Annotated[str, StringConstraints(pattern=r"^0x[0-9a-fA-F]{40}$")]
TxHash = Annotated[str, StringConstraints(pattern=r"^0x[0-9a-fA-F]{64}$")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


def _require_tz(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("时间必须带时区，例如 2026-12-19T00:00:00+08:00")
    return value.astimezone(UTC)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

class ServiceItem(StrictModel):
    service_id: Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)] | None = None
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    price_fen: int | None = Field(default=None, ge=0, le=10_000_000)
    rules: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    confirmed: bool = True


class ProfileInput(StrictModel):
    industry: Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)] = ""
    store_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    region: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    services: list[ServiceItem] = Field(default_factory=list, max_length=30)
    brand_tone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""
    target_audience: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""
    constraints: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]] = Field(default_factory=list, max_length=20)


# ---------------------------------------------------------------------------
# AI draft generation
# ---------------------------------------------------------------------------

class GenerateInput(StrictModel):
    goal: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    service_id: Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)] | None = None
    offer_hint: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    marketing_budget_fen: int | None = Field(default=None, ge=0, le=1_000_000_000)
    starts_at: datetime
    expires_at: datetime
    channels: list[Channel] = Field(min_length=1, max_length=4)

    @field_validator("starts_at", "expires_at")
    @classmethod
    def _tz(cls, value: datetime) -> datetime:
        return _require_tz(value)

    @model_validator(mode="after")
    def _window(self) -> GenerateInput:
        if self.expires_at <= self.starts_at:
            raise ValueError("结束时间必须晚于开始时间")
        return self


class AIDraft(StrictModel):
    """Structured planner output. The model never sets on-chain reward amounts."""

    model_config = ConfigDict(extra="ignore")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    goal: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    audience: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    offer_text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    offer_conditions: list[Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]] = Field(default_factory=list, max_length=10)
    start_at: str | None = Field(default=None, max_length=40)
    end_at: str | None = Field(default=None, max_length=40)
    channel_copies: dict[str, str] = Field(default_factory=dict)
    execution_steps: list[Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]] = Field(default_factory=list, max_length=12)
    success_metrics: list[Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]] = Field(default_factory=list, max_length=12)
    assumptions: list[Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]] = Field(default_factory=list, max_length=12)
    risks: list[Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]] = Field(default_factory=list, max_length=12)

    @field_validator("channel_copies")
    @classmethod
    def _copies(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > 8:
            raise ValueError("channel_copies 最多 8 个渠道")
        cleaned: dict[str, str] = {}
        for key, copy in value.items():
            if not isinstance(key, str) or not isinstance(copy, str):
                raise ValueError("channel_copies 必须是字符串映射")  # noqa: TRY004
            key, copy = key.strip(), copy.strip()
            if not key or len(key) > 30 or len(copy) > 600:
                raise ValueError("channel_copies 字段过长或为空")
            cleaned[key] = copy
        return cleaned


# ---------------------------------------------------------------------------
# Campaigns
# ---------------------------------------------------------------------------

class OfferInput(StrictModel):
    offer_text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    offer_conditions: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]] = Field(default_factory=list, max_length=10)


class CampaignDraftInput(StrictModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    goal: LongText = ""
    audience: LongText = ""
    offer: OfferInput
    content: dict[str, Any] = Field(default_factory=dict)
    channels: list[Channel] = Field(min_length=1, max_length=4)
    marketing_budget_fen: int | None = Field(default=None, ge=0, le=1_000_000_000)
    reward_per_conversion_units: UnitsString = "0"
    max_conversions: int = Field(ge=1, le=1_000_000)
    starts_at: datetime
    expires_at: datetime

    @field_validator("starts_at", "expires_at")
    @classmethod
    def _tz(cls, value: datetime) -> datetime:
        return _require_tz(value)

    @model_validator(mode="after")
    def _window(self) -> CampaignDraftInput:
        if self.expires_at <= self.starts_at:
            raise ValueError("结束时间必须晚于开始时间")
        return self


class CampaignUpdateInput(CampaignDraftInput):
    expected_version: int = Field(ge=1)


class ApproveInput(StrictModel):
    expected_version: int | None = Field(default=None, ge=1)


class LinkInput(StrictModel):
    channel_label: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] = ""
    promoter_address: WalletAddress | None = None
    expires_at: datetime | None = None

    @field_validator("expires_at")
    @classmethod
    def _tz(cls, value: datetime | None) -> datetime | None:
        return _require_tz(value) if value is not None else None


class RejectInput(StrictModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


# ---------------------------------------------------------------------------
# Chain interactions
# ---------------------------------------------------------------------------

class ChainPrepareInput(StrictModel):
    wallet_address: WalletAddress


class TxSubmitInput(StrictModel):
    tx_hash: TxHash


# ---------------------------------------------------------------------------
# Public (anonymous) interactions
# ---------------------------------------------------------------------------

class PublicEventInput(StrictModel):
    type: Literal["VIEW", "CLAIM"]
    ref: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None