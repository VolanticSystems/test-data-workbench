"""The central promise: generated rows go into the database they were made for.

Each case creates real tables, deploys, runs the generated ``generate.py`` as a
user would, and loads its SQL into the same database with all constraints on.
PostgreSQL cases run when TDW_TEST_POSTGRES_URL is set, as it is in CI.
"""

import os
import re
import sqlite3
import subprocess
import sys
import uuid

import pytest
import sqlalchemy as sa

from test_data_workbench.cli.demo import connection_string_for
from test_data_workbench.cli.main import main

POSTGRES = os.environ.get("TDW_TEST_POSTGRES_URL")

SHAPES = {
    "junction table": """
        CREATE TABLE orders (id INTEGER PRIMARY KEY, placed DATE NOT NULL);
        CREATE TABLE products (id INTEGER PRIMARY KEY, name VARCHAR(30) NOT NULL);
        CREATE TABLE order_products (
            order_id INTEGER NOT NULL REFERENCES orders(id),
            product_id INTEGER NOT NULL REFERENCES products(id),
            quantity SMALLINT NOT NULL, PRIMARY KEY (order_id, product_id));""",
    "key on a users table": """
        CREATE TABLE companies (id INTEGER PRIMARY KEY, name VARCHAR(40) NOT NULL);
        CREATE TABLE users (id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
            email VARCHAR(60) NOT NULL UNIQUE);""",
    "references to the same table": """
        CREATE TABLE employees (id INTEGER PRIMARY KEY, manager_id INTEGER REFERENCES employees(id));
        CREATE TABLE orders (id INTEGER PRIMARY KEY, parent_order_id INTEGER NOT NULL REFERENCES orders(id));""",
    "unusual key names": """
        CREATE TABLE people (id INTEGER PRIMARY KEY, name VARCHAR(50) NOT NULL);
        CREATE TABLE depots (code VARCHAR(8) PRIMARY KEY);
        CREATE TABLE orders (id INTEGER PRIMARY KEY, "personId" INTEGER NOT NULL REFERENCES people(id),
            "depotCode" VARCHAR(8) NOT NULL REFERENCES depots(code));""",
    "key to a unique column": """
        CREATE TABLE accounts (id INTEGER PRIMARY KEY, handle VARCHAR(20) NOT NULL UNIQUE);
        CREATE TABLE posts (id INTEGER PRIMARY KEY, author VARCHAR(20) NOT NULL REFERENCES accounts(handle));""",
    "composite key": """
        CREATE TABLE seats (hall INTEGER NOT NULL, seat INTEGER NOT NULL, PRIMARY KEY (hall, seat));
        CREATE TABLE tickets (id INTEGER PRIMARY KEY, hall INTEGER NOT NULL, seat INTEGER NOT NULL,
            FOREIGN KEY (hall, seat) REFERENCES seats(hall, seat));""",
    "one to one": """
        CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR(20) NOT NULL UNIQUE);
        CREATE TABLE profiles (user_id INTEGER PRIMARY KEY REFERENCES users(id), bio VARCHAR(20) NOT NULL);
        CREATE TABLE settings (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL UNIQUE REFERENCES users(id));""",
    "cycle that a null can break": """
        CREATE TABLE departments (id INTEGER PRIMARY KEY, manager_id INTEGER{later});
        CREATE TABLE employees (id INTEGER PRIMARY KEY, department_id INTEGER NOT NULL REFERENCES departments(id));
        CREATE TABLE badges (id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES employees(id));""",
    "several tenants": """
        CREATE TABLE tenants (id INTEGER PRIMARY KEY);
        CREATE TABLE people (tenant_id INTEGER NOT NULL REFERENCES tenants(id), id INTEGER NOT NULL,
            PRIMARY KEY (tenant_id, id));
        CREATE TABLE projects (tenant_id INTEGER NOT NULL REFERENCES tenants(id), id INTEGER NOT NULL,
            PRIMARY KEY (tenant_id, id));
        CREATE TABLE tasks (id INTEGER NOT NULL, tenant_id INTEGER NOT NULL REFERENCES tenants(id),
            project_id INTEGER NOT NULL, assignee_id INTEGER NOT NULL, reviewer_id INTEGER, parent_id INTEGER,
            PRIMARY KEY (tenant_id, id),
            FOREIGN KEY (tenant_id, project_id) REFERENCES projects(tenant_id, id),
            FOREIGN KEY (tenant_id, assignee_id) REFERENCES people(tenant_id, id),
            FOREIGN KEY (tenant_id, reviewer_id) REFERENCES people(tenant_id, id),
            FOREIGN KEY (tenant_id, parent_id) REFERENCES tasks(tenant_id, id));""",
    "tenants in a cycle": """
        CREATE TABLE tenants (id INTEGER PRIMARY KEY);
        CREATE TABLE teams (tenant_id INTEGER NOT NULL REFERENCES tenants(id), id INTEGER NOT NULL, lead_id INTEGER,
            PRIMARY KEY (tenant_id, id){later2});
        CREATE TABLE members (tenant_id INTEGER NOT NULL REFERENCES tenants(id), id INTEGER NOT NULL,
            team_id INTEGER NOT NULL, PRIMARY KEY (tenant_id, id),
            FOREIGN KEY (tenant_id, team_id) REFERENCES teams(tenant_id, id));
        CREATE TABLE memberships (tenant_id INTEGER NOT NULL, member_id INTEGER NOT NULL, team_id INTEGER NOT NULL,
            PRIMARY KEY (tenant_id, member_id, team_id),
            FOREIGN KEY (tenant_id, member_id) REFERENCES members(tenant_id, id),
            FOREIGN KEY (tenant_id, team_id) REFERENCES teams(tenant_id, id));""",
    "small and unique keys": """
        CREATE TABLE order_statuses (id SMALLINT PRIMARY KEY, code CHAR(1) NOT NULL UNIQUE);
        CREATE TABLE orders (id INTEGER PRIMARY KEY, order_number INTEGER NOT NULL UNIQUE,
            status_id SMALLINT NOT NULL REFERENCES order_statuses(id));
        CREATE TABLE user_flags (flag BOOLEAN PRIMARY KEY);
        CREATE TABLE categories (id INTEGER PRIMARY KEY, category VARCHAR(30) UNIQUE, status VARCHAR(8) UNIQUE,
            country VARCHAR(40) UNIQUE);
        CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(100) NOT NULL, employee_no INTEGER NOT NULL,
            is_active BOOLEAN NOT NULL);
        CREATE UNIQUE INDEX by_mail ON users (lower(email));
        CREATE UNIQUE INDEX by_number ON users (employee_no) WHERE is_active;""",
    "names of Python modules": """
        CREATE TABLE calendar (id INTEGER PRIMARY KEY);
        CREATE TABLE json (id INTEGER PRIMARY KEY);
        CREATE TABLE faker (id INTEGER PRIMARY KEY, random VARCHAR(10) NOT NULL);""",
    "limits": """
        CREATE TABLE things (id INTEGER PRIMARY KEY, a CHAR(1) NOT NULL, b VARCHAR(3) NOT NULL,
            country CHAR(2) NOT NULL, email VARCHAR(12) NOT NULL, phone VARCHAR(8) NOT NULL,
            name VARCHAR(5) NOT NULL, description VARCHAR(10) NOT NULL, price NUMERIC(4,2) NOT NULL,
            share NUMERIC(2,2) NOT NULL, total NUMERIC(5,0) NOT NULL, status VARCHAR(4) NOT NULL);""",
    "names that mislead": """
        CREATE TABLE venues (id INTEGER PRIMARY KEY, capacity INTEGER NOT NULL, email_verified BOOLEAN NOT NULL,
            address_id INTEGER NOT NULL, total_items INTEGER NOT NULL, updated_name SMALLINT NOT NULL);""",
    "awkward names": """
        CREATE TABLE "order-details" (id INTEGER PRIMARY KEY, "unit price" REAL NOT NULL, "driver's no" INTEGER NOT NULL);
        CREATE TABLE "2fa_tokens" (id INTEGER PRIMARY KEY, "2nd" VARCHAR(10) NOT NULL);
        CREATE TABLE "Line Items" (id INTEGER PRIMARY KEY, "a\\b" VARCHAR(10) NOT NULL);
        CREATE TABLE "line_items" (id INTEGER PRIMARY KEY, "class" VARCHAR(10) NOT NULL);
        CREATE TABLE "a/b" (id INTEGER PRIMARY KEY, "naïve" VARCHAR(10) NOT NULL);
        CREATE TABLE "con" (id INTEGER PRIMARY KEY);
        CREATE TABLE "class" (id INTEGER PRIMARY KEY, "from" VARCHAR(10) NOT NULL, "say \"\"hi" VARCHAR(10) NOT NULL);
        CREATE TABLE "日本" (id INTEGER PRIMARY KEY);
        CREATE TABLE "日本語" (id INTEGER PRIMARY KEY);""",
}

