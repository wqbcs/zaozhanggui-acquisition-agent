"""Encrypted merchant OAuth credentials and single-use authorization states."""

from datetime import datetime, timezone
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base


def utcnow():
    return datetime.now(timezone.utc)


class ConnectionCredential(Base):
    __tablename__ = "connection_credentials"
    id: Mapped[object] = mapped_column(sa.Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    store_id: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    connection_id: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    access_token_ciphertext: Mapped[str] = mapped_column(sa.Text, nullable=False)
    refresh_token_ciphertext: Mapped[str] = mapped_column(sa.Text, nullable=False)
    open_id: Mapped[str | None] = mapped_column(sa.String(128))
    scope: Mapped[str] = mapped_column(sa.String(512), nullable=False, default="")
    access_expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    refresh_expires_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    credential_version: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    status: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="ACTIVE")
    authorized_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False, default=utcnow)
    last_refreshed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False, default=utcnow, server_default=sa.func.now())
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=sa.func.now())
    row_version: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=1, server_default="1")
    __table_args__ = (
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"], name="fk_connection_credentials_store"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id", "connection_id"],
                                ["platform_connections.tenant_id", "platform_connections.store_id", "platform_connections.id"],
                                name="fk_connection_credentials_connection"),
        sa.UniqueConstraint("connection_id", name="uq_connection_credentials_connection"),
        sa.CheckConstraint("status IN ('ACTIVE','REVOKED')", name="ck_connection_credentials_status"),
        sa.CheckConstraint("row_version > 0", name="ck_connection_credentials_version"),
        sa.CheckConstraint("length(credential_version) > 0", name="ck_connection_credentials_credential_version"),
    )


class ConnectionOAuthState(Base):
    __tablename__ = "connection_oauth_states"
    id: Mapped[object] = mapped_column(sa.Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    store_id: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    connection_id: Mapped[object] = mapped_column(sa.Uuid, nullable=False)
    state_hash: Mapped[str] = mapped_column(sa.CHAR(64), nullable=False)
    return_path: Mapped[str] = mapped_column(sa.String(200), nullable=False, default="/connection")
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False, default=utcnow, server_default=sa.func.now())
    __table_args__ = (
        sa.ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"], name="fk_connection_oauth_states_store"),
        sa.ForeignKeyConstraint(["tenant_id", "store_id", "connection_id"],
                                ["platform_connections.tenant_id", "platform_connections.store_id", "platform_connections.id"],
                                name="fk_connection_oauth_states_connection"),
        sa.UniqueConstraint("state_hash", name="uq_connection_oauth_states_hash"),
        sa.CheckConstraint("state_hash ~ '^[0-9a-f]{64}$'", name="ck_connection_oauth_states_hash"),
        sa.CheckConstraint("expires_at = created_at + interval '10 minutes'", name="ck_connection_oauth_states_expiry"),
        sa.CheckConstraint("return_path = '/connection'", name="ck_connection_oauth_states_return_path"),
        sa.Index("ix_connection_oauth_states_expires", "expires_at"),
    )