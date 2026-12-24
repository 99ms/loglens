"""Track alert evidence and its associated incident."""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE alerts ADD COLUMN evidence_at timestamptz")
    op.execute(
        "ALTER TABLE alerts ADD COLUMN incident_id uuid REFERENCES incidents ON DELETE SET NULL"
    )


def downgrade():
    op.execute("ALTER TABLE alerts DROP COLUMN incident_id, DROP COLUMN evidence_at")
