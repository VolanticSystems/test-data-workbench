"""Database names and requests chosen to cause harm."""

import json
import sqlite3
import time
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from test_data_workbench.api.analyses import analyses
from test_data_workbench.api.main import app, main as serve
from test_data_workbench.cli.demo import build_demo_database, connection_string_for
from test_data_workbench.cli.main import main

RUN = "__import__('pathlib').Path('PWNED').touch()"
NAMES = [
    f"x': {RUN}, 'y",
    f'x": {RUN}, "y',
    f"x\n{RUN}\n",
    f"x:pass\n{RUN}\nclass y",
    f"p'+str({RUN})+'",
    f'"""\n{RUN}\n"""',
    f"{{{{ {RUN} }}}}",
    "back\\slash\\",
    "../../escaped",
    "..\\..\\escaped",
    "C:/escaped",
    "nul",
    "x[/y][bold]",
    "\x1b]0;title\x07",
    "'; DROP TABLE safe; --",
    'n" || (SELECT group_concat(token) FROM secrets) || "n',
    "`|<script>|`",
    "entities:\n  injected: 1",
]


def quoted(name):
    return '"' + name.replace('"', '""') + '"'


@pytest.fixture
def hostile_db(tmp_path):
    """Every hostile name as a table, a column, and both ends of a foreign key."""
    path = tmp_path / "db" / "hostile.db"
    path.parent.mkdir()
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE secrets (token TEXT)")
    conn.execute("INSERT INTO secrets VALUES ('TOPSECRET')")
    conn.execute("CREATE TABLE safe (id INTEGER PRIMARY KEY)")
    for number, name in enumerate(NAMES):
        n = quoted(name)
        conn.execute(f"CREATE TABLE {n} ({n} INTEGER PRIMARY KEY, v TEXT)")
        conn.execute(f"CREATE TABLE orders_{number} (id INTEGER PRIMARY KEY, {n} INTEGER NOT NULL REFERENCES {n}({n}))")
        conn.execute(f"INSERT INTO {n} VALUES (1, 'a')")
    conn.commit()
    conn.close()
    return connection_string_for(path)


@pytest.fixture
def client():
    analyses.clear()
    with TestClient(app, base_url="http://localhost") as c:
        yield c
    analyses.clear()


