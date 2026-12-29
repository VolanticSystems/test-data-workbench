"""Tests for the unified ``tdw`` command-line interface.

These invoke the subcommand ``main()`` functions in-process (no subprocess)
against a temporary SQLite database, following the project's existing
pytest conventions (see conftest.py). Per project notes, temp files must be
fully closed before being unlinked on Windows - we sidestep that entirely
by using pytest's ``tmp_path`` fixture, which manages its own cleanup.
"""

import filecmp
import importlib.util
import sqlite3

import pytest

from test_data_workbench.cli.demo import build_demo_database, connection_string_for
from test_data_workbench.cli.main import build_parser, main


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_minimal_db(db_path) -> str:
    """Create a tiny two-table SQLite database and return its connection string."""
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL,
                email TEXT NOT NULL
            );
            CREATE TABLE orders (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                total REAL NOT NULL,
                status TEXT NOT NULL
            );
            """
        )
        for i in range(1, 6):
            conn.execute(
                "INSERT INTO users (id, username, email) VALUES (?, ?, ?)",
                (i, f"user{i}", f"user{i}@example.com"),
            )
        for i in range(1, 9):
            conn.execute(
                "INSERT INTO orders (id, user_id, total, status) VALUES (?, ?, ?, ?)",
                (i, (i % 5) + 1, 10.0 * i, "pending"),
            )
        conn.commit()
    finally:
        conn.close()
    return connection_string_for(db_path)


@pytest.fixture
def demo_db_conn(tmp_path):
    """A small but realistic e-commerce SQLite database (via the demo builder)."""
    db_path = tmp_path / "demo.db"
    build_demo_database(db_path)
    return connection_string_for(db_path)


# ---------------------------------------------------------------------------
# --version
# ---------------------------------------------------------------------------

class TestVersion:

    def test_version_exits_zero(self, capsys):
        with pytest.raises(SystemExit) as exc_info:
            main(["--version"])
        assert exc_info.value.code == 0

    def test_version_prints_program_and_version(self, capsys):
        with pytest.raises(SystemExit):
            main(["--version"])
        captured = capsys.readouterr()
        assert "tdw" in captured.out
        # Should print the actual package version, not a placeholder.
        from test_data_workbench import __version__
        assert __version__ in captured.out

    def test_no_command_prints_help_and_returns_nonzero(self, capsys):
        exit_code = main([])
        captured = capsys.readouterr()
        assert exit_code != 0
        assert "usage" in captured.out.lower()

    def test_parser_has_all_subcommands(self):
        parser = build_parser()
        subparsers_action = next(
            a for a in parser._actions if a.dest == "command"
        )
        assert set(subparsers_action.choices) == {
            "analyze", "deploy", "validate", "demo",
        }


# ---------------------------------------------------------------------------
# tdw analyze
# ---------------------------------------------------------------------------

class TestAnalyze:

    def test_summary_output(self, tmp_path, capsys):
        conn = _make_minimal_db(tmp_path / "mini.db")
        exit_code = main(["analyze", conn, "--format", "summary"])
        captured = capsys.readouterr()

        assert exit_code == 0
        assert "Tables: 2" in captured.out
        assert "Entity types:" in captured.out
        assert "user: 1 tables" in captured.out
        assert "order: 1 tables" in captured.out

    def test_summary_no_emoji(self, tmp_path, capsys):
        conn = _make_minimal_db(tmp_path / "mini2.db")
        main(["analyze", conn, "--format", "summary"])
        captured = capsys.readouterr()
        # A representative sample of the emoji the original hackathon tool used.
        for banned in ("\U0001F50D", "✅", "❌", "\U0001F680"):
            assert banned not in captured.out

    def test_json_output_to_file(self, tmp_path, capsys):
        conn = _make_minimal_db(tmp_path / "mini3.db")
        out_file = tmp_path / "schema.json"
        exit_code = main(["analyze", conn, "--format", "json", "--output", str(out_file)])
        assert exit_code == 0
        assert out_file.exists()

        import json
        data = json.loads(out_file.read_text())
        assert data["tables"]
        table_names = {t["name"] for t in data["tables"]}
        assert {"users", "orders"} <= table_names

    def test_table_format_runs_without_error(self, demo_db_conn):
        exit_code = main(["analyze", demo_db_conn])
        assert exit_code == 0


# ---------------------------------------------------------------------------
# tdw deploy
# ---------------------------------------------------------------------------

class TestDeploy:

    def test_produces_expected_file_tree(self, demo_db_conn, tmp_path):
        out_dir = tmp_path / "generated"
        exit_code = main(["deploy", demo_db_conn, "--output", str(out_dir)])

        assert exit_code == 0
        assert out_dir.exists()
        assert (out_dir / "config.yaml").exists()
        assert (out_dir / "README.md").exists()
        assert (out_dir / "CONTRIBUTING.md").exists()
        assert (out_dir / ".env.template").exists()

        generators_dir = out_dir / "generators"
        assert generators_dir.exists()
        generator_files = list(generators_dir.glob("*.py"))
        assert len(generator_files) > 0

        scenarios_dir = out_dir / "scenarios"
        assert scenarios_dir.exists()
        assert len(list(scenarios_dir.glob("*.yaml"))) > 0

    def test_readme_example_runs(self, demo_db_conn, tmp_path):
        """The Python example in the generated README works as printed."""
        import re
        import subprocess
        import sys

        out_dir = tmp_path / "generated"
        main(["deploy", demo_db_conn, "--output", str(out_dir)])
        readme = (out_dir / "README.md").read_text(encoding="utf-8")
        example = re.search(r"```python\n(.*?)```", readme, re.DOTALL).group(1)
        result = subprocess.run(
            [sys.executable, "-c", example], cwd=out_dir, capture_output=True, text=True, timeout=60,
        )
        assert result.returncode == 0, result.stderr
        assert len(result.stdout.strip().splitlines()) == 5

    def test_generated_guides_have_no_dead_commands_or_emoji(self, demo_db_conn, tmp_path):
        out_dir = tmp_path / "generated"
        main(["deploy", demo_db_conn, "--output", str(out_dir)])
        for name in ("README.md", "CONTRIBUTING.md"):
            text = (out_dir / name).read_text(encoding="utf-8")
            assert "tools/" not in text
            assert "V4" not in text
            assert not [ch for ch in text if ord(ch) >= 0x2600]

    def test_generated_generators_compile(self, demo_db_conn, tmp_path):
        out_dir = tmp_path / "generated"
        main(["deploy", demo_db_conn, "--output", str(out_dir)])

        for py_file in (out_dir / "generators").glob("*.py"):
            source = py_file.read_text(encoding="utf-8")
            compile(source, str(py_file), "exec")

    def test_constraint_check_summary_printed(self, demo_db_conn, tmp_path, capsys):
        """`tdw deploy` runs the post-generation constraint check and
        prints a one-line summary of the results."""
        out_dir = tmp_path / "generated"
        exit_code = main(["deploy", demo_db_conn, "--output", str(out_dir)])
        assert exit_code == 0

        captured = capsys.readouterr()
        assert "Constraint check:" in captured.out
        assert "checks passed" in captured.out

    def test_no_emoji_in_console_output(self, demo_db_conn, tmp_path, capsys):
        out_dir = tmp_path / "generated"
        main(["deploy", demo_db_conn, "--output", str(out_dir)])
        captured = capsys.readouterr()
        for banned in ("\U0001F680", "✅", "❌", "\U0001F3C6"):
            assert banned not in captured.out


# ---------------------------------------------------------------------------
# tdw demo
# ---------------------------------------------------------------------------

class TestDemo:

    def test_end_to_end(self, tmp_path):
        out_dir = tmp_path / "tdw-demo"
        exit_code = main(["demo", "--output", str(out_dir)])

        assert exit_code == 0
        assert (out_dir / "demo.db").exists()

        generated_dir = out_dir / "generated"
        assert generated_dir.exists()
        assert (generated_dir / "config.yaml").exists()
        assert len(list((generated_dir / "generators").glob("*.py"))) > 0

    def test_demo_database_has_expected_tables(self, tmp_path):
        db_path = tmp_path / "demo.db"
        build_demo_database(db_path)

        conn = sqlite3.connect(str(db_path))
        try:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            table_names = {r[0] for r in rows}
        finally:
            conn.close()

        assert {"users", "categories", "products", "orders", "order_items"} <= table_names

    def test_demo_database_row_counts(self, tmp_path):
        db_path = tmp_path / "demo.db"
        build_demo_database(db_path)

        conn = sqlite3.connect(str(db_path))
        try:
            counts = {
                table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in ("users", "categories", "products", "orders", "order_items")
            }
        finally:
            conn.close()

        assert counts["users"] == 20
        assert counts["categories"] == 3
        assert counts["products"] == 30
        assert counts["orders"] == 50
        assert counts["order_items"] == 120

    def test_categories_self_reference(self, tmp_path):
        db_path = tmp_path / "demo.db"
        build_demo_database(db_path)

        conn = sqlite3.connect(str(db_path))
        try:
            parent_ids = [
                row[0] for row in
                conn.execute("SELECT parent_id FROM categories WHERE parent_id IS NOT NULL")
            ]
        finally:
            conn.close()

        assert len(parent_ids) >= 1


# ---------------------------------------------------------------------------
# tdw validate
# ---------------------------------------------------------------------------

class TestValidate:

    def test_valid_generator_file(self, tmp_path, capsys):
        generator_file = tmp_path / "sample_generator.py"
        generator_file.write_text(
            '''"""Sample generator."""
from faker import Faker


class SampleGenerator:
    def __init__(self):
        self.fake = Faker()

    def generate(self, count=1):
        return [{"id": i, "name": self.fake.name()} for i in range(count)]
''',
            encoding="utf-8",
        )
        exit_code = main(["validate", str(generator_file)])
        assert exit_code == 0

    def test_missing_file_returns_error(self, tmp_path):
        missing = tmp_path / "does_not_exist.py"
        exit_code = main(["validate", str(missing)])
        assert exit_code == 1

    def test_dangerous_pattern_flagged(self, tmp_path):
        bad_file = tmp_path / "dangerous.py"
        bad_file.write_text("import subprocess\n", encoding="utf-8")
        exit_code = main(["validate", str(bad_file), "--format", "json"])
        assert exit_code == 1


# ---------------------------------------------------------------------------
# Deterministic seeding (--seed)
# ---------------------------------------------------------------------------

def _assert_dirs_identical(dir_a, dir_b) -> None:
    """Recursively assert two directory trees are byte-identical."""
    comparison = filecmp.dircmp(str(dir_a), str(dir_b))
    _assert_dircmp_clean(comparison)


def _assert_dircmp_clean(comparison: filecmp.dircmp) -> None:
    assert not comparison.left_only, f"Only in {comparison.left}: {comparison.left_only}"
    assert not comparison.right_only, f"Only in {comparison.right}: {comparison.right_only}"
    assert not comparison.diff_files, f"Differing files: {comparison.diff_files}"
    assert not comparison.funny_files, f"Uncomparable files: {comparison.funny_files}"
    for subdir_comparison in comparison.subdirs.values():
        _assert_dircmp_clean(subdir_comparison)


class TestDeterministicSeeding:
    """Same seed, same schema => byte-identical artifacts and identical records."""

    def test_deploy_same_seed_is_byte_identical(self, demo_db_conn, tmp_path):
        out_a = tmp_path / "outA"
        out_b = tmp_path / "outB"

        exit_a = main(["deploy", demo_db_conn, "--output", str(out_a), "--seed", "42"])
        exit_b = main(["deploy", demo_db_conn, "--output", str(out_b), "--seed", "42"])

        assert exit_a == 0
        assert exit_b == 0

        # Sanity check there's real content to compare, not two empty dirs.
        generator_files = list((out_a / "generators").glob("*.py"))
        assert len(generator_files) > 0

        _assert_dirs_identical(out_a, out_b)

    def test_demo_database_rows_reproducible_with_seed(self, tmp_path):
        db_a = tmp_path / "a.db"
        db_b = tmp_path / "b.db"
        build_demo_database(db_a, seed=123)
        build_demo_database(db_b, seed=123)

        def _rows(db_path):
            conn = sqlite3.connect(str(db_path))
            try:
                return conn.execute(
                    "SELECT username, email, first_name, last_name FROM users ORDER BY id"
                ).fetchall()
            finally:
                conn.close()

        assert _rows(db_a) == _rows(db_b)

    def test_deploy_without_seed_still_succeeds(self, demo_db_conn, tmp_path):
        """--seed is optional; unseeded deploys must keep working."""
        out_dir = tmp_path / "unseeded"
        exit_code = main(["deploy", demo_db_conn, "--output", str(out_dir)])
        assert exit_code == 0
        assert (out_dir / "config.yaml").exists()

    def test_generated_generator_seed_produces_identical_records(self, demo_db_conn, tmp_path):
        """A generated generator class, instantiated twice with the same seed,
        must produce identical records - the core reproducibility guarantee."""
        out_dir = tmp_path / "generated"
        main(["deploy", demo_db_conn, "--output", str(out_dir), "--seed", "42"])

        users_file = out_dir / "generators" / "users.py"
        assert users_file.exists()

        spec = importlib.util.spec_from_file_location("generated_users", users_file)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        generator_cls = module.UsersGenerator

        first_run = generator_cls(seed=42).generate(10)
        second_run = generator_cls(seed=42).generate(10)

        assert first_run == second_run
        assert len(first_run) == 10

    def test_generated_generator_different_seeds_diverge(self, demo_db_conn, tmp_path):
        """Sanity check that seeding actually changes output (not a no-op)."""
        out_dir = tmp_path / "generated"
        main(["deploy", demo_db_conn, "--output", str(out_dir), "--seed", "42"])

        users_file = out_dir / "generators" / "users.py"
        spec = importlib.util.spec_from_file_location("generated_users2", users_file)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        generator_cls = module.UsersGenerator

        run_seed_1 = generator_cls(seed=1).generate(5)
        run_seed_2 = generator_cls(seed=2).generate(5)

        assert run_seed_1 != run_seed_2

    def test_generated_generator_works_without_seed(self, demo_db_conn, tmp_path):
        """seed is optional on generated classes; the no-arg constructor must
        keep working exactly as it did before seeding was added."""
        out_dir = tmp_path / "generated"
        main(["deploy", demo_db_conn, "--output", str(out_dir)])

        users_file = out_dir / "generators" / "users.py"
        spec = importlib.util.spec_from_file_location("generated_users3", users_file)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        generator = module.UsersGenerator()
        records = generator.generate(3)
        assert len(records) == 3
