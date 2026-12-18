"""Acquisition agent + ME Network reward settlement tables.

Every business row is scoped by (tenant_id, store_id). Existing core models stay frozen
in ``app/domain_models/schema.py``; these tables are owned by the acquisition module and
mirrored 1:1 by Alembic revision ``0014_acquisition_campaigns``.
"""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base

CAMPAIGN_STATUSES = ("DRAFT", "APPROVED", "ACTIVE", "ENDED", "CANCELLED")
CONVERSION_STATUSES = ("PENDING", "CONFIRMED", "REJECTED", "SETTLEMENT_PENDING", "SETTLED", "FAILED", "UNKNOWN")
BUDGET_TX_STATUSES = ("NONE", "PENDING", "CONFIRMED", "FAILED", "UNKNOWN")
SETTLEMENT_STATUSES = ("PREPARED", "PENDING", "SETTLED", "FAILED", "UNKNOWN")
LINK_STATUSES = ("ACTIVE", "REVOKED")
PROFILE_SOURCE_STATUSES = ("MERCHANT_INPUT", "PLATFORM_SYNC", "DEMO")
HEX42 = "^0x[0-9a-f]{40}$"
HEX64 = "^[0-9a-f]{64}$"
ZERO = Decimal(0)


def utcnow() -> datetime:
    return datetime.now(UTC)


class Scoped:
    id: Mapped[object] = mapped_column(sa.Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    store_id: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False,
                                                 default=utcnow, server_default=sa.func.now())


class AcquisitionProfile(Scoped, Base):
    __tablename__ = "acquisition_profiles"
    industry: Mapped[str] = mapped_column(sa.String(64), nullable=False, default="", server_default="")
    store_name: Mapped[str] = mapped_column(sa.String(120), nullable=False, default="", server_default="")
    region: Mapped[str] = mapped_column(sa.String(120), nullable=False, default="", server_default="")
    services_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=sa.text("'[]'::jsonb"))
    brand_tone: Mapped[str] = mapped_column(sa.Text, nullable=False, default="", server_default="")
    target_audience: Mapped[str] = mapped_column(sa.Text, nullable=False, default="", server_default="")
    constraints_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=sa.text("'[]'::jsonb"))
    source_status: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="MERCHANT_INPUT", server_default="MERCHANT_INPUT")
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False, default=utcnow,
                                                 onupdate=utcnow, server_default=sa.func.now())
    __table_args__ = (
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"], name="fk_acq_profiles_store"),
        sa.UniqueConstraint("tenant_id", "store_id", name="uq_acq_profiles_store"),
        sa.CheckConstraint("source_status IN ('MERCHANT_INPUT','PLATFORM_SYNC','DEMO')", name="ck_acq_profiles_source_status"),
        sa.CheckConstraint("jsonb_typeof(services_json)='array' AND jsonb_typeof(constraints_json)='array'", name="ck_acq_profiles_json"),
        sa.Index("ix_acq_profiles_tenant_store", "tenant_id", "store_id"),
    )


