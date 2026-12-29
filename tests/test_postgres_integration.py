"""Real PostgreSQL integration test.

The rest of the suite only ever exercises SQLite. This module runs the
same ``tdw analyze`` / ``tdw deploy`` / constraint-check pipeline against
a real PostgreSQL database, so the tool's Postgres support claim is
actually backed by a test.

Gated behind the ``TDW_TEST_POSTGRES_URL`` environment variable so the
default local/CI run (SQLite-only) is completely unaffected: this whole
module is skipped unless that variable is set to a working SQLAlchemy
Postgres URL, e.g.::

    postgresql+psycopg2://test:test@localhost:5432/test_workbench

Two ways to get a Postgres instance to point it at:

- Locally: ``docker compose up -d`` (see docker-compose.yml at the repo
  root), then export TDW_TEST_POSTGRES_URL as above and run
  ``pytest tests/test_postgres_integration.py -v``.
- CI: the ``postgres`` job in .github/workflows/ci.yml spins up a
  ``postgres:16`` service container and sets the env var automatically.

Requires the ``postgres`` extra (``pip install -e ".[dev,postgres]"``)
for the psycopg2 driver - not part of the default ``dev`` install, since
nothing else in the suite needs it.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

import pytest

TDW_TEST_POSTGRES_URL = os.environ.get("TDW_TEST_POSTGRES_URL")

# Gates the entire module: every test below is skipped, not errored, when
# the env var isn't set - the normal local/CI SQLite suite is unaffected.
pytestmark = pytest.mark.skipif(
    not TDW_TEST_POSTGRES_URL,
    reason="TDW_TEST_POSTGRES_URL is not set - skipping real Postgres integration test",
)


@pytest.fixture
def pg_engine():
    """Create the integration-test schema in Postgres, seed a few rows,
    yield a connected SQLAlchemy engine, then drop the tables again.

    Schema: users; categories (self-referencing via parent_id); products
    (FK -> categories); orders (FK -> users) - deliberately mirrors
    ``tdw demo``'s SQLite schema so it exercises the same generic
    self-referential-FK and specialized-FK code paths against a real
    database engine instead of SQLite.
    """
    import sqlalchemy as sa

    engine = sa.create_engine(TDW_TEST_POSTGRES_URL)
    metadata = sa.MetaData()

    users = sa.Table(
        "users", metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("username", sa.String(50), nullable=False),
        sa.Column("email", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    categories = sa.Table(
        "categories", metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("parent_id", sa.Integer, sa.ForeignKey("categories.id"), nullable=True),
    )
    products = sa.Table(
        "products", metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=False),
        sa.Column("category_id", sa.Integer, sa.ForeignKey("categories.id"), nullable=True),
    )
    orders = sa.Table(
        "orders", metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("total", sa.Numeric(10, 2), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )

    # Drop first in case a previous failed run left tables behind.
    metadata.drop_all(engine)
    metadata.create_all(engine)

    now = datetime.now(timezone.utc)

    try:
        with engine.begin() as conn:
            conn.execute(users.insert(), [
                {"id": 1, "username": "alice", "email": "alice@example.com", "created_at": now},
                {"id": 2, "username": "bob", "email": "bob@example.com", "created_at": now},
                {"id": 3, "username": "carol", "email": "carol@example.com", "created_at": now},
            ])
            conn.execute(categories.insert(), [
                {"id": 1, "name": "Electronics", "parent_id": None},
                {"id": 2, "name": "Laptops", "parent_id": 1},
                {"id": 3, "name": "Home & Garden", "parent_id": None},
            ])
            conn.execute(products.insert(), [
                {"id": 1, "name": "Widget", "price": 9.99, "category_id": 1},
                {"id": 2, "name": "Gadget", "price": 19.99, "category_id": 2},
                {"id": 3, "name": "Gizmo", "price": 29.99, "category_id": 3},
            ])
            conn.execute(orders.insert(), [
                {"id": 1, "user_id": 1, "total": 9.99, "status": "pending", "created_at": now},
                {"id": 2, "user_id": 2, "total": 19.99, "status": "shipped", "created_at": now},
            ])

        yield engine
    finally:
        metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def tmp_deploy_dir() -> Iterator[str]:
    directory = tempfile.mkdtemp(prefix="tdw_pg_deploy_")
    try:
        yield directory
    finally:
        shutil.rmtree(directory, ignore_errors=True)


class TestPostgresIntegration:

    @pytest.mark.asyncio
    async def test_analyze_deploy_constraint_check(self, pg_engine, tmp_deploy_dir):
        from test_data_workbench.adaptation.constraint_check import (
            check_constraints, generate_sample_dataset,
        )
        from test_data_workbench.adaptation.generator_factory import GeneratorFactory
        from test_data_workbench.cli.analyze import analyze_schema
        from test_data_workbench.cli.deploy import deploy
        from test_data_workbench.core.models import EntityType

        # -- analyze ----------------------------------------------------
        schema = await analyze_schema(TDW_TEST_POSTGRES_URL, output_file=None, format="summary")

        table_names = {table.name for table in schema.tables}
        assert {"users", "categories", "products", "orders"} <= table_names

        entity_types = {table.name: table.entity_type for table in schema.tables}
        assert entity_types["users"] == EntityType.USER
        assert entity_types["products"] == EntityType.PRODUCT
        assert entity_types["orders"] == EntityType.ORDER

        relationship_pairs = {(rel.from_table, rel.to_table) for rel in schema.relationships}
        assert ("orders", "users") in relationship_pairs
        assert ("products", "categories") in relationship_pairs
        assert ("categories", "categories") in relationship_pairs  # self-referential FK

        # -- deploy -------------------------------------------------------
        exit_code = await deploy(TDW_TEST_POSTGRES_URL, tmp_deploy_dir, target_time=90)
        assert exit_code == 0

        generators_dir = Path(tmp_deploy_dir) / "generators"
        assert generators_dir.is_dir()
        assert list(generators_dir.glob("*.py"))
        for table_name in ("users", "categories", "products", "orders"):
            assert (generators_dir / f"{table_name}.py").exists()

        # -- constraint check -----------------------------------------------
        factory = GeneratorFactory()
        generator_set = factory.create_generators_from_schema(schema)
        dataset = generate_sample_dataset(schema, generator_set.generators)
        result = check_constraints(schema, dataset)
        assert result.all_passed, result.violations
        assert result.checks_passed > 0
