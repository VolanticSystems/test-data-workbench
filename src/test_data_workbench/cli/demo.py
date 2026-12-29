"""``tdw demo`` - zero-setup quickstart: build a demo database and run the full pipeline."""

from __future__ import annotations

import argparse
import asyncio
import random
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional

from faker import Faker
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel

from ._seeding import seed_generation
from .analyze import analyze_schema
from .deploy import deploy as run_deploy

console = Console()

DEMO_DB_FILENAME = "demo.db"
GENERATED_SUBDIR = "generated"

USER_COUNT = 20
CATEGORY_NAMES = ["Electronics", "Home & Garden", "Sporting Goods"]
PRODUCT_COUNT = 30
ORDER_COUNT = 50
ORDER_ITEM_COUNT = 120
ORDER_STATUSES = ["pending", "processing", "shipped", "delivered", "cancelled"]


def add_subparser(subparsers: "argparse._SubParsersAction") -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "demo",
        help="Create a zero-setup SQLite e-commerce database and run analyze + deploy against it",
    )
    parser.add_argument(
        "--output", "-o", default="tdw-demo",
        help="Output directory (default: tdw-demo)",
    )
    parser.add_argument(
        "--seed", type=int, default=None,
        help="Seed Python's random and Faker for deterministic, reproducible output",
    )
    parser.add_argument("--force", action="store_true", help="Overwrite the files of an earlier demo")
    parser.set_defaults(func=_run)
    return parser


def _run(args: argparse.Namespace) -> int:
    seed_generation(args.seed)

    output_dir = Path(args.output)
    db_path = output_dir / DEMO_DB_FILENAME
    if db_path.exists() and not args.force:
        console.print(f"[red]{escape(str(db_path))} already exists. Choose another --output, or use --force.[/red]")
        return 1
    output_dir.mkdir(parents=True, exist_ok=True)

    console.print(Panel(
        f"Building demo database at [cyan]{escape(str(db_path))}[/cyan]",
        title="Demo",
    ))
    build_demo_database(db_path, seed=args.seed)
    console.print("[green]Demo database ready[/green]\n")

    connection_string = connection_string_for(db_path)

    asyncio.run(analyze_schema(connection_string, output_file=None, format="table"))

    deploy_dir = output_dir / GENERATED_SUBDIR
    code = asyncio.run(run_deploy(connection_string, str(deploy_dir), target_time=90, force=args.force))

    console.print(Panel(
        f"Demo database: [cyan]{escape(str(db_path))}[/cyan]\n"
        f"Generated artifacts: [cyan]{escape(str(deploy_dir))}[/cyan]",
        title="Quickstart complete",
        border_style="green" if code == 0 else "yellow",
    ))

    return code


def connection_string_for(db_path: Path) -> str:
    """Build a SQLAlchemy SQLite URL for a database file, Windows-path safe."""
    return f"sqlite:///{db_path.resolve().as_posix()}"


def build_demo_database(db_path: Path, seed: Optional[int] = None) -> None:
    """Create a small SQLite e-commerce database for the zero-setup quickstart.

    Tables: users, categories (self-referencing via parent_id), products,
    orders, order_items - all with plain INTEGER primary keys and foreign
    keys between them. Row counts are fixed (~20/3/30/50/120) so the schema
    is small enough to analyze and deploy against instantly.

    When ``seed`` is given, Python's random module and Faker are seeded
    before any rows are generated, so the resulting database content is
    reproducible across runs.
    """
    if db_path.exists():
        db_path.unlink()

    seed_generation(seed)
    fake = Faker()

    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                first_name TEXT,
                last_name TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE categories (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                parent_id INTEGER REFERENCES categories(id)
            );

            CREATE TABLE products (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT,
                price REAL NOT NULL,
                category_id INTEGER REFERENCES categories(id),
                created_at TEXT NOT NULL
            );

            CREATE TABLE orders (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                total REAL NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE order_items (
                id INTEGER PRIMARY KEY,
                order_id INTEGER NOT NULL REFERENCES orders(id),
                product_id INTEGER NOT NULL REFERENCES products(id),
                quantity INTEGER NOT NULL,
                unit_price REAL NOT NULL
            );
            """
        )

        user_ids = _insert_users(conn, fake)
        category_ids = _insert_categories(conn)
        product_ids, product_prices = _insert_products(conn, fake, category_ids)
        order_ids = _insert_orders(conn, fake, user_ids)
        _insert_order_items(conn, order_ids, product_ids, product_prices)

        conn.commit()
    finally:
        conn.close()


def _moment() -> str:
    """A time in a fixed year, so that the same seed gives the same data on any day."""
    return (datetime(2024, 1, 1) + timedelta(seconds=random.randrange(366 * 86400))).isoformat()


def _insert_users(conn: sqlite3.Connection, fake: Faker) -> List[int]:
    user_ids = []
    for i in range(1, USER_COUNT + 1):
        conn.execute(
            "INSERT INTO users (id, username, email, first_name, last_name, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                i,
                fake.unique.user_name(),
                fake.unique.email(),
                fake.first_name(),
                fake.last_name(),
                _moment(),
            ),
        )
        user_ids.append(i)
    return user_ids


def _insert_categories(conn: sqlite3.Connection) -> List[int]:
    category_ids = []
    for i, name in enumerate(CATEGORY_NAMES, start=1):
        # The last category nests under the first to demonstrate the
        # self-referencing parent_id relationship.
        parent_id = category_ids[0] if i == len(CATEGORY_NAMES) else None
        conn.execute(
            "INSERT INTO categories (id, name, parent_id) VALUES (?, ?, ?)",
            (i, name, parent_id),
        )
        category_ids.append(i)
    return category_ids


def _insert_products(conn: sqlite3.Connection, fake: Faker, category_ids: List[int]):
    product_ids = []
    product_prices = {}
    for i in range(1, PRODUCT_COUNT + 1):
        price = round(random.uniform(5, 500), 2)
        conn.execute(
            "INSERT INTO products (id, name, description, price, category_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                i,
                fake.catch_phrase(),
                fake.text(max_nb_chars=200),
                price,
                random.choice(category_ids),
                _moment(),
            ),
        )
        product_ids.append(i)
        product_prices[i] = price
    return product_ids, product_prices


def _insert_orders(conn: sqlite3.Connection, fake: Faker, user_ids: List[int]) -> List[int]:
    order_ids = []
    for i in range(1, ORDER_COUNT + 1):
        conn.execute(
            "INSERT INTO orders (id, user_id, total, status, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                i,
                random.choice(user_ids),
                round(random.uniform(20, 500), 2),
                random.choice(ORDER_STATUSES),
                _moment(),
            ),
        )
        order_ids.append(i)
    return order_ids


def _insert_order_items(conn: sqlite3.Connection, order_ids: List[int],
                         product_ids: List[int], product_prices: dict) -> None:
    for i in range(1, ORDER_ITEM_COUNT + 1):
        product_id = random.choice(product_ids)
        conn.execute(
            "INSERT INTO order_items (id, order_id, product_id, quantity, unit_price) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                i,
                random.choice(order_ids),
                product_id,
                random.randint(1, 5),
                product_prices[product_id],
            ),
        )
