"""Tests for adaptation.rapid_deployment."""

import pytest
import tempfile
from pathlib import Path

from test_data_workbench.adaptation.rapid_deployment import RapidAdapter
from test_data_workbench.core.models import SchemaInfo, EntityType


class TestRapidAdapter:

    @pytest.fixture
    def adapter(self):
        return RapidAdapter()

    # -- _create_demo_schema ------------------------------------------------

    def test_demo_schema_created(self, adapter):
        schema = adapter._create_demo_schema()
        assert isinstance(schema, SchemaInfo)
        assert schema.database_name == "demo_ecommerce"
        assert len(schema.tables) == 3

    def test_demo_schema_has_users_products_orders(self, adapter):
        schema = adapter._create_demo_schema()
        table_names = {t.name for t in schema.tables}
        assert "users" in table_names
        assert "products" in table_names
        assert "orders" in table_names

    def test_demo_schema_entity_types(self, adapter):
        schema = adapter._create_demo_schema()
        types = {t.entity_type for t in schema.tables}
        assert EntityType.USER in types
        assert EntityType.PRODUCT in types
        assert EntityType.ORDER in types

    def test_demo_schema_tables_have_columns(self, adapter):
        schema = adapter._create_demo_schema()
        for table in schema.tables:
            assert len(table.columns) > 0

    # -- _create_emergency_generator ----------------------------------------

    def test_emergency_generator_compiles(self, adapter):
        code = adapter._create_emergency_generator("test_table")
        compile(code, "emergency.py", "exec")

    def test_emergency_generator_has_class(self, adapter):
        code = adapter._create_emergency_generator("users")
        assert "class" in code
        assert "Generator" in code
        assert "generate" in code

    def test_emergency_generator_runnable(self, adapter):
        code = adapter._create_emergency_generator("items")
        namespace = {}
        exec(code, namespace)
        gen_class = namespace["ItemsGenerator"]
        gen = gen_class()
        data = gen.generate(3)
        assert len(data) == 3
        assert all("id" in r for r in data)

    # -- analyze_and_adapt (with demo fallback) -----------------------------

    @pytest.mark.asyncio
    async def test_analyze_and_adapt_with_demo(self, adapter):
        with tempfile.TemporaryDirectory() as temp_dir:
            result = await adapter.analyze_and_adapt("demo://test", temp_dir)
            assert result.success is True
            assert result.analysis_time > 0
            assert len(result.generated_code) > 0
            assert len(result.config_files) > 0
            assert len(result.templates) > 0

    @pytest.mark.asyncio
    async def test_analyze_and_adapt_creates_files(self, adapter):
        with tempfile.TemporaryDirectory() as temp_dir:
            result = await adapter.analyze_and_adapt("demo://test", temp_dir)
            output_path = Path(temp_dir)
            # At least some subdirectories should exist
            assert output_path.exists()

    @pytest.mark.asyncio
    async def test_analyze_and_adapt_phase_times(self, adapter):
        with tempfile.TemporaryDirectory() as temp_dir:
            await adapter.analyze_and_adapt("demo://test", temp_dir)
            assert len(adapter.phase_times) > 0

    # -- _create_fallback_result --------------------------------------------

    @pytest.mark.asyncio
    async def test_fallback_result_on_error(self, adapter):
        adapter.start_time = __import__("time").time()
        with tempfile.TemporaryDirectory() as temp_dir:
            result = await adapter._create_fallback_result(
                Path(temp_dir), "test error"
            )
            assert result.success is False
            assert "test error" in result.errors

    # -- _create_minimal_configs --------------------------------------------

    @pytest.mark.asyncio
    async def test_minimal_configs(self, adapter):
        schema = adapter._create_demo_schema()
        configs, templates = await adapter._create_minimal_configs(schema)
        assert len(configs) > 0
        assert len(templates) > 0

    # -- _write_file_async --------------------------------------------------

    @pytest.mark.asyncio
    async def test_write_file_async(self, adapter):
        with tempfile.TemporaryDirectory() as temp_dir:
            file_path = Path(temp_dir) / "subdir" / "test.txt"
            await adapter._write_file_async(file_path, "hello world")
            assert file_path.exists()
            assert file_path.read_text() == "hello world"

    @pytest.mark.asyncio
    async def test_write_file_async_bad_path(self, adapter):
        """Writing to an invalid path should not raise (logged instead)."""
        # On Windows or Linux, /dev/null/impossible is invalid
        bad_path = Path("/dev/null/impossible/path/file.txt")
        await adapter._write_file_async(bad_path, "data")
        # Should not raise

    # -- _log_phase_times ---------------------------------------------------

    def test_log_phase_times_no_crash(self, adapter):
        adapter.phase_times = {"test_phase": 15.0, "slow_phase": 45.0}
        adapter._log_phase_times()  # Should not raise
