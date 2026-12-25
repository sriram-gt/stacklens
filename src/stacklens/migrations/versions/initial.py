"""Create the first local snapshot schema."""

from alembic import op

from stacklens.store import schema

revision = "initial"
down_revision = None


def upgrade():
    schema.create_all(op.get_bind())


def downgrade():
    raise RuntimeError("Index downgrade is unsupported. Use a fresh private workspace.")
