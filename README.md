# Polygon Editor

An interactive GUI tool for editing polygon annotations on images. Compatible with LabelMe JSON format.

## Why This Tool?

**LabelMe struggles with large annotations.** When working with images containing hundreds of thousands of points (e.g., dense segmentation masks, complex boundaries), LabelMe becomes sluggish or completely unusable.

This lightweight editor was built specifically to handle these cases:

- **Optimized rendering** — Uses pyqtgraph with efficient NumPy arrays instead of Qt's native graphics items
- **Spatial indexing** — KD-tree based point lookup for instant hover detection even with massive point counts  
- **Minimal overhead** — No heavy UI frameworks, just the essentials for polygon editing
- **Batch workflow** — CLI menu for quickly iterating through many annotation files

If you're annotating high-resolution images or dealing with extremely detailed polygons, this tool will handle it where LabelMe won't.

## Features

- **Move points** — Drag polygon vertices to adjust shapes
- **Delete points** — Remove individual vertices from polygons
- **Draw new polygons** — Create new polygon annotations with custom labels
- **Undo/Redo** — Full history support for all editing operations
- **Live preview** — See polygon shape in real-time while drawing

## Installation

Requires Python >=3.10. Install dependencies with:

```bash
uv sync
```

## Usage

### CLI Menu Mode

Browse and select files from directories:

```bash
python -m polygon_editor <image_directory> <json_directory>
```

This opens an interactive menu listing all image/JSON pairs found in the directories.

### Direct Edit Mode

Open a specific image and annotation file directly:

```bash
python -m polygon_editor --edit <image_path> <json_path>
```

### Programmatic Usage

```python
from PySide6.QtWidgets import QApplication
from polygon_editor import PolygonEditor, setup_pyqtgraph

setup_pyqtgraph()
app = QApplication([])
editor = PolygonEditor("image.png", "annotations.json")
editor.show()
app.exec()
```

## Controls

### Normal Mode

| Key/Action | Function |
|------------|----------|
| **Drag** | Move polygon vertex |
| **Hover + Delete/Backspace** | Delete hovered point |
| **N** | Enter draw mode (new polygon) |
| **Ctrl+Z** | Undo |
| **Ctrl+Y** | Redo |
| **Ctrl+S** | Save to JSON |
| **Escape** | Close editor |

### Draw Mode

| Key/Action | Function |
|------------|----------|
| **Left Click** | Add point to polygon |
| **Right Click / Enter** | Finish polygon (prompts for label) |
| **Delete/Backspace** | Remove last point |
| **Escape** | Cancel drawing |

## File Format

Uses LabelMe-compatible JSON format:

```json
{
  "version": "1.0.0",
  "shapes": [
    {
      "label": "object_name",
      "points": [[x1, y1], [x2, y2], ...],
      "shape_type": "polygon",
      "group_id": null,
      "description": "",
      "flags": {},
      "mask": null
    }
  ]
}
```

## Supported Image Formats

- JPEG (.jpg, .jpeg)
- PNG (.png)
- BMP (.bmp)
- TIFF (.tif, .tiff)

## Project Structure

```
polygon_editor/
├── __init__.py      # Package exports
├── __main__.py      # Entry point
├── editor.py        # Main PolygonEditor GUI class
├── cli.py           # CLI menu functions
└── config.py        # Settings and constants
```

## License

MIT