SQLITE_ONLY = {
    "sqlite types": """
        CREATE TABLE stuff (id INTEGER PRIMARY KEY, raw BLOB NOT NULL, flag BOOLEAN NOT NULL, d DATE NOT NULL,
            t TIME NOT NULL, moment DATETIME NOT NULL, j JSON NOT NULL, untyped NOT NULL, created_at TEXT NOT NULL);""",
    "reference without a column": """
        CREATE TABLE Users (id INTEGER PRIMARY KEY, email TEXT);
        CREATE TABLE posts (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users);""",
    "names in another case": """
        CREATE TABLE Users (ID INTEGER PRIMARY KEY);
        CREATE TABLE posts (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id));""",
}

POSTGRES_ONLY = {
    "types": """
        CREATE TYPE mood AS ENUM ('it''s ok', 'happy');
        CREATE DOMAIN short AS VARCHAR(4);
        CREATE TABLE all_types (id SERIAL PRIMARY KEY, a REAL NOT NULL, b DOUBLE PRECISION NOT NULL, c TIME NOT NULL,
            d INTERVAL NOT NULL, e JSON NOT NULL, f JSONB NOT NULL, g INET NOT NULL, h CIDR NOT NULL,
            i MACADDR NOT NULL, j MONEY NOT NULL, k INT4RANGE NOT NULL, l BIT(5) NOT NULL, m TEXT[] NOT NULL,
            n INTEGER[] NOT NULL, o mood NOT NULL, p short NOT NULL, q UUID NOT NULL, r BYTEA NOT NULL,
            s XML NOT NULL, t TIMESTAMPTZ NOT NULL, u TSTZRANGE NOT NULL, v DATERANGE NOT NULL,
            w TSVECTOR NOT NULL, x VARBIT(7) NOT NULL, y CHAR(3) NOT NULL, z VARCHAR(4)[] NOT NULL,
            aa TIMETZ NOT NULL, bb NUMERIC NOT NULL, cc BIGINT NOT NULL, dd mood[] NOT NULL, ee POINT NOT NULL);""",
    "columns the database fills in": """
        CREATE TABLE parents (id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY, first VARCHAR(20) NOT NULL,
            shout VARCHAR(20) GENERATED ALWAYS AS (upper(first)) STORED);
        CREATE TABLE children (id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
            parent_id INTEGER NOT NULL REFERENCES parents(id));
        CREATE TABLE accounts (id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            parent_id BIGINT REFERENCES accounts(id), root_id BIGINT NOT NULL REFERENCES accounts(id));
        CREATE TABLE only_id (id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY);
        CREATE TABLE uses_only_id (id INTEGER PRIMARY KEY, ref INTEGER NOT NULL REFERENCES only_id(id));""",
    "unique arrays": """
        CREATE TABLE tagged (id INTEGER PRIMARY KEY, tags TEXT[] NOT NULL UNIQUE);""",
}


