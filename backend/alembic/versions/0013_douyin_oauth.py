"""Douyin merchant authorization credentials and single-use OAuth states."""
from alembic import op
import sqlalchemy as sa

revision = "0013_douyin_oauth"
down_revision = "0012_business_analytics"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("connection_credentials",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("tenant_id", sa.Uuid, nullable=False),
        sa.Column("store_id", sa.Uuid, nullable=False),
        sa.Column("connection_id", sa.Uuid, nullable=False),
        sa.Column("access_token_ciphertext", sa.Text, nullable=False),
        sa.Column("refresh_token_ciphertext", sa.Text, nullable=False),
        sa.Column("open_id", sa.String(128)),
        sa.Column("scope", sa.String(512), nullable=False, server_default=""),
        sa.Column("access_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("refresh_expires_at", sa.DateTime(timezone=True)),
        sa.Column("credential_version", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="ACTIVE"),
        sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_refreshed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("row_version", sa.Integer, nullable=False, server_default="1"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"],
            name="fk_connection_credentials_store"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id", "connection_id"],
            ["platform_connections.tenant_id", "platform_connections.store_id", "platform_connections.id"],
            name="fk_connection_credentials_connection"),
        sa.UniqueConstraint("connection_id", name="uq_connection_credentials_connection"),
        sa.CheckConstraint("status IN ('ACTIVE','REVOKED')", name="ck_connection_credentials_status"),
        sa.CheckConstraint("row_version > 0", name="ck_connection_credentials_version"),
        sa.CheckConstraint("length(credential_version) > 0", name="ck_connection_credentials_credential_version"))
    op.create_table("connection_oauth_states",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("tenant_id", sa.Uuid, nullable=False),
        sa.Column("store_id", sa.Uuid, nullable=False),
        sa.Column("connection_id", sa.Uuid, nullable=False),
        sa.Column("state_hash", sa.CHAR(64), nullable=False),
        sa.Column("return_path", sa.String(200), nullable=False, server_default="/connection"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"],
            name="fk_connection_oauth_states_store"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id", "connection_id"],
            ["platform_connections.tenant_id", "platform_connections.store_id", "platform_connections.id"],
            name="fk_connection_oauth_states_connection"),
        sa.UniqueConstraint("state_hash", name="uq_connection_oauth_states_hash"),
        sa.CheckConstraint("state_hash ~ '^[0-9a-f]{64}$'", name="ck_connection_oauth_states_hash"),
        sa.CheckConstraint("expires_at = created_at + interval '10 minutes'", name="ck_connection_oauth_states_expiry"),
        sa.CheckConstraint("return_path = '/connection'", name="ck_connection_oauth_states_return_path"))
    op.create_index("ix_connection_oauth_states_expires", "connection_oauth_states", ["expires_at"])


def downgrade():
    op.drop_index("ix_connection_oauth_states_expires", table_name="connection_oauth_states")
    op.drop_table("connection_oauth_states")
    op.drop_table("connection_credentials")