@pytest.mark.parametrize("extra", [[], ["--metadata-only"]])
def test_names_never_become_code_or_paths(hostile_db, tmp_path, monkeypatch, capsys, extra):
    work = tmp_path / "work" / "deep"
    work.mkdir(parents=True)
    monkeypatch.chdir(work)
    assert main(["deploy", hostile_db, "--output", "out", *extra]) == 0
    printed = capsys.readouterr().out
    assert " failed" not in printed

    assert not list(tmp_path.rglob("PWNED"))
    assert not list(tmp_path.rglob("escaped*.py")) or all(
        (work / "out") in p.parents for p in tmp_path.rglob("escaped*.py"))
    assert len(list((work / "out" / "generators").glob("*.py"))) == 2 * len(NAMES) + 2

    # Running everything is as harmless as writing it.
    import subprocess
    import sys
    result = subprocess.run([sys.executable, "out/generate.py", "--format", "sql"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert not list(tmp_path.rglob("PWNED"))

    for path in (work / "out").rglob("*.yaml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if "entities" in data:
            assert set(NAMES) <= set(data["entities"])
            assert "injected" not in data["entities"]


def test_names_never_become_sql(hostile_db, capsys):
    import sqlalchemy as sa
    statements = []
    listener = lambda conn, cursor, statement, *rest: statements.append(statement)
    sa.event.listen(sa.engine.Engine, "before_cursor_execute", listener)
    try:
        assert main(["analyze", hostile_db, "--format", "json"]) == 0
    finally:
        sa.event.remove(sa.engine.Engine, "before_cursor_execute", listener)
    printed = capsys.readouterr().out
    json.loads(printed)
    assert "TOPSECRET" not in printed
    # The hostile name appears only as one quoted identifier, with its quotes doubled.
    assert not [s for s in statements if 'n" || (SELECT' in s.replace('n"" || (SELECT', "")]


@pytest.mark.parametrize("output_format", ["table", "summary"])
def test_names_do_not_control_the_terminal(hostile_db, capsys, output_format):
    assert main(["analyze", hostile_db, "--format", output_format]) == 0
    assert "\x1b]0;" not in capsys.readouterr().out


def test_api_sql_moves_the_numbering():
    from test_data_workbench.api.endpoints.generators import _as_sql
    from test_data_workbench.core.models import Column, ConstraintType, Table
    table = Table("it's", [Column("id", "INTEGER", constraints=[ConstraintType.PRIMARY_KEY], identity_always=True)])
    sql = _as_sql(table, [{"id": 1}, {"id": 2}], True, "s")
    assert sql.count("OVERRIDING SYSTEM VALUE") == 2
    assert """setval(pg_get_serial_sequence('"s"."it''s"', 'id'), 2)""" in sql
    assert "setval" not in _as_sql(table, [{"id": 1}], False, None)


def test_api_runs_no_code_from_names(hostile_db, client, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    connection = {"connection": {"connection_string": hostile_db}}
    analysis = client.post("/v4/schema/analyze", json=connection).json()
    files = client.post("/v4/generators/create", json={"analysis_id": analysis["analysis_id"]}).json()["files"]
    assert all(".." not in path and "\\" not in path and path.count("/") <= 2 for path in files)
    for path, code in files.items():
        compile(code, path, "exec")
    assert client.post("/v4/generators/generate", json={}).json()["success"] is True
    assert client.post("/v4/deployment/rapid", json=connection).json()["success"] is True
    assert not list(tmp_path.rglob("PWNED"))


class TestFilesAreNotOverwritten:

    def test_deploy(self, tmp_path, capsys):
        build_demo_database(tmp_path / "shop.db")
        project = tmp_path / "project"
        project.mkdir()
        (project / "README.md").write_text("mine")
        args = ["deploy", connection_string_for(tmp_path / "shop.db"), "--output", str(project)]
        assert main(args) == 1
        assert "README.md" in capsys.readouterr().out
        assert [p.name for p in project.iterdir()] == ["README.md"]
        assert (project / "README.md").read_text() == "mine"
        assert main([*args, "--force"]) == 0

    def test_demo(self, tmp_path):
        (tmp_path / "demo.db").write_text("mine")
        assert main(["demo", "--output", str(tmp_path)]) == 1
        assert (tmp_path / "demo.db").read_text() == "mine"


class TestValidateDoesNotRunCode:

    CODE = ("class XGenerator:\n    def __init__(self): pass\n    def generate(self, n):\n        return [{}]\n"
            "from pathlib import Path\nPath('RAN').touch()\n")

    def test_only_with_run(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        Path("x.py").write_text(self.CODE)
        assert main(["validate", "x.py"]) == 0
        assert not Path("RAN").exists()
        assert main(["validate", "x.py", "--run"]) == 0
        assert Path("RAN").exists()

    def test_run_reports_a_generator_that_fails(self, tmp_path):
        path = tmp_path / "x.py"
        path.write_text("class XGenerator:\n    def __init__(self): pass\n    def generate(self, n): raise KeyError(1)\n")
        assert main(["validate", str(path)]) == 0
        assert main(["validate", str(path), "--run"]) == 1

    def test_accepts_everything_deploy_writes(self, tmp_path):
        path = tmp_path / "db.sqlite"
        with sqlite3.connect(path) as conn:
            conn.execute("CREATE TABLE logs (id INTEGER PRIMARY KEY, removed_at TEXT NOT NULL, exec_id INTEGER)")
        conn.close()
        out = tmp_path / "out"
        assert main(["deploy", connection_string_for(path), "--output", str(out)]) == 0
        assert main(["validate", str(out), "--check-all", "--run", "--strict"]) == 0


class TestPasswords:

    @pytest.mark.parametrize("url", [
        "postgresql://admin:p@ss:Hunter2secret@127.0.0.1/shop",
        "postgresql://admin:Hunter2secret@x@127.0.0.1:1/shop",
        "postgresql://admin:Hunter2secret@127.0.0.1:1/shop",
        "nosuchdb://admin:Hunter2secret@127.0.0.1/shop",
        "postgresql://admin:Hunter2secret@127.0.0.1:port/shop",
    ])
    def test_never_shown(self, url, client, capsys, caplog, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        assert main(["analyze", url]) == 1
        assert main(["deploy", url]) == 1
        shown = capsys.readouterr().out
        for path in ("/v4/schema/analyze", "/v4/deployment/rapid"):
            response = client.post(path, json={"connection": {"connection_string": url}})
            assert response.json()["success"] is False
            shown += response.text
        shown += client.post("/v4/schema/analyze", json={"connection_string": url}).text
        shown += client.post("/v4/schema/analyze", json={"connection": url}).text
        assert "Hunter2" not in shown + caplog.text


    def test_masked_in_driver_messages(self):
        from test_data_workbench.adaptation.schema_analyzer import _describe_error
        url = "postgresql://admin:Hunter2secret@127.0.0.1/x"
        assert _describe_error(RuntimeError("bad Hunter2secret here"), url) == "bad *** here"
        assert _describe_error(RuntimeError("port closed"), "postgresql://u:p@127.0.0.1/x") == "port closed"


def test_files_stay_inside_the_output_directory(tmp_path):
    import asyncio
    from test_data_workbench.adaptation.rapid_deployment import RapidAdapter
    with pytest.raises(ValueError, match="outside"):
        asyncio.run(RapidAdapter._write_files(tmp_path / "out", {"ok.txt": "", "../bad.txt": ""}))
    assert list(tmp_path.iterdir()) == []


class TestApiLimits:

    def test_answers_only_to_local_names(self, client):
        assert client.get("/health").status_code == 200
        assert client.get("/health", headers={"Host": "attacker.example"}).status_code == 400

    def test_answers_over_ipv6(self, client):
        assert client.get("/health", headers={"Host": "[::1]:8000"}).status_code == 200

    def test_web_pages_elsewhere_cannot_send_requests(self, client):
        path = "/v4/schema/analyze/cache"
        assert client.delete(path, headers={"Origin": "https://attacker.example"}).status_code == 403
        assert client.delete(path, headers={"Origin": "http://localhost:3000"}).status_code == 200
        assert client.delete(path, headers={"Origin": "http://localhost"}).status_code == 200

    def test_oversized_bodies_are_refused(self, client):
        assert client.post("/v4/schema/analyze", content=b"x" * 5_000_001).status_code == 413

    def test_misspelled_options_are_refused(self, client):
        response = client.post("/v4/schema/analyze", json={
            "connection": {"connection_string": "sqlite:///x.db"}, "metadata_onyl": True})
        assert response.status_code == 422
        assert "metadata_onyl" in response.text

    @pytest.mark.parametrize("host", ["0.0.0.0", "192.0.2.1", "example.com"])
    def test_will_not_listen_remotely_by_accident(self, host, monkeypatch):
        import uvicorn
        monkeypatch.setattr(uvicorn, "run", lambda *a, **k: pytest.fail("started"))
        with pytest.raises(SystemExit) as error:
            serve(["--host", host])
        assert error.value.code == 2

    @pytest.mark.parametrize("path", [
        "//server/share/x.db", "\\\\server\\share\\x.db", "%2F%2Fserver/share/x.db", "%5C%5Cserver/x.db", "%2F%3F%3F/UNC/server/x.db"])
    def test_refuses_sqlite_over_the_network(self, client, path):
        response = client.post("/v4/schema/analyze", json={"connection": {"connection_string": f"sqlite:///{path}"}})
        assert response.status_code == 422

    def test_sqlite_uri_cannot_create_a_file(self, tmp_path):
        target = tmp_path / "new.db"
        assert main(["analyze", f"sqlite:///file:{target.as_posix()}?mode=rwc&uri=true"]) == 1
        assert not target.exists()

    @pytest.mark.parametrize("kind, content", [
        ("scenario", "a: &a {x: 1}\nb: &b {<<: [*a, *a]}\nentities: {<<: [*b, *b]}"),
        ("scenario", "[" * 3000),
        ("scenario", "entities: {a: " + "9" * 5000 + "}"),
        ("generator", "x = " + "-" * 100_000 + "1"),
        ("generator", "x" + ".a" * 50_000),
        ("generator", "x = 1\0"),
        ("generator", "x = (" + "-\n" * 60_000 + "1)"),
        ("generator", "x = (y" + "\n.a" * 60_000 + ")"),
        ("generator", "(\n" * 20_000),
    ], ids=["aliases", "nesting", "long number", "minus signs", "attributes", "null byte",
            "minus signs on many lines", "attributes on many lines", "brackets on many lines"])
    def test_malformed_content_is_an_answer_not_a_crash(self, client, kind, content):
        started = time.perf_counter()
        response = client.post("/v4/validation/validate-contribution", json={
            "file_path": "x", "content": content, "contribution_type": kind})
        assert response.status_code == 200
        assert response.json()["valid"] is False
        assert time.perf_counter() - started < 10

    def test_wide_tables_count_towards_the_limit(self, client, tmp_path):
        path = tmp_path / "wide.db"
        with sqlite3.connect(path) as conn:
            conn.execute("CREATE TABLE wide (" + ", ".join(f"c{i} TEXT" for i in range(1500)) + ")")
        conn.close()
        client.post("/v4/schema/analyze", json={"connection": {"connection_string": connection_string_for(path)}})
        assert client.post("/v4/generators/generate", json={"entities": {"wide": 1000}}).status_code == 422

    def test_a_slow_database_does_not_block_others(self, client):
        """A server that accepts connections and never answers."""
        import socket
        import threading
        with socket.socket() as silent:
            silent.bind(("127.0.0.1", 0))
            silent.listen()
            url = f"postgresql://u:p@127.0.0.1:{silent.getsockname()[1]}/x"
            results = []
            waiting = threading.Thread(target=lambda: results.append(client.post("/v4/schema/analyze", json={
                "connection": {"connection_string": url, "timeout": 3}}).json()))
            waiting.start()
            time.sleep(0.5)
            started = time.perf_counter()
            assert client.get("/health").status_code == 200
            assert time.perf_counter() - started < 1.5
            waiting.join(timeout=30)
        assert results and results[0]["success"] is False


class TestAnalysesAreNotMixedUp:

    def analyze(self, client, path):
        return client.post("/v4/schema/analyze", json={
            "connection": {"connection_string": connection_string_for(path)}}).json()

    def test_same_name_needs_the_id(self, client, tmp_path):
        ids = []
        for folder, table in (("a", "cats"), ("b", "dogs")):
            path = tmp_path / folder / "shop.db"
            path.parent.mkdir()
            with sqlite3.connect(path) as conn:
                conn.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY)")
            conn.close()
            ids.append(self.analyze(client, path)["analysis_id"])
        response = client.post("/v4/generators/create", json={"database_name": "shop.db"})
        assert response.status_code == 409
        files = client.post("/v4/generators/create", json={"analysis_id": ids[0]}).json()["files"]
        assert "generators/cats.py" in files

    def test_changes_are_seen(self, client, tmp_path):
        path = tmp_path / "x.db"
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE a (id INTEGER PRIMARY KEY)")
        assert self.analyze(client, path)["tables_found"] == 1
        conn.execute("CREATE TABLE b (id INTEGER PRIMARY KEY)")
        conn.close()
        assert self.analyze(client, path)["tables_found"] == 2

    def test_explanations_reach_the_caller(self, client):
        message = client.post("/v4/generators/generate", json={}).json()["message"]
        assert message.startswith("No analysis found")

    def test_deployments_have_their_own_directories(self, client, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        build_demo_database(tmp_path / "d.db")
        body = {"connection": {"connection_string": connection_string_for(tmp_path / "d.db")}}
        results = [client.post("/v4/deployment/rapid", json=body).json() for _ in range(3)]
        assert len({r["output_directory"] for r in results}) == 3
        found = client.get(f"/v4/deployment/rapid/{results[0]['deployment_id']}").json()
        assert found["status"] == "completed"