def deploy_and_generate(url, work, *extra, scenario="testing"):
    out = work / "out"
    assert main(["deploy", url, "--output", str(out), *extra]) == 0
    result = subprocess.run(
        [sys.executable, str(out / "generate.py"), "--format", "sql", "--seed", "7", "--scenario", scenario],
        capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert result.returncode == 0, result.stderr
    return [path.read_text(encoding="utf-8") for path in sorted((out / "data" / "sql").glob("*.sql"))]


def table_count(ddl):
    return len(re.findall(r"CREATE TABLE", ddl))


@pytest.mark.parametrize("name", [*SHAPES, *SQLITE_ONLY])
def test_sqlite(name, tmp_path, capsys):
    ddl = {**SHAPES, **SQLITE_ONLY}[name]
    path = tmp_path / "db.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript(ddl.replace("{later}", " REFERENCES employees(id)").replace(
        "{later2}", ", FOREIGN KEY (tenant_id, lead_id) REFERENCES members(tenant_id, id)"))
    scripts = deploy_and_generate(connection_string_for(path), tmp_path)
    assert " failed" not in capsys.readouterr().out
    assert len(scripts) == table_count(ddl)
    conn.execute("PRAGMA foreign_keys = ON")
    for script in scripts:
        assert "INSERT" in script
        conn.executescript(script)
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.close()


