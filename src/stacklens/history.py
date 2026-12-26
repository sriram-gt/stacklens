"""Bounded metadata-only history. No historical source or graph replay."""

import sqlalchemy as sa

RETENTION = 20
PATH_SAMPLE = 20
PATH_CHARS = 512

# Separate metadata: the original Alembic revision creates the live snapshot
# schema from store.schema, and must not create this table on older revisions.
snapshots = sa.Table(
    "snapshot_history",
    sa.MetaData(),
    sa.Column("sequence", sa.Integer, primary_key=True),
    sa.Column("repo", sa.String, nullable=False),
    sa.Column("id", sa.String, nullable=False),
    sa.Column("date", sa.Float, nullable=False),
    sa.Column("revision", sa.String),
    sa.Column("files", sa.Integer, nullable=False),
    sa.Column("nodes", sa.Integer, nullable=False),
    sa.Column("edges", sa.Integer, nullable=False),
    sa.Column("details", sa.JSON, nullable=False),
)


def v1_record(rid, sid, summary):
    """Frozen projection, shared with the v1 backfill. Never retain raw summary JSON."""
    changes: dict[str, dict[str, object] | None] = {}
    for kind in ("added", "modified", "removed", "unstaged"):
        paths = summary.get("changes", {}).get(kind)
        if paths is None:
            changes[kind] = None
        else:
            # Long names are omitted rather than exposed as misleading partial paths.
            sample = [p for p in paths if len(p) <= PATH_CHARS][:PATH_SAMPLE]
            changes[kind] = {"paths": sample, "partial": len(paths) > len(sample)}
    return {
        "repo": rid,
        "id": sid,
        "date": summary["date"],
        "revision": summary.get("revision"),
        **{key: summary[key] for key in ("files", "nodes", "edges")},
        "details": {
            **{k: summary.get(k) for k in ("version", "previous", "reused", "cycles", "unresolved")},
            "changes": changes,
        },
    }


def publish(conn, rid, jid, summary):
    """Caller owns the same write transaction used to publish the current snapshot."""
    conn.execute(snapshots.insert().values(**v1_record(rid, jid, summary)))
    col = snapshots.c
    # Sequence, unlike a clock or Git revision, orders repeated/unchanged runs.
    oldest_kept = (
        sa.select(col.sequence)
        .where(col.repo == rid)
        .order_by(col.sequence.desc())
        .offset(RETENTION - 1)
        .limit(1)
        .scalar_subquery()
    )
    conn.execute(snapshots.delete().where(col.repo == rid, col.sequence < oldest_kept))


def list_snapshots(conn, rid, offset=0, limit=RETENTION):
    col = snapshots.c
    stmt = (
        sa.select(col.id, col.date, col.revision, col.files, col.nodes, col.edges)
        .where(col.repo == rid)
        .order_by(col.sequence.desc())
        # No results exist beyond this bound, even for unrepresentably large offsets.
        .offset(min(offset, RETENTION))
        .limit(limit)
    )
    return [dict(r) for r in conn.execute(stmt).mappings()]


def snapshot(conn, rid, sid):
    col = snapshots.c
    stmt = sa.select(col.id, col.date, col.revision, col.files, col.nodes, col.edges, col.details).where(
        col.repo == rid, col.id == sid
    )
    row = conn.execute(stmt).mappings().one_or_none()
    if row is None:
        raise LookupError("Snapshot not retained")
    result = dict(row)
    result.update(result.pop("details"))
    return result
