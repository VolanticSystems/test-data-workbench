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

    # -- _write_file_async --------------------------------------------------

    # -- _log_phase_times ---------------------------------------------------