@pytest.fixture
def postgres():
    """A URL and connection for a new, empty database."""
    if not POSTGRES:
        pytest.skip("TDW_TEST_POSTGRES_URL is not set")
    name = f"tdw_{uuid.uuid4().hex[:12]}"
    admin = sa.create_engine(POSTGRES, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.exec_driver_sql(f"CREATE DATABASE {name}")
    url = sa.engine.make_url(POSTGRES).set(database=name)
    engine = sa.create_engine(url, isolation_level="AUTOCOMMIT")
    connection = engine.raw_connection()
    connection.set_session(autocommit=True)
    # The plain form, as people write it. Which driver it means depends on SQLAlchemy.
    yield url.set(drivername="postgresql").render_as_string(hide_password=False), connection.cursor()
    connection.close()
    engine.dispose()
    with admin.connect() as conn:
        conn.exec_driver_sql(f"DROP DATABASE {name} WITH (FORCE)")
    admin.dispose()


@pytest.mark.parametrize("name", [*SHAPES, *POSTGRES_ONLY])
def test_postgresql(name, postgres, tmp_path, capsys):
    url, cursor = postgres
    ddl = {**SHAPES, **POSTGRES_ONLY}[name]
    cursor.execute(ddl.replace("{later}", "").replace("{later2}", ""))
    if "{later2}" in ddl:
        cursor.execute("ALTER TABLE teams ADD FOREIGN KEY (tenant_id, lead_id) REFERENCES members(tenant_id, id)")
    if "{later}" in ddl:
        cursor.execute("ALTER TABLE departments ADD FOREIGN KEY (manager_id) REFERENCES employees(id)")
    scripts = deploy_and_generate(url, tmp_path)
    assert " failed" not in capsys.readouterr().out
    assert len(scripts) == table_count(ddl)
    for script in scripts:
        assert "INSERT" in script
        cursor.execute(script)


def test_postgresql_numbering_continues_after_the_data(postgres, tmp_path):
    """Loading into a table used before works, and so does the application's next insert."""
    url, cursor = postgres
    cursor.execute("""
        CREATE TABLE logs (id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY, word TEXT NOT NULL);
        CREATE TABLE marks (id SERIAL PRIMARY KEY, log_id INTEGER NOT NULL REFERENCES logs(id));
        INSERT INTO logs (word) SELECT 'x' FROM generate_series(1, 9);
        DELETE FROM logs;""")
    for script in deploy_and_generate(url, tmp_path):
        cursor.execute(script)
    cursor.execute("INSERT INTO logs (word) VALUES ('mine') RETURNING id")
    cursor.execute("INSERT INTO marks (log_id) VALUES (%s) RETURNING id", cursor.fetchone())


def test_postgresql_other_schema(postgres, tmp_path, capsys):
    url, cursor = postgres
    cursor.execute("CREATE SCHEMA sales; CREATE TABLE sales.customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL);"
                   "CREATE TABLE sales.invoices (id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL "
                   "REFERENCES sales.customers(id))")
    assert main(["deploy", url, "--output", str(tmp_path / "none")]) == 1
    assert "sales" in capsys.readouterr().out
    scripts = deploy_and_generate(url, tmp_path, "--schema", "sales")
    # A table of the same name elsewhere must stay empty.
    cursor.execute("CREATE TABLE public.customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
    for script in scripts:
        cursor.execute(script)
    cursor.execute("SELECT (SELECT count(*) FROM public.customers), (SELECT count(*) FROM sales.invoices) > 0")
    assert cursor.fetchone() == (0, True)


def test_postgresql_rules_that_are_not_followed_are_named(postgres, tmp_path, capsys):
    url, cursor = postgres
    cursor.execute("""
        CREATE DOMAIN positive AS INTEGER CHECK (value > 0);
        CREATE TABLE prices (id INTEGER PRIMARY KEY, amount positive NOT NULL);
        CREATE TABLE bookings (id INTEGER PRIMARY KEY, during TSRANGE NOT NULL, EXCLUDE USING gist (during WITH &&));
        CREATE TABLE sums (a INTEGER NOT NULL, b INTEGER NOT NULL);
        CREATE UNIQUE INDEX ON sums ((a + b));
        CREATE TABLE mails (id INTEGER PRIMARY KEY, mail TEXT NOT NULL,
            low TEXT GENERATED ALWAYS AS (lower(mail)) STORED UNIQUE);
        CREATE TABLE slots (id INTEGER PRIMARY KEY, spot INTEGER, CONSTRAINT one UNIQUE NULLS NOT DISTINCT (spot));
        CREATE TABLE events (id INTEGER, at DATE NOT NULL) PARTITION BY RANGE (at);
        CREATE TABLE events_2022 PARTITION OF events FOR VALUES FROM ('2022-01-01') TO ('2023-01-01');""")
    main(["deploy", url, "--output", str(tmp_path / "out")])
    printed = " ".join(capsys.readouterr().out.split())
    assert "domain used by amount" in printed
    assert "exclusion constraint" in printed
    assert "the database computes low" in printed
    assert "one allows only one null" in printed
    assert "unique index on (a + b)" in printed
    assert "events: it is partitioned" in printed
    assert "events_2022: left out" in printed
    assert not (tmp_path / "out" / "generators" / "events_2022.py").exists()


@pytest.mark.parametrize("name", ["small and unique keys", "several tenants", "tenants in a cycle", "one to one"])
def test_large_scenarios(name, tmp_path):
    path = tmp_path / "db.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript(SHAPES[name].replace(
        "{later2}", ", FOREIGN KEY (tenant_id, lead_id) REFERENCES members(tenant_id, id)"))
    conn.execute("PRAGMA foreign_keys = ON")
    for script in deploy_and_generate(connection_string_for(path), tmp_path, scenario="growing_business"):
        conn.executescript("BEGIN;" + script + "COMMIT;")
    conn.close()


