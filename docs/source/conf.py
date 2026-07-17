# Configuration file for the Sphinx documentation builder.
# https://www.sphinx-doc.org/en/master/usage/configuration.html

import os
import sys
from importlib.metadata import version as _pkg_version

# Make the package importable for autodoc (src layout).
sys.path.insert(0, os.path.abspath("../../src"))

project = "Test Data Workbench"
copyright = "2026, Volantic Systems"
author = "Volantic Systems"

try:
    release = _pkg_version("test-data-workbench")
except Exception:
    release = "1.0.0"
version = release

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
    "sphinx.ext.intersphinx",
    "sphinx_copybutton",
    "sphinx_design",
    "sphinxcontrib.mermaid",
    "myst_parser",
]

templates_path = ["_templates"]
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]
language = "en"

# -- HTML output -------------------------------------------------------------

html_theme = "furo"
html_static_path = ["_static"]
html_title = "Test Data Workbench"

html_theme_options = {
    "source_repository": "https://github.com/VolanticSystems/test-data-workbench/",
    "source_branch": "main",
    "source_directory": "docs/source/",
    "footer_icons": [
        {
            "name": "GitHub",
            "url": "https://github.com/VolanticSystems/test-data-workbench",
            "html": "",
            "class": "fa-brands fa-github",
        },
    ],
}

# -- autodoc / napoleon ------------------------------------------------------

autodoc_default_options = {
    "members": True,
    "member-order": "bysource",
    "undoc-members": True,
    "exclude-members": "__weakref__",
}
autodoc_mock_imports = []
napoleon_google_docstring = True
napoleon_numpy_docstring = True
napoleon_use_param = True
napoleon_use_rtype = True

# -- intersphinx -------------------------------------------------------------

intersphinx_mapping = {
    "python": ("https://docs.python.org/3/", None),
    "sqlalchemy": ("https://docs.sqlalchemy.org/en/20/", None),
    "pydantic": ("https://docs.pydantic.dev/latest/", None),
}

# -- copybutton --------------------------------------------------------------

copybutton_prompt_text = r">>> |\.\.\. |\$ "
copybutton_prompt_is_regexp = True

# -- MyST --------------------------------------------------------------------

myst_enable_extensions = ["deflist", "colon_fence"]
source_suffix = {".rst": "restructuredtext", ".md": "markdown"}
