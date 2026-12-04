"""Sphinx configuration for the local workspace documentation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

project = "Remote Ethnography Research Workspace"
extensions = ["sphinx.ext.autodoc", "sphinx.ext.napoleon"]
autodoc_typehints = "none"
autodoc_default_options = {"member-order": "bysource"}
html_theme = "furo"
exclude_patterns = ["_build"]
