"""Configuration and constants for the polygon editor."""

import pyqtgraph as pg

# Image extensions supported
IMG_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.bmp', '.tif', '.tiff'}

# Editor settings
MAX_UNDO_HISTORY = 30
HOVER_RADIUS_PX = 15
POINT_SIZE = 8
DRAWING_POINT_SIZE = 10

# Colors
POLYGON_LINE_COLOR = 'g'
POLYGON_LINE_WIDTH = 2
POINT_COLOR = 'r'
HOVER_COLOR = 'c'
DRAWING_COLOR = 'y'

# Status messages
DEFAULT_STATUS = "CONTROLS: [Drag]: Move | [Hover+Del/Backspace]: Delete | [N]: New Polygon | [Ctrl+Z]: Undo | [Ctrl+Y]: Redo | [Ctrl+S]: Save"
DRAW_MODE_STATUS = "DRAW MODE: [Click]: Add Point | [Enter/Right-Click]: Finish | [Del]: Remove Last | [Esc]: Cancel"

# Styles
STYLE_DEFAULT = "background-color: #333; color: #EEE; padding: 5px; font-weight: bold;"
STYLE_DRAW_MODE = "background-color: #855; color: #FFF; padding: 5px; font-weight: bold;"
STYLE_SUCCESS = "background-color: #585; color: #FFF; padding: 5px; font-weight: bold;"
STYLE_ERROR = "background-color: #a55; color: #FFF; padding: 5px; font-weight: bold;"
STYLE_SAVED = "background-color: green; color: white; padding: 5px; font-weight: bold;"


def setup_pyqtgraph():
    """Configure pyqtgraph global settings."""
    pg.setConfigOptions(imageAxisOrder='row-major')
    pg.setConfigOption('background', 'k')
    pg.setConfigOption('foreground', 'w')

