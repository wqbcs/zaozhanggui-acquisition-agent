"""Acquisition agent tables: profiles, campaigns, versions, links, events, conversions, settlements."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0014_acquisition_campaigns"
down_revision = "0013_douyin_oauth"
branch_labels = None
depends_on = None

HEX42 = "^0x[0-9a-f]{40}$"
HEX64 = "^0x[0-9a-f]{64}$"


def upgrade():
    op.create_table(
        "acquisition_profiles",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("tenant_id", sa.Uuid, nullable=False),
        sa.Column("store_id", sa.Uuid, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("industry", sa.String(64), nullable=False, server_default=""),
        sa.Column("store_name", sa.String(120), nullable=False, server_default=""),
        sa.Column("region", sa.String(120), nullable=False, server_default=""),
        sa.Column("services_json", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("brand_tone", sa.Text, nullable=False, server_default=""),
        sa.Column("target_audience", sa.Text, nullable=False, server_default=""),
        sa.Column("constraints_json", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("source_status", sa.String(16), nullable=False, server_default="MERCHANT_INPUT"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"], name="fk_acq_profiles_store"),
        sa.UniqueConstraint("tenant_id", "store_id", name="uq_acq_profiles_store"),
        sa.CheckConstraint("source_status IN ('MERCHANT_INPUT','PLATFORM_SYNC','DEMO')", name="ck_acq_profiles_source_status"),
        sa.CheckConstraint("jsonb_typeof(services_json)='array' AND jsonb_typeof(constraints_json)='array'", name="ck_acq_profiles_json"),
    )
    op.create_index("ix_acq_profiles_tenant_store", "acquisition_profiles", ["tenant_id", "store_id"])

    op.create_table(
        "acquisition_campaigns",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("tenant_id", sa.Uuid, nullable=False),
        sa.Column("store_id", sa.Uuid, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("campaign_key", sa.LargeBinary(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="DRAFT"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("goal", sa.Text, nullable=False, server_default=""),
        sa.Column("audience", sa.Text, nullable=False, server_default=""),
        sa.Column("offer_json", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("channels_json", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("content_json", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("public_token_hash", sa.LargeBinary(32)),
        sa.Column("budget_chain_units", sa.Numeric(78, 0), nullable=False, server_default="0"),
        sa.Column("marketing_budget_fen", sa.BigInteger),
        sa.Column("reward_per_conversion_units", sa.Numeric(78, 0), nullable=False, server_default="0"),
        sa.Column("max_conversions", sa.Integer, nullable=False, server_default="0"),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_version", sa.Integer),
        sa.Column("approved_by", sa.Uuid),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("approved_content_hash", sa.String(64)),
        sa.Column("wallet_address", sa.String(42)),
        sa.Column("chain_id", sa.BigInteger),
        sa.Column("contract_address", sa.String(42)),
        sa.Column("budget_tx_hash", sa.String(66)),
        sa.Column("budget_tx_status", sa.String(16), nullable=False, server_default="NONE"),
        sa.Column("budget_tx_submitted_at", sa.DateTime(timezone=True)),
        sa.Column("budget_tx_error_code", sa.String(64)),
        sa.Column("budget_confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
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
        sa.CheckConstraint(f"wallet_address IS NULL OR wallet_address ~ '{HEX42}'", name="ck_acq_campaigns_wallet"),
        sa.CheckConstraint(f"contract_address IS NULL OR contract_address ~ '{HEX42}'", name="ck_acq_campaigns_contract"),
        sa.CheckConstraint(f"budget_tx_hash IS NULL OR budget_tx_hash ~ '{HEX64}'", name="ck_acq_campaigns_tx_hash"),
        sa.CheckConstraint("jsonb_typeof(offer_json)='object' AND jsonb_typeof(content_json)='object' AND jsonb_typeof(channels_json)='array'",
                           name="ck_acq_campaigns_json"),
    )
    op.create_index("ix_acq_campaigns_store_status", "acquisition_campaigns", ["tenant_id", "store_id", "status"])
    op.create_index("ix_acq_campaigns_budget_tx", "acquisition_campaigns", ["budget_tx_status"])

    op.create_table(
        "acquisition_campaign_versions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("tenant_id", sa.Uuid, nullable=False),
        sa.Column("store_id", sa.Uuid, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("campaign_id", sa.Uuid, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("snapshot_json", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("created_by", sa.Uuid, nullable=False),
        sa.Column("approved_by", sa.Uuid),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"], name="fk_acq_versions_store"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id", "campaign_id"],
                                ["acquisition_campaigns.tenant_id", "acquisition_campaigns.store_id", "acquisition_campaigns.id"],
                                name="fk_acq_versions_campaign"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_acq_versions_created_by"),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], name="fk_acq_versions_approved_by"),
        sa.UniqueConstraint("campaign_id", "version", name="uq_acq_versions_campaign_version"),
        sa.CheckConstraint("version > 0", name="ck_acq_versions_version"),
        sa.CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_acq_versions_hash"),
    )
    op.create_index("ix_acq_versions_campaign", "acquisition_campaign_versions", ["tenant_id", "store_id", "campaign_id"])

    op.create_table(
        "acquisition_referral_links",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("tenant_id", sa.Uuid, nullable=False),
        sa.Column("store_id", sa.Uuid, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("campaign_id", sa.Uuid, nullable=False),
        sa.Column("promoter_address", sa.String(42)),
        sa.Column("channel_label", sa.String(60), nullable=False, server_default=""),
        sa.Column("referral_code", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="ACTIVE"),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"], name="fk_acq_links_store"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id", "campaign_id"],
                                ["acquisition_campaigns.tenant_id", "acquisition_campaigns.store_id", "acquisition_campaigns.id"],
                                name="fk_acq_links_campaign"),
        sa.UniqueConstraint("tenant_id", "store_id", "id", name="uq_acq_links_scope"),
        sa.UniqueConstraint("campaign_id", "referral_code", name="uq_acq_links_code"),
        sa.CheckConstraint("status IN ('ACTIVE','REVOKED')", name="ck_acq_links_status"),
        sa.CheckConstraint(f"promoter_address IS NULL OR promoter_address ~ '{HEX42}'", name="ck_acq_links_promoter"),
        sa.CheckConstraint("referral_code ~ '^[A-Za-z0-9_-]{8,32}$'", name="ck_acq_links_code_format"),
    )
    op.create_index("ix_acq_links_campaign", "acquisition_referral_links", ["tenant_id", "store_id", "campaign_id"])

    op.create_table(
        "acquisition_events",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("tenant_id", sa.Uuid, nullable=False),
        sa.Column("store_id", sa.Uuid, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("campaign_id", sa.Uuid, nullable=False),
        sa.Column("referral_link_id", sa.Uuid),
        sa.Column("event_type", sa.String(8), nullable=False),
        sa.Column("visitor_hash", sa.String(64), nullable=False),
        sa.Column("claim_hash", sa.String(64)),
        sa.Column("source_type", sa.String(16), nullable=False, server_default="PUBLIC_LINK"),
        sa.Column("is_test_data", sa.Boolean, nullable=False, server_default=sa.true()),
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
    )
    op.create_index("ix_acq_events_campaign_type_created", "acquisition_events", ["campaign_id", "event_type", "created_at"])
    op.create_index("ix_acq_events_created", "acquisition_events", ["created_at"])

    op.create_table(
        "acquisition_conversions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("tenant_id", sa.Uuid, nullable=False),
        sa.Column("store_id", sa.Uuid, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("campaign_id", sa.Uuid, nullable=False),
        sa.Column("referral_link_id", sa.Uuid),
        sa.Column("claim_hash", sa.String(64), nullable=False),
        sa.Column("promoter_address", sa.String(42)),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("confirmed_by", sa.Uuid),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("reject_reason", sa.String(300)),
        sa.Column("reward_units", sa.Numeric(78, 0), nullable=False, server_default="0"),
        sa.Column("idempotency_key", sa.String(200)),
        sa.Column("is_test_data", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("conversion_hash", sa.LargeBinary(32)),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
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
        sa.CheckConstraint(f"promoter_address IS NULL OR promoter_address ~ '{HEX42}'", name="ck_acq_conversions_promoter"),
        sa.CheckConstraint("conversion_hash IS NULL OR octet_length(conversion_hash) = 32", name="ck_acq_conversions_hash"),
        sa.CheckConstraint("status <> 'REJECTED' OR reject_reason IS NOT NULL", name="ck_acq_conversions_reject_reason"),
    )
    op.create_index("ix_acq_conversions_campaign_status", "acquisition_conversions",
                    ["tenant_id", "store_id", "campaign_id", "status"])

    op.create_table(
        "acquisition_settlements",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("tenant_id", sa.Uuid, nullable=False),
        sa.Column("store_id", sa.Uuid, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("campaign_id", sa.Uuid, nullable=False),
        sa.Column("conversion_id", sa.Uuid, nullable=False),
        sa.Column("chain_id", sa.BigInteger, nullable=False),
        sa.Column("contract_address", sa.String(42), nullable=False),
        sa.Column("wallet_address", sa.String(42), nullable=False),
        sa.Column("promoter_address", sa.String(42), nullable=False),
        sa.Column("amount_units", sa.Numeric(78, 0), nullable=False),
        sa.Column("tx_hash", sa.String(66)),
        sa.Column("tx_status", sa.String(16), nullable=False, server_default="PREPARED"),
        sa.Column("receipt_status", sa.Integer),
        sa.Column("block_number", sa.BigInteger),
        sa.Column("confirmations", sa.Integer, nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(64)),
        sa.Column("error_detail", sa.String(300)),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("is_test_data", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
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
        sa.CheckConstraint(f"tx_hash IS NULL OR tx_hash ~ '{HEX64}'", name="ck_acq_settlements_tx_hash"),
        sa.CheckConstraint(f"contract_address ~ '{HEX42}' AND wallet_address ~ '{HEX42}' "
                           f"AND promoter_address ~ '{HEX42}'", name="ck_acq_settlements_addresses"),
    )
    op.create_index("ix_acq_settlements_status", "acquisition_settlements", ["tx_status"])
    op.create_index("ix_acq_settlements_campaign", "acquisition_settlements", ["tenant_id", "store_id", "campaign_id"])


def downgrade():
    op.drop_index("ix_acq_settlements_campaign", table_name="acquisition_settlements")
    op.drop_index("ix_acq_settlements_status", table_name="acquisition_settlements")
    op.drop_table("acquisition_settlements")
    op.drop_index("ix_acq_conversions_campaign_status", table_name="acquisition_conversions")
    op.drop_table("acquisition_conversions")
    op.drop_index("ix_acq_events_created", table_name="acquisition_events")
    op.drop_index("ix_acq_events_campaign_type_created", table_name="acquisition_events")
    op.drop_table("acquisition_events")
    op.drop_index("ix_acq_links_campaign", table_name="acquisition_referral_links")
    op.drop_table("acquisition_referral_links")
    op.drop_index("ix_acq_versions_campaign", table_name="acquisition_campaign_versions")
    op.drop_table("acquisition_campaign_versions")
    op.drop_index("ix_acq_campaigns_budget_tx", table_name="acquisition_campaigns")
    op.drop_index("ix_acq_campaigns_store_status", table_name="acquisition_campaigns")
    op.drop_table("acquisition_campaigns")
    op.drop_index("ix_acq_profiles_tenant_store", table_name="acquisition_profiles")
    op.drop_table("acquisition_profiles")