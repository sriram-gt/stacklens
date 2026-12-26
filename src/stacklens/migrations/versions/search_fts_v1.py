"""Reserve durable document IDs for optional FTS5 content search."""

from alembic import op

revision = "search_fts_v1"
down_revision = "initial"


def upgrade():
    # files has a composite primary key; its implicit rowid can change on VACUUM.
    # The optional index uses these stable IDs and never duplicates source text.
    op.execute("""
        CREATE TABLE file_search_keys (
            docid INTEGER PRIMARY KEY, repo TEXT NOT NULL, path TEXT NOT NULL,
            UNIQUE (repo, path)
        )
    """)


def downgrade():
    raise RuntimeError("Index downgrade is unsupported. Use a fresh private workspace.")