class AcquisitionCampaign(Scoped, Base):
    __tablename__ = "acquisition_campaigns"
    campaign_key: Mapped[bytes] = mapped_column(sa.LargeBinary(32), nullable=False)
    status: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="DRAFT", server_default="DRAFT")
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=1, server_default="1")
    title: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    goal: Mapped[str] = mapped_column(sa.Text, nullable=False, default="", server_default="")
    audience: Mapped[str] = mapped_column(sa.Text, nullable=False, default="", server_default="")
    offer_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=sa.text("'{}'::jsonb"))
    channels_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=sa.text("'[]'::jsonb"))
    content_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=sa.text("'{}'::jsonb"))
    public_token_hash: Mapped[bytes | None] = mapped_column(sa.LargeBinary(32), nullable=True)
    budget_chain_units: Mapped[Decimal] = mapped_column(sa.Numeric(78, 0), nullable=False, default=ZERO, server_default="0")
    marketing_budget_fen: Mapped[int | None] = mapped_column(sa.BigInteger, nullable=True)
    reward_per_conversion_units: Mapped[Decimal] = mapped_column(sa.Numeric(78, 0), nullable=False, default=ZERO, server_default="0")
    max_conversions: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0, server_default="0")
    starts_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    approved_version: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    approved_by: Mapped[object | None] = mapped_column(sa.Uuid, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    approved_content_hash: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    wallet_address: Mapped[str | None] = mapped_column(sa.String(42), nullable=True)
    chain_id: Mapped[int | None] = mapped_column(sa.BigInteger, nullable=True)
    contract_address: Mapped[str | None] = mapped_column(sa.String(42), nullable=True)
    budget_tx_hash: Mapped[str | None] = mapped_column(sa.String(66), nullable=True)
    budget_prev_tx_hashes: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=sa.text("'[]'::jsonb"))
    budget_tx_status: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="NONE", server_default="NONE")
    budget_tx_submitted_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    budget_tx_error_code: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    budget_confirmed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False, default=utcnow,
                                                 onupdate=utcnow, server_default=sa.func.now())
    __table_args__ = (
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"], name="fk_acq_campaigns_store"),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], name="fk_acq_campaigns_approved_by"),
        sa.UniqueConstraint("tenant_id", "store_id", "id", name="uq_acq_campaigns_scope"),
        sa.UniqueConstraint("campaign_key", name="uq_acq_campaigns_key"),
        sa.UniqueConstraint("public_token_hash", name="uq_acq_campaigns_public_token"),
        sa.CheckConstraint("status IN ('DRAFT','APPROVED','ACTIVE','ENDED','CANCELLED')", name="ck_acq_campaigns_status"),
        sa.CheckConstraint("version > 0 AND max_conversions >= 0", name="ck_acq_campaigns_counts"),
        sa.CheckConstraint("budget_chain_units >= 0 AND reward_per_conversion_units >= 0", name="ck_acq_campaigns_amounts"),
        sa.CheckConstraint("marketing_budget_fen IS NULL OR marketing_budget_fen >= 0", name="ck_acq_campaigns_marketing_budget"),
        sa.CheckConstraint("expires_at > starts_at", name="ck_acq_campaigns_window"),
        sa.CheckConstraint("octet_length(campaign_key) = 32", name="ck_acq_campaigns_key_len"),
        sa.CheckConstraint("public_token_hash IS NULL OR octet_length(public_token_hash) = 32", name="ck_acq_campaigns_token_len"),
        sa.CheckConstraint("budget_tx_status IN ('NONE','PENDING','CONFIRMED','FAILED','UNKNOWN')", name="ck_acq_campaigns_budget_tx_status"),
        sa.CheckConstraint("wallet_address IS NULL OR wallet_address ~ '^0x[0-9a-f]{40}$'", name="ck_acq_campaigns_wallet"),
        sa.CheckConstraint("contract_address IS NULL OR contract_address ~ '^0x[0-9a-f]{40}$'", name="ck_acq_campaigns_contract"),
        sa.CheckConstraint("budget_tx_hash IS NULL OR budget_tx_hash ~ '^0x[0-9a-f]{64}$'", name="ck_acq_campaigns_tx_hash"),
        sa.CheckConstraint("jsonb_typeof(offer_json)='object' AND jsonb_typeof(content_json)='object' AND jsonb_typeof(channels_json)='array'",
                           name="ck_acq_campaigns_json"),
        sa.CheckConstraint("jsonb_typeof(budget_prev_tx_hashes)='array'", name="ck_acq_campaigns_budget_prev_hashes"),
        sa.Index("ix_acq_campaigns_store_status", "tenant_id", "store_id", "status"),
        sa.Index("ix_acq_campaigns_budget_tx", "budget_tx_status"),
    )


class AcquisitionCampaignVersion(Scoped, Base):
    __tablename__ = "acquisition_campaign_versions"
    campaign_id: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    snapshot_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=sa.text("'{}'::jsonb"))
    content_hash: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    created_by: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    approved_by: Mapped[object | None] = mapped_column(sa.Uuid, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    __table_args__ = (
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"], name="fk_acq_versions_store"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id", "campaign_id"],
                                ["acquisition_campaigns.tenant_id", "acquisition_campaigns.store_id", "acquisition_campaigns.id"],
                                name="fk_acq_versions_campaign"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_acq_versions_created_by"),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], name="fk_acq_versions_approved_by"),
        sa.UniqueConstraint("campaign_id", "version", name="uq_acq_versions_campaign_version"),
        sa.CheckConstraint("version > 0", name="ck_acq_versions_version"),
        sa.CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_acq_versions_hash"),
        sa.Index("ix_acq_versions_campaign", "tenant_id", "store_id", "campaign_id"),
    )


