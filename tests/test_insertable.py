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
            parent_id INTEGER NOT NULL REFERENCES parents(id));""",
}


def deploy_and_generate(url, work, *extra):
    out = work / "out"
    assert main(["deploy", url, "--output", str(out), *extra]) == 0
    result = subprocess.run(
        [sys.executable, str(out / "generate.py"), "--format", "sql", "--seed", "7"],
        capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert result.returncode == 0, result.stderr
    return [path.read_text(encoding="utf-8") for path in sorted((out / "data").glob("*.sql"))]


def table_count(ddl):
    return len(re.findall(r"CREATE TABLE", ddl))


@pytest.mark.parametrize("name", [*SHAPES, *SQLITE_ONLY])
def test_sqlite(name, tmp_path, capsys):
    ddl = {**SHAPES, **SQLITE_ONLY}[name]
    path = tmp_path / "db.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript(ddl)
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
    yield url.render_as_string(hide_password=False), connection.cursor()
    connection.close()
    engine.dispose()
    with admin.connect() as conn:
        conn.exec_driver_sql(f"DROP DATABASE {name} WITH (FORCE)")
    admin.dispose()


@pytest.mark.parametrize("name", [*SHAPES, *POSTGRES_ONLY])
def test_postgresql(name, postgres, tmp_path, capsys):
    url, cursor = postgres
    ddl = {**SHAPES, **POSTGRES_ONLY}[name]
    cursor.execute(ddl)
    scripts = deploy_and_generate(url, tmp_path)
    assert " failed" not in capsys.readouterr().out
    assert len(scripts) == table_count(ddl)
    for script in scripts:
        assert "INSERT" in script
        cursor.execute(script)


def test_postgresql_other_schema(postgres, tmp_path, capsys):
    url, cursor = postgres
    cursor.execute("CREATE SCHEMA sales; CREATE TABLE sales.customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL);"
                   "CREATE TABLE sales.invoices (id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL "
                   "REFERENCES sales.customers(id))")
    assert main(["deploy", url, "--output", str(tmp_path / "none")]) == 1
    assert "sales" in capsys.readouterr().out
    scripts = deploy_and_generate(url, tmp_path, "--schema", "sales")
    cursor.execute("SET search_path TO sales")
    for script in scripts:
        cursor.execute(script)


def test_postgresql_type_without_support_is_named(postgres, tmp_path, capsys):
    url, cursor = postgres
    cursor.execute("CREATE TABLE places (id INTEGER PRIMARY KEY, area POLYGON, zone CIRCLE)")
    main(["deploy", url, "--output", str(tmp_path / "out")])
    assert "no specific support for the type of area, zone" in " ".join(capsys.readouterr().out.split())


def test_problems_are_reported_not_hidden(tmp_path, capsys):
    """Three values cannot fill twenty unique rows. Deploy must say so, and where."""
    path = tmp_path / "db.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE flags (value BOOLEAN NOT NULL UNIQUE, other CHECK (other > 5))")
    conn.close()
    assert main(["deploy", connection_string_for(path), "--output", str(tmp_path / "out")]) == 0
    printed = " ".join(capsys.readouterr().out.split())
    assert "1 failed" in printed
    assert "flags: no rows could be generated" in printed
    assert "CHECK constraint" in printed
