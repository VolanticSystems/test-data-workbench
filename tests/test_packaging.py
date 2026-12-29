"""Checks on release metadata."""

import re
from pathlib import Path

from test_data_workbench import __version__


class TestVersion:

    def test_project_and_package_versions_match(self):
        pyproject = (Path(__file__).parent.parent / "pyproject.toml").read_text(encoding="utf-8")
        declared = re.search(r'^version = "([^"]+)"', pyproject, re.MULTILINE).group(1)
        assert declared == __version__