def test_sqlite_virtual_tables_are_left_alone(tmp_path, capsys):
    path = tmp_path / "db.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY)")
        conn.execute("CREATE VIRTUAL TABLE docs USING fts5(body)")
    conn.close()
    assert main(["deploy", connection_string_for(path), "--output", str(tmp_path / "out")]) == 0
    assert "docs_content: left out" in " ".join(capsys.readouterr().out.split())
    assert [p.name for p in (tmp_path / "out" / "generators").glob("*.py")] == ["notes.py"]


def test_one_failing_table_does_not_stop_the_others(tmp_path):
    path = tmp_path / "db.sqlite"
    with sqlite3.connect(path) as conn:
        conn.executescript("CREATE TABLE a (id INTEGER PRIMARY KEY); CREATE TABLE b (id INTEGER PRIMARY KEY);"
                           "CREATE TABLE a_child (id INTEGER PRIMARY KEY, a_id INTEGER NOT NULL REFERENCES a(id));")
    conn.close()
    out = tmp_path / "out"
    assert main(["deploy", connection_string_for(path), "--output", str(out)]) == 0
    (out / "generators" / "a.py").write_text("raise RuntimeError('broken')")
    result = subprocess.run([sys.executable, str(out / "generate.py")], capture_output=True, text=True)
    assert result.returncode == 1
    assert "broken" in result.stderr and "needs rows of a" in result.stderr
    assert [p.name for p in (out / "data" / "json").iterdir()] == ["003_b.json"]


@pytest.mark.parametrize("entities, complaint", [
    ("{nowhere: 5}", "no table"), ("{a: many}", "whole number"), ("{a: -1}", "whole number"),
    ("[a]", "entities"), ("", "entities"), ("{a: [", "not valid YAML"),
])
def test_scenario_mistakes_are_explained(tmp_path, entities, complaint):
    path = tmp_path / "db.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE a (id INTEGER PRIMARY KEY)")
    conn.close()
    out = tmp_path / "out"
    main(["deploy", connection_string_for(path), "--output", str(out)])
    (out / "scenarios" / "mine.yaml").write_text(f"name: mine\nentities: {entities}\n")
    result = subprocess.run([sys.executable, str(out / "generate.py"), "--scenario", "mine"], capture_output=True, text=True)
    assert result.returncode == 2
    assert complaint in result.stderr