class AcquisitionReferralLink(Scoped, Base):
    __tablename__ = "acquisition_referral_links"
    campaign_id: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    promoter_address: Mapped[str | None] = mapped_column(sa.String(42), nullable=True)
    channel_label: Mapped[str] = mapped_column(sa.String(60), nullable=False, default="", server_default="")
    referral_code: Mapped[str] = mapped_column(sa.String(32), nullable=False)
    status: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="ACTIVE", server_default="ACTIVE")
    expires_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    __table_args__ = (
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"], name="fk_acq_links_store"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id", "campaign_id"],
                                ["acquisition_campaigns.tenant_id", "acquisition_campaigns.store_id", "acquisition_campaigns.id"],
                                name="fk_acq_links_campaign"),
        sa.UniqueConstraint("tenant_id", "store_id", "id", name="uq_acq_links_scope"),
        sa.UniqueConstraint("campaign_id", "referral_code", name="uq_acq_links_code"),
        sa.CheckConstraint("status IN ('ACTIVE','REVOKED')", name="ck_acq_links_status"),
        sa.CheckConstraint("promoter_address IS NULL OR promoter_address ~ '^0x[0-9a-f]{40}$'", name="ck_acq_links_promoter"),
        sa.CheckConstraint("referral_code ~ '^[A-Za-z0-9_-]{8,32}$'", name="ck_acq_links_code_format"),
        sa.Index("ix_acq_links_campaign", "tenant_id", "store_id", "campaign_id"),
    )


class AcquisitionEvent(Scoped, Base):
    __tablename__ = "acquisition_events"
    campaign_id: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    referral_link_id: Mapped[object | None] = mapped_column(sa.Uuid, nullable=True)
    event_type: Mapped[str] = mapped_column(sa.String(8), nullable=False)
    visitor_hash: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    claim_hash: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    source_type: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="PUBLIC_LINK", server_default="PUBLIC_LINK")
    is_test_data: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True, server_default=sa.true())
    __table_args__ = (
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"], name="fk_acq_events_store"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id", "campaign_id"],
                                ["acquisition_campaigns.tenant_id", "acquisition_campaigns.store_id", "acquisition_campaigns.id"],
                                name="fk_acq_events_campaign"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id", "referral_link_id"],
                                ["acquisition_referral_links.tenant_id", "acquisition_referral_links.store_id", "acquisition_referral_links.id"],
                                name="fk_acq_events_link"),
        sa.CheckConstraint("event_type IN ('VIEW','CLAIM')", name="ck_acq_events_type"),
        sa.CheckConstraint("event_type <> 'CLAIM' OR claim_hash IS NOT NULL", name="ck_acq_events_claim_hash"),
        sa.CheckConstraint("visitor_hash ~ '^[0-9a-f]{64}$' AND (claim_hash IS NULL OR claim_hash ~ '^[0-9a-f]{64}$')",
                           name="ck_acq_events_hashes"),
        sa.CheckConstraint("source_type IN ('PUBLIC_LINK','QR','PROMOTER')", name="ck_acq_events_source"),
        sa.Index("ix_acq_events_campaign_type_created", "campaign_id", "event_type", "created_at"),
        sa.Index("ix_acq_events_created", "created_at"),
    )


class AcquisitionConversion(Scoped, Base):
    __tablename__ = "acquisition_conversions"
    campaign_id: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    referral_link_id: Mapped[object | None] = mapped_column(sa.Uuid, nullable=True)
    claim_hash: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    promoter_address: Mapped[str | None] = mapped_column(sa.String(42), nullable=True)
    status: Mapped[str] = mapped_column(sa.String(20), nullable=False, default="PENDING", server_default="PENDING")
    confirmed_by: Mapped[object | None] = mapped_column(sa.Uuid, nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(sa.String(300), nullable=True)
    reward_units: Mapped[Decimal] = mapped_column(sa.Numeric(78, 0), nullable=False, default=ZERO, server_default="0")
    idempotency_key: Mapped[str | None] = mapped_column(sa.String(200), nullable=True)
    is_test_data: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True, server_default=sa.true())
    conversion_hash: Mapped[bytes | None] = mapped_column(sa.LargeBinary(32), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False, default=utcnow,
                                                 onupdate=utcnow, server_default=sa.func.now())
    __table_args__ = (
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"], name="fk_acq_conversions_store"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id", "campaign_id"],
                                ["acquisition_campaigns.tenant_id", "acquisition_campaigns.store_id", "acquisition_campaigns.id"],
                                name="fk_acq_conversions_campaign"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id", "referral_link_id"],
                                ["acquisition_referral_links.tenant_id", "acquisition_referral_links.store_id", "acquisition_referral_links.id"],
                                name="fk_acq_conversions_link"),
        sa.ForeignKeyConstraint(["confirmed_by"], ["users.id"], name="fk_acq_conversions_confirmed_by"),
        sa.UniqueConstraint("tenant_id", "store_id", "id", name="uq_acq_conversions_scope"),
        sa.UniqueConstraint("campaign_id", "claim_hash", name="uq_acq_conversions_claim"),
        sa.CheckConstraint("status IN ('PENDING','CONFIRMED','REJECTED','SETTLEMENT_PENDING','SETTLED','FAILED','UNKNOWN')",
                           name="ck_acq_conversions_status"),
        sa.CheckConstraint("claim_hash ~ '^[0-9a-f]{64}$'", name="ck_acq_conversions_claim_hash"),
        sa.CheckConstraint("reward_units >= 0", name="ck_acq_conversions_reward"),
        sa.CheckConstraint("promoter_address IS NULL OR promoter_address ~ '^0x[0-9a-f]{40}$'", name="ck_acq_conversions_promoter"),
        sa.CheckConstraint("conversion_hash IS NULL OR octet_length(conversion_hash) = 32", name="ck_acq_conversions_hash"),
        sa.CheckConstraint("status <> 'REJECTED' OR reject_reason IS NOT NULL", name="ck_acq_conversions_reject_reason"),
        sa.Index("ix_acq_conversions_campaign_status", "tenant_id", "store_id", "campaign_id", "status"),
    )


