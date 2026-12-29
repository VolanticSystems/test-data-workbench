"""Tests for adaptation.rapid_deployment."""

import pytest
import tempfile
from pathlib import Path

from test_data_workbench.adaptation.rapid_deployment import RapidAdapter
from test_data_workbench.cli.demo import build_demo_database, connection_string_for


class TestRapidAdapter:

    @pytest.fixture
    def adapter(self):
        return RapidAdapter()

    @pytest.fixture
    def demo_conn(self, tmp_path):
        path = tmp_path / "demo.db"
        build_demo_database(path)
        return connection_string_for(path)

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

    # -- analyze_and_adapt  -----------------------------

    @pytest.mark.asyncio
    async def test_analyze_and_adapt_with_demo(self, adapter, demo_conn):
        with tempfile.TemporaryDirectory() as temp_dir:
            result = await adapter.analyze_and_adapt(demo_conn, temp_dir)
            assert result.success is True
            assert result.analysis_time > 0
            assert len(result.generated_code) > 0
            assert len(result.config_files) > 0
            assert len(result.templates) > 0

    @pytest.mark.asyncio
    async def test_analyze_and_adapt_creates_files(self, adapter, demo_conn):
        with tempfile.TemporaryDirectory() as temp_dir:
            result = await adapter.analyze_and_adapt(demo_conn, temp_dir)
            output_path = Path(temp_dir)
            assert result.success is True
            assert (output_path / "generators" / "users.py").is_file()

    @pytest.mark.asyncio
    async def test_analyze_and_adapt_phase_times(self, adapter, demo_conn):
        with tempfile.TemporaryDirectory() as temp_dir:
            await adapter.analyze_and_adapt(demo_conn, temp_dir)
            assert len(adapter.phase_times) > 0

    # -- _create_minimal_configs --------------------------------------------

    @pytest.mark.asyncio
    async def test_minimal_configs(self, adapter, demo_schema):
        schema = demo_schema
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
    async def test_write_file_async_bad_path(self, adapter, tmp_path):
        """A file that cannot be written is an error, not a log line."""
        (tmp_path / "blocked").write_text("a file, not a directory")
        with pytest.raises(OSError):
            await adapter._write_file_async(tmp_path / "blocked" / "file.txt", "data")

    # -- _log_phase_times ---------------------------------------------------

    def test_log_phase_times_no_crash(self, adapter):
        adapter.phase_times = {"test_phase": 15.0, "slow_phase": 45.0}
        adapter._log_phase_times()  # Should not raise
