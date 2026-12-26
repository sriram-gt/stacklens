"""Retain bounded per-repository analysis metadata, not historical source or graph."""

import sqlalchemy as sa
from alembic import op

from stacklens.history import snapshots, v1_record

revision = "0003_history"
down_revision = "search_fts_v1"


def upgrade():
    conn = op.get_bind()
    # Python sqlite3's legacy transaction mode doesn't begin on DDL. Ensure
    # both the schema and backfill can roll back even on an existing database.
    conn.exec_driver_sql("UPDATE alembic_version SET version_num=version_num WHERE 0")
    op.create_table(
        "snapshot_history",
        sa.Column("sequence", sa.Integer, primary_key=True),
        sa.Column("repo", sa.String, nullable=False),
        sa.Column("id", sa.String, nullable=False),
        sa.Column("date", sa.Float, nullable=False),
        sa.Column("revision", sa.String),
        sa.Column("files", sa.Integer, nullable=False),
        sa.Column("nodes", sa.Integer, nullable=False),
        sa.Column("edges", sa.Integer, nullable=False),
        sa.Column("details", sa.JSON, nullable=False),
        sa.UniqueConstraint("repo", "id"),
    )
    op.create_index("ix_snapshot_history_repo_seq", "snapshot_history", ["repo", "sequence"])
    # SQLite foreign keys are connection-local and not enabled by the baseline.
    op.execute(
        "CREATE TRIGGER snapshot_history_delete AFTER DELETE ON repositories "
        "BEGIN DELETE FROM snapshot_history WHERE repo=OLD.id; END"
    )
    repos = sa.table("repositories", sa.column("id", sa.String), sa.column("summary", sa.JSON))
    for rid, summary in conn.execute(sa.select(repos.c.id, repos.c.summary)):
        if summary:
            # Only the most recent live snapshot is recoverable from an older
            # installation. Never invent history from partial or failed job records.
            conn.execute(snapshots.insert().values(**v1_record(rid, "baseline-" + rid, summary)))


def downgrade():
    raise RuntimeError("Index downgrade is unsupported. Use a fresh private workspace.")