def test_generators_run_next_to_each_other(tmp_path):
    """A table called calendar must not stand in for the module of that name."""
    path = tmp_path / "db.sqlite"
    with sqlite3.connect(path) as conn:
        conn.executescript(SHAPES["names of Python modules"])
    conn.close()
    out = tmp_path / "out"
    main(["deploy", connection_string_for(path), "--output", str(out)])
    for script in (out / "generators").glob("*.py"):
        result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr


def test_postgresql_type_without_support_is_named(postgres, tmp_path, capsys):
    url, cursor = postgres
    cursor.execute("CREATE TABLE places (id INTEGER PRIMARY KEY, area POLYGON, zone CIRCLE)")
    main(["deploy", url, "--output", str(tmp_path / "out")])
    assert "no specific support for the type of area, zone" in " ".join(capsys.readouterr().out.split())


def test_earlier_files_do_not_linger(tmp_path):
    path = tmp_path / "db.sqlite"
    with sqlite3.connect(path) as conn:
        conn.executescript("CREATE TABLE a (id INTEGER PRIMARY KEY); CREATE TABLE b (id INTEGER PRIMARY KEY);")
    conn.close()
    deploy_and_generate(connection_string_for(path), tmp_path)
    out = tmp_path / "out"
    (out / "data" / "sql" / "mine.sql").write_text("")
    (out / "scenarios" / "testing.yaml").write_text("entities: {a: 0, b: 1}")
    subprocess.run([sys.executable, str(out / "generate.py"), "--format", "sql"], check=True)
    assert sorted(p.name for p in (out / "data" / "sql").iterdir()) == ["002_b.sql", "mine.sql"]


def test_too_many_rows_are_reported_and_the_rest_kept(tmp_path):
    path = tmp_path / "db.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE flags (id INTEGER PRIMARY KEY, flag BOOLEAN NOT NULL UNIQUE)")
    conn.close()
    out = tmp_path / "out"
    main(["deploy", connection_string_for(path), "--output", str(out)])
    (out / "scenarios" / "testing.yaml").write_text("entities: {flags: 9}")
    result = subprocess.run([sys.executable, str(out / "generate.py"), "--format", "csv"], capture_output=True, text=True)
    assert result.returncode == 1
    assert "made 2 of 9 rows" in result.stderr
    assert len((out / "data" / "csv" / "001_flags.csv").read_text().splitlines()) == 3


def test_references_within_large_tables_are_quick(tmp_path):
    import time
    path = tmp_path / "db.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE orders (tenant_id INTEGER NOT NULL, id INTEGER NOT NULL, parent_id INTEGER, "
                     "PRIMARY KEY (tenant_id, id), FOREIGN KEY (tenant_id, parent_id) REFERENCES orders(tenant_id, id))")
    conn.close()
    started = time.perf_counter()
    deploy_and_generate(connection_string_for(path), tmp_path, scenario="enterprise")
    assert time.perf_counter() - started < 20


def test_problems_are_reported_not_hidden(tmp_path, capsys):
    """Tables that require each other cannot be filled. Deploy must say so, for every one, and exit with 2."""
    path = tmp_path / "db.sqlite"
    with sqlite3.connect(path) as conn:
        for i in range(15):
            conn.execute(f"CREATE TABLE a{i} (id INTEGER PRIMARY KEY, b INTEGER NOT NULL REFERENCES b{i}(id))")
            conn.execute(f"CREATE TABLE b{i} (id INTEGER PRIMARY KEY, a INTEGER NOT NULL REFERENCES a{i}(id), "
                         "CHECK (a > 5))")
    conn.close()
    assert main(["deploy", connection_string_for(path), "--output", str(tmp_path / "out")]) == 3
    printed = " ".join(capsys.readouterr().out.split())
    for i in range(15):
        assert f"a{i}: no rows could be generated" in printed
        assert f"b{i}: no rows could be generated" in printed
    assert "CHECK constraint" in printed