class AcquisitionSettlement(Scoped, Base):
    __tablename__ = "acquisition_settlements"
    campaign_id: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    conversion_id: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    chain_id: Mapped[int] = mapped_column(sa.BigInteger, nullable=False)
    contract_address: Mapped[str] = mapped_column(sa.String(42), nullable=False)
    wallet_address: Mapped[str] = mapped_column(sa.String(42), nullable=False)
    promoter_address: Mapped[str] = mapped_column(sa.String(42), nullable=False)
    amount_units: Mapped[Decimal] = mapped_column(sa.Numeric(78, 0), nullable=False)
    tx_hash: Mapped[str | None] = mapped_column(sa.String(66), nullable=True)
    prev_tx_hashes: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=sa.text("'[]'::jsonb"))
    tx_status: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="PREPARED", server_default="PREPARED")
    receipt_status: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    block_number: Mapped[int | None] = mapped_column(sa.BigInteger, nullable=True)
    confirmations: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0, server_default="0")
    error_code: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(sa.String(300), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    is_test_data: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True, server_default=sa.true())
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False, default=utcnow,
                                                 onupdate=utcnow, server_default=sa.func.now())
    __table_args__ = (
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"], name="fk_acq_settlements_store"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id", "campaign_id"],
                                ["acquisition_campaigns.tenant_id", "acquisition_campaigns.store_id", "acquisition_campaigns.id"],
                                name="fk_acq_settlements_campaign"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id", "conversion_id"],
                                ["acquisition_conversions.tenant_id", "acquisition_conversions.store_id", "acquisition_conversions.id"],
                                name="fk_acq_settlements_conversion"),
        sa.UniqueConstraint("conversion_id", name="uq_acq_settlements_conversion"),
        sa.UniqueConstraint("chain_id", "tx_hash", name="uq_acq_settlements_chain_tx"),
        sa.CheckConstraint("tx_status IN ('PREPARED','PENDING','SETTLED','FAILED','UNKNOWN')", name="ck_acq_settlements_status"),
        sa.CheckConstraint("amount_units >= 0", name="ck_acq_settlements_amount"),
        sa.CheckConstraint("tx_hash IS NULL OR tx_hash ~ '^0x[0-9a-f]{64}$'", name="ck_acq_settlements_tx_hash"),
        sa.CheckConstraint("jsonb_typeof(prev_tx_hashes)='array'", name="ck_acq_settlements_prev_hashes"),
        sa.CheckConstraint("contract_address ~ '^0x[0-9a-f]{40}$' AND wallet_address ~ '^0x[0-9a-f]{40}$' "
                           "AND promoter_address ~ '^0x[0-9a-f]{40}$'", name="ck_acq_settlements_addresses"),
        sa.Index("ix_acq_settlements_status", "tx_status"),
        sa.Index("ix_acq_settlements_campaign", "tenant_id", "store_id", "campaign_id"),
    )


ACQUISITION_TABLES = (
    AcquisitionProfile.__table__,
    AcquisitionCampaign.__table__,
    AcquisitionCampaignVersion.__table__,
    AcquisitionReferralLink.__table__,
    AcquisitionEvent.__table__,
    AcquisitionConversion.__table__,
    AcquisitionSettlement.__table__,
)


def parse_units(value: object) -> int:
    """Convert a NUMERIC(78,0) cell to int without ever touching float."""
    if value is None:
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, Decimal):
        return int(value)
    return int(str(value))