"""Polygon Editor - Interactive polygon annotation tool.

A GUI tool for editing polygon annotations on images,
compatible with LabelMe JSON format.
"""

from .editor import PolygonEditor
from .cli import get_pairs, cli_menu
from .config import setup_pyqtgraph

__version__ = "1.0.0"
__all__ = ["PolygonEditor", "get_pairs", "cli_menu", "setup_pyqtgraph"]

