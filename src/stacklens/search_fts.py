"""Optional, local trigram candidate index for literal source search.

Only the already-published files table feeds this contentless index. MATCH is
never the final predicate: the normal escaped substring comparison decides.
"""

import os

import sqlalchemy as sa
from sqlalchemy.engine import Connection


def _has_trigram(conn: Connection) -> bool:
    # Compile options vary by distributor; probe the tokenizer we actually use.
    try:
        conn.exec_driver_sql(
            "CREATE VIRTUAL TABLE temp.stacklens_fts_probe USING fts5(t, tokenize='trigram')"
        )
    except sa.exc.OperationalError as exc:
        if str(exc.orig).lower() in {"no such module: fts5", "no such tokenizer: trigram"}:
            return False
        raise
    conn.exec_driver_sql("DROP TABLE temp.stacklens_fts_probe")
    return True


def enabled(conn: Connection) -> bool:
    return bool(
        conn.exec_driver_sql(
            "SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='file_search_insert'"
        ).scalar()
    )


_INSERT = """
    INSERT INTO file_search_keys(repo, path) VALUES (new.repo, new.path);
    INSERT INTO file_search_fts(rowid, text) VALUES (last_insert_rowid(), new.text);
"""
_DELETE = """
    INSERT INTO file_search_fts(file_search_fts, rowid, text)
        SELECT 'delete', docid, old.text FROM file_search_keys
        WHERE repo = old.repo AND path = old.path;
    DELETE FROM file_search_keys WHERE repo = old.repo AND path = old.path;
"""
_TRIGGERS = (
    ("file_search_insert", "AFTER INSERT", "new", _INSERT),
    ("file_search_delete", "BEFORE DELETE", "old", _DELETE),
    ("file_search_update_old", "BEFORE UPDATE OF text, repo, path", "old", _DELETE),
    ("file_search_update_new", "AFTER UPDATE OF text, repo, path", "new", _INSERT),
)


def configure(conn: Connection) -> None:
    """Under the schema lock, reconcile a workspace with this SQLite build."""
    ready = enabled(conn)
    supported = _has_trigram(conn)
    use_index = supported and os.getenv("STACKLENS_FTS", "1") != "0"
    if ready == use_index:
        return
    # SQLite's legacy transaction mode doesn't begin on DDL. A savepoint makes
    # trigger installation and backfill atomic even on an already-current DB.
    with conn.begin_nested():
        if not use_index:
            # A workspace moved to a build without FTS must remain writable.
            for name, *_ in _TRIGGERS:
                conn.exec_driver_sql(f"DROP TRIGGER IF EXISTS {name}")
            conn.exec_driver_sql("DELETE FROM file_search_keys")
            if supported:
                conn.exec_driver_sql("DROP TABLE IF EXISTS file_search_fts")
            return

        conn.exec_driver_sql("DROP TABLE IF EXISTS file_search_fts")
        conn.exec_driver_sql(
            "CREATE VIRTUAL TABLE file_search_fts USING fts5("
            "text, content='', columnsize=0, detail=none, tokenize='trigram')"
        )
        conn.exec_driver_sql("""
            INSERT INTO file_search_keys(repo, path)
            SELECT repo, path FROM files WHERE length(text) >= 3
        """)
        conn.exec_driver_sql("""
            INSERT INTO file_search_fts(rowid, text)
            SELECT k.docid, f.text FROM file_search_keys k
            JOIN files f ON f.repo=k.repo AND f.path=k.path
        """)
        for name, event, row, body in _TRIGGERS:
            conn.exec_driver_sql(f"""
                CREATE TRIGGER {name} {event} ON files
                WHEN length({row}.text) >= 3 BEGIN {body} END
            """)


def candidates(query: str, repo: str):
    """Return a bound subquery of potential paths, or None for scan-only terms."""
    if len(query) < 3 or not query.isascii() or "\x00" in query:
        return None
    # detail=none omits offsets and cannot match long phrases. A few required
    # trigrams bound MATCH work; the authoritative literal filter checks order,
    # adjacency, escaping and duplicates. Quotes always denote FTS literals.
    starts = (0, (len(query) - 3) // 2, len(query) - 3)
    grams = dict.fromkeys(query[i : i + 3] for i in starts)
    expression = " AND ".join('"' + gram.replace('"', '""') + '"' for gram in grams)
    return sa.text("""
        SELECT k.path FROM file_search_fts AS f
        JOIN file_search_keys AS k ON k.docid = f.rowid
        WHERE file_search_fts MATCH :fts_literal AND k.repo = :fts_repo
    """).bindparams(fts_literal=expression, fts_repo=repo)
