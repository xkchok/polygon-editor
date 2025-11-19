import json
import sys
import argparse
import numpy as np
import pyqtgraph as pg
from PyQt5.QtWidgets import QApplication, QMainWindow, QMessageBox, QLabel, QWidget, QVBoxLayout
from PyQt5.QtCore import Qt
from scipy.spatial import cKDTree
from PIL import Image

# --- Configuration ---
pg.setConfigOptions(imageAxisOrder='row-major')
pg.setConfigOption('background', 'k')
pg.setConfigOption('foreground', 'w')

class PolygonEditor(QMainWindow):
    def __init__(self, image_path, json_path):
        super().__init__()
        self.json_path = json_path
        self.setWindowTitle(f"Polygon Editor - {json_path}")
        self.resize(1200, 1000)

        # --- 1. UI Setup ---
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(0, 0, 0, 0)

        # Graphics Layout
        self.gl_widget = pg.GraphicsLayoutWidget()
        layout.addWidget(self.gl_widget)

        # Instructions Label (Status Bar style)
        self.info_label = QLabel()
        self.info_label.setStyleSheet("background-color: #333; color: #EEE; padding: 5px; font-weight: bold;")
        self.info_label.setText(
            "CONTROLS:  [Left Click+Drag]: Move Point  |  [Hover + Del]: Delete Point  |  [Right Click]: Save JSON  |  [Wheel]: Zoom"
        )
        layout.addWidget(self.info_label)

        # ViewBox Setup
        self.view_box = self.gl_widget.addViewBox()
        self.view_box.setAspectLocked(True)
        
        # --- 2. Load Data ---
        self.load_image(image_path)
        self.load_json(json_path)

        # Image Item
        self.img_item = pg.ImageItem(self.img_data)
        self.view_box.addItem(self.img_item)

        # --- 3. Batch Rendering Items ---
        # Lines
        self.lines_item = pg.PlotCurveItem(pen=pg.mkPen('g', width=2), connect='finite')
        self.view_box.addItem(self.lines_item)
        
        # Points (Scatter)
        # We use 'symbolBrush' array to change colors dynamically
        self.scatter_item = pg.ScatterPlotItem(size=8, pxMode=True)
        self.view_box.addItem(self.scatter_item)

        # --- 4. State Management ---
        self.drag_index = None   # Index of point currently being dragged
        self.hover_index = None  # Index of point currently under mouse
        self.kd_tree = None      # Spatial index
        
        # Initial Build
        self.rebuild_plot_data()
        self.update_visuals()

        # --- 5. Event Connections ---
        self.scene = self.gl_widget.scene()
        self.scene.sigMouseMoved.connect(self.on_mouse_move)
        self.scene.sigMouseClicked.connect(self.on_mouse_click)
        
        # Intercept ViewBox mouse events to prevent panning while dragging
        self.view_box.setMouseEnabled(x=True, y=True)

    def load_image(self, path):
        try:
            img = Image.open(path)
            self.img_data = np.array(img)
        except FileNotFoundError:
            print(f"Error: Image {path} not found. Using black background.")
            self.img_data = np.zeros((5120, 5120, 3), dtype=np.uint8)

    def load_json(self, path):
        try:
            with open(path, 'r') as f:
                self.data = json.load(f)
        except FileNotFoundError:
            print(f"Error: JSON {path} not found. Creating empty structure.")
            self.data = {"version": "1.0.0", "shapes": []}

        self.polygons = []
        # We store direct references to the lists in the JSON object
        for shape in self.data.get('shapes', []):
            if shape.get('shape_type') == 'polygon':
                self.polygons.append(shape['points'])

    def rebuild_plot_data(self):
        """
        Flatten all polygons into single arrays for batch rendering.
        Also builds the index map to trace points back to JSON.
        """
        x_list, y_list = [], []
        self.index_map = [] # Maps flat_index -> (poly_idx, pt_idx)

        for p_idx, points in enumerate(self.polygons):
            if not points: continue
            
            # Add vertices
            for pt_idx, (x, y) in enumerate(points):
                x_list.append(x)
                y_list.append(y)
                self.index_map.append((p_idx, pt_idx))
            
            # Close loop visually
            x_list.append(points[0][0])
            y_list.append(points[0][1])
            self.index_map.append((p_idx, 0))
            
            # NaN separator for GPU to break the line
            x_list.append(np.nan)
            y_list.append(np.nan)
            self.index_map.append(None)

        self.x_arr = np.array(x_list)
        self.y_arr = np.array(y_list)
        
        # Rebuild KDTree
        valid_mask = ~np.isnan(self.x_arr)
        self.valid_indices = np.where(valid_mask)[0]
        
        if len(self.valid_indices) > 0:
            points_stack = np.column_stack((self.x_arr[valid_mask], self.y_arr[valid_mask]))
            self.kd_tree = cKDTree(points_stack)
        else:
            self.kd_tree = None

    def update_visuals(self):
        """Updates the lines and scatter plot positions/colors"""
        # Update Lines
        self.lines_item.setData(self.x_arr, self.y_arr)
        
        # Update Points
        valid_mask = ~np.isnan(self.x_arr)
        xs = self.x_arr[valid_mask]
        ys = self.y_arr[valid_mask]
        
        # Create color array: Red by default, Cyan if hovered/dragged
        # 'r' = (255, 0, 0), 'c' = (0, 255, 255)
        brushes = [pg.mkBrush('r')] * len(xs)
        
        # Logic to highlight the specific point
        target_idx = self.drag_index if self.drag_index is not None else self.hover_index
        
        if target_idx is not None:
            # We need to map the flat index (which includes NaNs) to the compressed valid index
            # This is a bit tricky. A simpler way for PyqtGraph scatter is to just 
            # replot the single highlighted point on top, but let's color the array.
            
            # Find where target_idx is in valid_indices
            # np.searchsorted is fast, but indices are sorted, so:
            found_locs = np.where(self.valid_indices == target_idx)[0]
            if len(found_locs) > 0:
                loc = found_locs[0]
                brushes[loc] = pg.mkBrush('c') # Cyan for highlight

        self.scatter_item.setData(x=xs, y=ys, brush=brushes)

    # --- INPUT HANDLING ---

    def keyPressEvent(self, event):
        # Delete Point Logic
        if event.key() in [Qt.Key_Backspace, Qt.Key_Delete]:
            target = self.drag_index if self.drag_index is not None else self.hover_index
            
            if target is not None:
                self.delete_point(target)
                event.accept()
        else:
            super().keyPressEvent(event)

    def delete_point(self, flat_idx):
        poly_idx, pt_idx = self.index_map[flat_idx]
        
        # Remove from data source
        # Handle edge case: don't leave a polygon with 0 points? 
        # For now, standard python del is fine.
        del self.polygons[poly_idx][pt_idx]
        
        print(f"Deleted point {pt_idx} from polygon {poly_idx}")
        
        # Reset states
        self.drag_index = None
        self.hover_index = None
        self.view_box.setMouseEnabled(x=True, y=True)
        
        # We MUST rebuild indices because the array shifted
        self.rebuild_plot_data()
        self.update_visuals()

    def on_mouse_click(self, event):
        if event.button() == Qt.RightButton:
            self.save_json()
            return

        if event.button() == Qt.LeftButton:
            if self.drag_index is not None:
                # Drop point
                self.drag_index = None
                self.view_box.setMouseEnabled(x=True, y=True)
                # No need to rebuild tree, coordinates changed but structure didn't
                # But we do want to refresh colors
                self.update_visuals()
                return

            # Try to Grab
            if self.hover_index is not None:
                self.drag_index = self.hover_index
                self.view_box.setMouseEnabled(x=False, y=False) # Lock view
                event.accept()

    def on_mouse_move(self, pos):
        # Convert scene pos to image pos
        mouse_point = self.view_box.mapSceneToView(pos)
        x, y = mouse_point.x(), mouse_point.y()

        # --- CASE 1: DRAGGING ---
        if self.drag_index is not None:
            # Update Data
            self.x_arr[self.drag_index] = x
            self.y_arr[self.drag_index] = y
            
            # Sync JSON
            poly_idx, pt_idx = self.index_map[self.drag_index]
            self.polygons[poly_idx][pt_idx] = [x, y]
            
            # Sync Loop Closure (start/end points)
            for i, mapping in enumerate(self.index_map):
                if mapping == (poly_idx, pt_idx):
                    self.x_arr[i] = x
                    self.y_arr[i] = y

            self.update_visuals()
            return

        # --- CASE 2: HOVERING ---
        # Only query if we have a tree
        if self.kd_tree:
            dist, idx_in_valid = self.kd_tree.query([x, y])
            
            # Dynamic Threshold based on zoom level
            px_size = self.view_box.viewPixelSize()[0]
            threshold = 15 * px_size 

            if dist < threshold:
                new_hover = self.valid_indices[idx_in_valid]
                if self.hover_index != new_hover:
                    self.hover_index = new_hover
                    self.update_visuals() # Update color to Cyan
            else:
                if self.hover_index is not None:
                    self.hover_index = None
                    self.update_visuals() # Reset color to Red

    def save_json(self):
        with open(self.json_path, 'w') as f:
            json.dump(self.data, f, indent=2)
        print(f"Successfully saved to {self.json_path}")
        # Flash status label
        original_text = self.info_label.text()
        self.info_label.setText(f"SAVED TO {self.json_path}!")
        self.info_label.setStyleSheet("background-color: green; color: white; padding: 5px; font-weight: bold;")
        # Restore after 2 seconds (using simple timer or just leave it)
        pg.QtCore.QTimer.singleShot(2000, lambda: self._reset_label(original_text))

    def _reset_label(self, text):
        self.info_label.setText(text)
        self.info_label.setStyleSheet("background-color: #333; color: #EEE; padding: 5px; font-weight: bold;")

# --- MAIN EXECUTION ---
if __name__ == '__main__':
    # Argument Parsing
    parser = argparse.ArgumentParser(description="High Performance Polygon Editor")
    parser.add_argument("image", help="Path to the image file")
    parser.add_argument("json", help="Path to the annotation JSON file")
    args = parser.parse_args()

    app = QApplication(sys.argv)
    
    window = PolygonEditor(args.image, args.json)
    window.show()
    
    sys.exit(app.exec_())