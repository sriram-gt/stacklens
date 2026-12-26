"""Migration, candidate-set equivalence and snapshot lifecycle for optional source FTS."""

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from stacklens import queries, search_fts
from stacklens import store as s
from stacklens.api import create_app


def _record(repo, path, text):
    return {"repo": repo, "path": path, "text": text, "language": "Text"}


def _require_index(conn):
    if not search_fts.enabled(conn):
        pytest.skip("requires SQLite FTS5 with the trigram tokenizer")


def test_upgrade_from_initial_backfills_existing_data(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path))
    engine = sa.create_engine(sa.URL.create("sqlite", database=str(tmp_path / "index.sqlite")))
    with engine.begin() as c:
        cfg = Config()
        cfg.set_main_option("script_location", str(Path(s.__file__).with_name("migrations")))
        cfg.attributes["connection"] = c
        command.upgrade(cfg, "initial")
        c.execute(s.files.insert(), [_record("r", "old.txt", "before migration")])
    engine.dispose()
    assert queries.search("r", "MIGRATION", content=True)[0]["path"] == "old.txt"
    with s.db().connect() as c:
        _require_index(c)
        assert (
            c.exec_driver_sql(
                """SELECT count(*) FROM file_search_fts WHERE file_search_fts MATCH '"mig"'"""
            ).scalar_one()
            == 1
        )
        assert c.exec_driver_sql("SELECT count(*) FROM file_search_keys").scalar_one() == 1


def test_accelerated_and_portable_queries_agree(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path))
    corpus = 'ABC ñé\n100_%/"quoted" OR NOT (xyz*) \n tabs\twork AND end """'
    with s.db().begin() as c:
        _require_index(c)
        c.execute(
            s.files.insert(),
            [
                _record("r", "a.txt", corpus),
                _record("r", "b.txt", "a\n" + corpus),
                _record("r", "c.txt", '"quo AAA oted" x\n y'),
                _record("other", "outside.txt", corpus),
            ],
        )
    terms = [
        "a",
        "xy",
        "ABC",
        "NOT",
        '"""',
        "abc ñé",
        "(xyz*)",
        "100_%/",
        '"quoted"',
        " OR ",
        "s\two",
        "é\n1",
        "ABC\x00xyz",
        "absent",
        " AND ",
        'first:" OR *',
        '"""abc""',
        '%/"',
        "x*)",
        "\n10",
        "%%_",
        "_%/",
        "100",
        "o\x1bQ",
    ]

    def all_pages():
        return {
            (q, n): queries.search("r", q, content=True, language="Text", limit=1, offset=n)
            for q in terms
            for n in range(3)
        }

    indexed = all_pages()
    assert indexed["100_%/", 0][0]["path"] == "a.txt"
    assert indexed["100_%/", 1][0]["path"] == "b.txt"
    assert indexed["100_%/", 2] == []
    with monkeypatch.context() as m:
        m.setattr(search_fts, "_has_trigram", lambda c: False)
        with s.db().begin() as c:
            search_fts.configure(c)
            assert not search_fts.enabled(c)
            c.execute(s.files.insert(), [_record("r", "tiny", "x")])
        assert all_pages() == indexed
    with s.db().begin() as c:
        c.execute(s.files.update().where(s.files.c.path == "tiny").values(text="replacement"))
        search_fts.configure(c)
        assert search_fts.enabled(c)
    assert queries.search("r", "placement", content=True)[0]["path"] == "tiny"


def test_index_tracks_row_identity_transactions_and_vacuum(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path))
    db = s.db()
    with db.begin() as c:
        _require_index(c)
        c.execute(
            s.files.insert(),
            [
                _record("a", "a.txt", "unique alpha"),
                _record("b", "b.txt", "unique beta"),
            ],
        )
        c.execute(s.files.delete().where(s.files.c.repo == "a"))
    with db.connect() as c:
        c.exec_driver_sql("VACUUM")
    assert queries.search("b", "unique beta", content=True)[0]["path"] == "b.txt"
    with pytest.raises(ValueError), db.begin() as c:
        c.execute(s.files.update().where(s.files.c.repo == "b").values(text="unpublished"))
        raise ValueError("analysis failed before publication")
    assert queries.search("b", "beta", content=True)
    assert not queries.search("b", "unpublished", content=True)
    with db.begin() as c:
        c.execute(s.files.update().where(s.files.c.repo == "b").values(path="c.txt", text="ok"))
        assert c.exec_driver_sql("SELECT COUNT(*) FROM file_search_keys").scalar_one() == 0
        c.execute(s.files.update().where(s.files.c.repo == "b").values(text="renamed"))
    assert queries.search("b", "renamed", content=True)[0]["path"] == "c.txt"
    assert not queries.search("b", "unique beta", content=True)
    with db.begin() as c:
        c.execute(s.files.delete().where(s.files.c.repo == "b"))
        assert c.exec_driver_sql("SELECT COUNT(*) FROM file_search_keys").scalar_one() == 0
        assert (
            c.exec_driver_sql(
                """SELECT count(*) FROM file_search_fts WHERE file_search_fts MATCH '"ren"'"""
            ).scalar_one()
            == 0
        )


@pytest.mark.parametrize("use_fts", [True, False])
def test_content_api(tmp_path, monkeypatch, use_fts):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "private"))
    if not use_fts:
        monkeypatch.setenv("STACKLENS_FTS", "0")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "visible.txt").write_text("line 1\nquery 100%_ END")
    rid = s.register(repo)["id"]
    s.analyze(rid, s.queue(rid))
    token = "x" * 32
    url = f"/api/v1/repos/{rid}/search"
    with TestClient(create_app(token, [repo]), base_url="http://127.0.0.1:7331") as client:
        response = client.get(
            url, params={"q": "100%_ END", "content": True}, headers={"Authorization": "Bearer " + token}
        )
        assert response.status_code == 200
        assert [(r["path"], r["line"]) for r in response.json()] == [("visible.txt", 2)]
    with s.db().connect() as c:
        if use_fts:
            _require_index(c)
            return
        assert not search_fts.enabled(c)
        assert (
            c.exec_driver_sql(
                "SELECT count(*) FROM sqlite_master WHERE name='file_search_fts'"
            ).scalar_one()
            == 0
        )


def test_interrupted_schema_setup_can_retry(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path))

    def fail(_conn):
        raise RuntimeError("interrupted during search backfill")

    with monkeypatch.context() as m:
        m.setattr(s, "configure_search", fail)
        with pytest.raises(RuntimeError, match="interrupted"):
            s.db()
    # No partially applied tables/version may prevent the next startup.
    with s.db().begin() as c:
        c.execute(s.files.insert(), [_record("r", "one.txt", "fresh search")])
    assert queries.search("r", "fresh", content=True)[0]["path"] == "one.txt"
