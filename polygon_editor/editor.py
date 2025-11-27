"""Main PolygonEditor GUI class."""

import json
import os
import copy
import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import QMainWindow, QLabel, QWidget, QVBoxLayout, QInputDialog
from PySide6.QtCore import Qt, QTimer, QEvent
from scipy.spatial import cKDTree
from PIL import Image

from . import config


class PolygonEditor(QMainWindow):
    """Interactive polygon annotation editor."""
    
    def __init__(self, image_path, json_path):
        super().__init__()
        self.json_path = json_path
        self.setWindowTitle(f"Editing: {os.path.basename(image_path)}")
        self.resize(1200, 1000)

        self._setup_ui()
        self._load_data(image_path, json_path)
        self._setup_graphics()
        self._setup_state()
        self._setup_events()

    def _setup_ui(self):
        """Initialize UI components."""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(0, 0, 0, 0)

        self.gl_widget = pg.GraphicsLayoutWidget()
        layout.addWidget(self.gl_widget)

        self.info_label = QLabel()
        self.info_label.setStyleSheet(config.STYLE_DEFAULT)
        self.info_label.setText(config.DEFAULT_STATUS)
        layout.addWidget(self.info_label)

        self.view_box = self.gl_widget.addViewBox()
        self.view_box.setAspectLocked(True)

    def _load_data(self, image_path, json_path):
        """Load image and JSON annotation data."""
        # Load image
        try:
            img = Image.open(image_path)
            self.img_data = np.array(img)
        except Exception as e:
            print(f"Could not load image: {e}")
            self.img_data = np.zeros((1024, 1024, 3), dtype=np.uint8)

        # Load JSON
        try:
            with open(json_path, 'r') as f:
                self.data = json.load(f)
        except FileNotFoundError:
            print("JSON not found, creating new.")
            self.data = {"version": "1.0.0", "shapes": []}

        self.polygons = []
        for shape in self.data.get('shapes', []):
            if shape.get('shape_type') == 'polygon':
                self.polygons.append(shape['points'])

    def _setup_graphics(self):
        """Initialize graphics items."""
        self.img_item = pg.ImageItem(self.img_data)
        self.view_box.addItem(self.img_item)

        self.lines_item = pg.PlotCurveItem(
            pen=pg.mkPen(config.POLYGON_LINE_COLOR, width=config.POLYGON_LINE_WIDTH),
            connect='finite'
        )
        self.view_box.addItem(self.lines_item)

        self.scatter_item = pg.ScatterPlotItem(size=config.POINT_SIZE, pxMode=True)
        self.view_box.addItem(self.scatter_item)

        # Drawing mode graphics
        self.drawing_line = pg.PlotCurveItem(
            pen=pg.mkPen(config.DRAWING_COLOR, width=2, style=Qt.DashLine),
            connect='all'
        )
        self.drawing_scatter = pg.ScatterPlotItem(
            size=config.DRAWING_POINT_SIZE,
            brush=pg.mkBrush(config.DRAWING_COLOR),
            pxMode=True
        )
        self.view_box.addItem(self.drawing_line)
        self.view_box.addItem(self.drawing_scatter)

    def _setup_state(self):
        """Initialize editor state."""
        self.drag_index = None
        self.hover_index = None
        self.kd_tree = None

        self.undo_stack = []
        self.redo_stack = []

        self.drawing_mode = False
        self.current_drawing = []

        self.rebuild_plot_data()
        self.update_visuals()

    def _setup_events(self):
        """Connect event handlers."""
        self.scene = self.gl_widget.scene()
        self.scene.sigMouseMoved.connect(self.on_mouse_move)
        self.scene.sigMouseClicked.connect(self.on_mouse_click)
        self.view_box.setMouseEnabled(x=True, y=True)
        self.gl_widget.installEventFilter(self)

    # --- DATA MANAGEMENT ---
    def rebuild_plot_data(self):
        """Rebuild arrays for plotting from polygon data."""
        x_list, y_list = [], []
        self.index_map = []

        for p_idx, points in enumerate(self.polygons):
            if not points:
                continue
            for pt_idx, (x, y) in enumerate(points):
                x_list.append(x)
                y_list.append(y)
                self.index_map.append((p_idx, pt_idx))

            # Close polygon
            x_list.append(points[0][0])
            y_list.append(points[0][1])
            self.index_map.append((p_idx, 0))

            # Separator
            x_list.append(np.nan)
            y_list.append(np.nan)
            self.index_map.append(None)

        self.x_arr = np.array(x_list)
        self.y_arr = np.array(y_list)
        self.update_kdtree()

    def update_kdtree(self):
        """Build spatial index from current positions."""
        valid_mask = ~np.isnan(self.x_arr)
        self.valid_indices = np.where(valid_mask)[0]

        if len(self.valid_indices) > 0:
            points_stack = np.column_stack((self.x_arr[valid_mask], self.y_arr[valid_mask]))
            self.kd_tree = cKDTree(points_stack)
        else:
            self.kd_tree = None

    def update_visuals(self):
        """Update visual display of polygons."""
        self.lines_item.setData(self.x_arr, self.y_arr)

        valid_mask = ~np.isnan(self.x_arr)
        xs = self.x_arr[valid_mask]
        ys = self.y_arr[valid_mask]

        brushes = [pg.mkBrush(config.POINT_COLOR)] * len(xs)

        target_idx = self.drag_index if self.drag_index is not None else self.hover_index
        if target_idx is not None:
            found_locs = np.where(self.valid_indices == target_idx)[0]
            if len(found_locs) > 0:
                brushes[found_locs[0]] = pg.mkBrush(config.HOVER_COLOR)

        self.scatter_item.setData(x=xs, y=ys, brush=brushes)

    # --- UNDO / REDO ---
    def save_snapshot(self):
        """Save current state to undo stack."""
        state = copy.deepcopy(self.polygons)
        self.undo_stack.append(state)
        if len(self.undo_stack) > config.MAX_UNDO_HISTORY:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def perform_undo(self):
        """Undo last action."""
        if not self.undo_stack:
            return
        self.redo_stack.append(copy.deepcopy(self.polygons))
        self.polygons = self.undo_stack.pop()
        self._reset_selection_after_history_change()

    def perform_redo(self):
        """Redo last undone action."""
        if not self.redo_stack:
            return
        self.undo_stack.append(copy.deepcopy(self.polygons))
        self.polygons = self.redo_stack.pop()
        self._reset_selection_after_history_change()

    def _reset_selection_after_history_change(self):
        """Reset selection state after undo/redo."""
        self.drag_index = None
        self.hover_index = None
        self.view_box.setMouseEnabled(x=True, y=True)
        self.rebuild_plot_data()
        self.update_visuals()

    # --- INPUT HANDLING ---
    def eventFilter(self, obj, event):
        """Catch Backspace before pyqtgraph consumes it."""
        if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Backspace:
            self.keyPressEvent(event)
            return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        """Handle keyboard input."""
        if event.key() in [Qt.Key_Backspace, Qt.Key_Delete]:
            self._handle_delete_key()
            event.accept()
        elif event.modifiers() & Qt.ControlModifier and event.key() == Qt.Key_Z:
            self.perform_undo()
            event.accept()
        elif event.modifiers() & Qt.ControlModifier and event.key() in [Qt.Key_Y, Qt.Key_Z]:
            if event.key() == Qt.Key_Y or (event.modifiers() & Qt.ShiftModifier):
                self.perform_redo()
            event.accept()
        elif event.modifiers() & Qt.ControlModifier and event.key() == Qt.Key_S:
            self.save_json()
            event.accept()
        elif event.key() == Qt.Key_N and not self.drawing_mode:
            self.start_drawing_mode()
            event.accept()
        elif event.key() in [Qt.Key_Return, Qt.Key_Enter] and self.drawing_mode:
            self.finish_drawing()
            event.accept()
        elif event.key() == Qt.Key_Escape:
            if self.drawing_mode:
                self.cancel_drawing()
            else:
                self.close()
            event.accept()
        else:
            super().keyPressEvent(event)

    def _handle_delete_key(self):
        """Handle delete/backspace key press."""
        if self.drawing_mode:
            if self.current_drawing:
                self.current_drawing.pop()
                self.update_drawing_visuals()
        else:
            target = self.drag_index if self.drag_index is not None else self.hover_index
            if target is not None:
                self.save_snapshot()
                self.delete_point(target)

    def delete_point(self, flat_idx):
        """Delete a point from a polygon."""
        poly_idx, pt_idx = self.index_map[flat_idx]
        del self.polygons[poly_idx][pt_idx]

        if len(self.polygons[poly_idx]) < 3:
            self._remove_polygon(poly_idx)
            self._show_status("Polygon removed (too few points)", config.STYLE_ERROR)
        
        self._reset_selection_after_history_change()

    def _remove_polygon(self, poly_idx):
        """Remove a polygon from working list and data structure."""
        del self.polygons[poly_idx]

        shape_count = 0
        for i, shape in enumerate(self.data.get('shapes', [])):
            if shape.get('shape_type') == 'polygon':
                if shape_count == poly_idx:
                    del self.data['shapes'][i]
                    break
                shape_count += 1

    # --- DRAWING MODE ---
    def start_drawing_mode(self):
        """Enter polygon drawing mode."""
        self.drawing_mode = True
        self.current_drawing = []
        self.drag_index = None
        self.hover_index = None
        self.info_label.setText(config.DRAW_MODE_STATUS)
        self.info_label.setStyleSheet(config.STYLE_DRAW_MODE)
        self.update_drawing_visuals()
        self.update_visuals()

    def cancel_drawing(self):
        """Cancel drawing and exit draw mode."""
        self.drawing_mode = False
        self.current_drawing = []
        self.info_label.setText(config.DEFAULT_STATUS)
        self.info_label.setStyleSheet(config.STYLE_DEFAULT)
        self.update_drawing_visuals()

    def finish_drawing(self):
        """Complete polygon drawing."""
        if len(self.current_drawing) < 3:
            self._show_status("Need at least 3 points to create polygon!", config.STYLE_ERROR,
                            reset_text=config.DRAW_MODE_STATUS, reset_style=config.STYLE_DRAW_MODE)
            return

        label, ok = QInputDialog.getText(self, "New Polygon", "Enter label name:", text="polygon")
        if not ok:
            return
        label = label.strip() or "polygon"

        self.save_snapshot()
        new_polygon = [list(pt) for pt in self.current_drawing]
        self.polygons.append(new_polygon)

        new_shape = {
            "label": label,
            "points": new_polygon,
            "group_id": None,
            "description": "",
            "shape_type": "polygon",
            "flags": {},
            "mask": None
        }
        self.data.setdefault('shapes', []).append(new_shape)

        self.rebuild_plot_data()
        self._show_status(f"Added '{label}' polygon with {len(new_polygon)} points", config.STYLE_SUCCESS)

        self.drawing_mode = False
        self.current_drawing = []
        self.update_drawing_visuals()
        self.update_visuals()

    def update_drawing_visuals(self, mouse_x=None, mouse_y=None):
        """Update drawing preview visuals."""
        if self.current_drawing:
            xs = [p[0] for p in self.current_drawing]
            ys = [p[1] for p in self.current_drawing]
            self.drawing_scatter.setData(x=xs, y=ys)

            line_xs = xs[:]
            line_ys = ys[:]

            if mouse_x is not None and mouse_y is not None:
                line_xs.append(mouse_x)
                line_ys.append(mouse_y)

            if len(line_xs) > 1:
                line_xs.append(xs[0])
                line_ys.append(ys[0])
                self.drawing_line.setData(line_xs, line_ys)
            else:
                self.drawing_line.setData([], [])
        else:
            self.drawing_scatter.setData([], [])
            self.drawing_line.setData([], [])

    # --- MOUSE HANDLING ---
    def on_mouse_click(self, event):
        """Handle mouse click events."""
        if self.drawing_mode:
            pos = event.scenePos()
            mouse_point = self.view_box.mapSceneToView(pos)
            x, y = mouse_point.x(), mouse_point.y()

            if event.button() == Qt.LeftButton:
                self.current_drawing.append([x, y])
                self.update_drawing_visuals()
                event.accept()
                return
            elif event.button() == Qt.RightButton:
                self.finish_drawing()
                event.accept()
                return

        if event.button() == Qt.LeftButton:
            if self.drag_index is not None:
                # Drop
                self.drag_index = None
                self.view_box.setMouseEnabled(x=True, y=True)
                self.update_kdtree()
                self.update_visuals()
                return

            # Grab
            if self.hover_index is not None:
                self.save_snapshot()
                self.drag_index = self.hover_index
                self.view_box.setMouseEnabled(x=False, y=False)
                event.accept()

    def on_mouse_move(self, pos):
        """Handle mouse move events."""
        mouse_point = self.view_box.mapSceneToView(pos)
        x, y = mouse_point.x(), mouse_point.y()

        if self.drawing_mode and self.current_drawing:
            self.update_drawing_visuals(x, y)
            return

        if self.drag_index is not None:
            self.x_arr[self.drag_index] = x
            self.y_arr[self.drag_index] = y
            poly_idx, pt_idx = self.index_map[self.drag_index]
            self.polygons[poly_idx][pt_idx] = [x, y]

            for i, mapping in enumerate(self.index_map):
                if mapping == (poly_idx, pt_idx):
                    self.x_arr[i] = x
                    self.y_arr[i] = y

            self.update_visuals()
            return

        if self.kd_tree:
            dist, idx_in_valid = self.kd_tree.query([x, y])
            px_size = self.view_box.viewPixelSize()[0]

            if dist < (config.HOVER_RADIUS_PX * px_size):
                new_hover = self.valid_indices[idx_in_valid]
                if self.hover_index != new_hover:
                    self.hover_index = new_hover
                    self.update_visuals()
            else:
                if self.hover_index is not None:
                    self.hover_index = None
                    self.update_visuals()

    # --- FILE OPERATIONS ---
    def save_json(self):
        """Save annotations to JSON file."""
        poly_iter = iter(self.polygons)
        for shape in self.data.get('shapes', []):
            if shape.get('shape_type') == 'polygon':
                try:
                    shape['points'] = next(poly_iter)
                except StopIteration:
                    pass

        with open(self.json_path, 'w') as f:
            json.dump(self.data, f, indent=2)
        
        print(f"Saved to {os.path.basename(self.json_path)}")
        self._show_status(f"SAVED: {os.path.basename(self.json_path)}", config.STYLE_SAVED)

    # --- HELPERS ---
    def _show_status(self, message, style, reset_text=None, reset_style=None, timeout=2000):
        """Show a temporary status message."""
        self.info_label.setText(message)
        self.info_label.setStyleSheet(style)
        
        reset_text = reset_text or config.DEFAULT_STATUS
        reset_style = reset_style or config.STYLE_DEFAULT
        QTimer.singleShot(timeout, lambda: self.info_label.setText(reset_text))
        QTimer.singleShot(timeout, lambda: self.info_label.setStyleSheet(reset_style))

