"""Keep previous chain transaction hashes so retries never lose an in-flight tx."""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0015_acquisition_tx_history"
down_revision = "0014_acquisition_campaigns"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "acquisition_campaigns",
        sa.Column("budget_prev_tx_hashes", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
    )
    op.create_check_constraint(
        "ck_acq_campaigns_budget_prev_hashes",
        "acquisition_campaigns",
        "jsonb_typeof(budget_prev_tx_hashes)='array'",
    )
    op.add_column(
        "acquisition_settlements",
        sa.Column("prev_tx_hashes", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
    )
    op.create_check_constraint(
        "ck_acq_settlements_prev_hashes",
        "acquisition_settlements",
        "jsonb_typeof(prev_tx_hashes)='array'",
    )


def downgrade():
    op.drop_constraint("ck_acq_settlements_prev_hashes", "acquisition_settlements", type_="check")
    op.drop_column("acquisition_settlements", "prev_tx_hashes")
    op.drop_constraint("ck_acq_campaigns_budget_prev_hashes", "acquisition_campaigns", type_="check")
    op.drop_column("acquisition_campaigns", "budget_prev_tx_hashes")