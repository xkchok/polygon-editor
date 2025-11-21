import json
import sys
import os
import argparse
import subprocess
import numpy as np
import copy 
import pyqtgraph as pg
from PySide6.QtWidgets import QApplication, QMainWindow, QLabel, QWidget, QVBoxLayout
from PySide6.QtCore import Qt, QTimer
from scipy.spatial import cKDTree
from PIL import Image

# ==========================================
# PART 1: THE GUI EDITOR CLASS
# ==========================================

pg.setConfigOptions(imageAxisOrder='row-major')
pg.setConfigOption('background', 'k')
pg.setConfigOption('foreground', 'w')

class PolygonEditor(QMainWindow):
    def __init__(self, image_path, json_path):
        super().__init__()
        self.json_path = json_path
        self.setWindowTitle(f"Editing: {os.path.basename(image_path)}")
        self.resize(1200, 1000)

        # UI Setup
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(0, 0, 0, 0)

        self.gl_widget = pg.GraphicsLayoutWidget()
        layout.addWidget(self.gl_widget)

        self.info_label = QLabel()
        self.info_label.setStyleSheet("background-color: #333; color: #EEE; padding: 5px; font-weight: bold;")
        self.info_label.setText(
            "CONTROLS: [Drag]: Move | [Hover+Del]: Delete | [Ctrl+Z]: Undo | [Ctrl+Y]: Redo | [Ctrl+S]: Save"
        )
        layout.addWidget(self.info_label)

        self.view_box = self.gl_widget.addViewBox()
        self.view_box.setAspectLocked(True)
        
        # Load Data
        self.load_image(image_path)
        self.load_json(json_path)

        # Graphics Items
        self.img_item = pg.ImageItem(self.img_data)
        self.view_box.addItem(self.img_item)

        self.lines_item = pg.PlotCurveItem(pen=pg.mkPen('g', width=2), connect='finite')
        self.view_box.addItem(self.lines_item)
        
        self.scatter_item = pg.ScatterPlotItem(size=8, pxMode=True)
        self.view_box.addItem(self.scatter_item)

        # State
        self.drag_index = None
        self.hover_index = None
        self.kd_tree = None
        
        self.undo_stack = []
        self.redo_stack = []
        self.max_history = 30
        
        self.rebuild_plot_data()
        self.update_visuals()

        # Events
        self.scene = self.gl_widget.scene()
        self.scene.sigMouseMoved.connect(self.on_mouse_move)
        self.scene.sigMouseClicked.connect(self.on_mouse_click)
        self.view_box.setMouseEnabled(x=True, y=True)

    def load_image(self, path):
        try:
            img = Image.open(path)
            self.img_data = np.array(img)
        except Exception as e:
            print(f"Could not load image: {e}")
            self.img_data = np.zeros((1024, 1024, 3), dtype=np.uint8)

    def load_json(self, path):
        try:
            with open(path, 'r') as f:
                self.data = json.load(f)
        except FileNotFoundError:
            print("JSON not found, creating new.")
            self.data = {"version": "1.0.0", "shapes": []}

        self.polygons = []
        for shape in self.data.get('shapes', []):
            if shape.get('shape_type') == 'polygon':
                self.polygons.append(shape['points'])

    def rebuild_plot_data(self):
        x_list, y_list = [], []
        self.index_map = [] 

        for p_idx, points in enumerate(self.polygons):
            if not points: continue
            for pt_idx, (x, y) in enumerate(points):
                x_list.append(x)
                y_list.append(y)
                self.index_map.append((p_idx, pt_idx))
            
            x_list.append(points[0][0])
            y_list.append(points[0][1])
            self.index_map.append((p_idx, 0))
            
            x_list.append(np.nan)
            y_list.append(np.nan)
            self.index_map.append(None)

        self.x_arr = np.array(x_list)
        self.y_arr = np.array(y_list)
        
        # Rebuild the tree whenever data structure changes
        self.update_kdtree()

    def update_kdtree(self):
        """Builds the spatial index from the CURRENT x_arr/y_arr positions."""
        valid_mask = ~np.isnan(self.x_arr)
        self.valid_indices = np.where(valid_mask)[0]
        
        if len(self.valid_indices) > 0:
            points_stack = np.column_stack((self.x_arr[valid_mask], self.y_arr[valid_mask]))
            self.kd_tree = cKDTree(points_stack)
        else:
            self.kd_tree = None

    def update_visuals(self):
        self.lines_item.setData(self.x_arr, self.y_arr)
        
        valid_mask = ~np.isnan(self.x_arr)
        xs = self.x_arr[valid_mask]
        ys = self.y_arr[valid_mask]
        
        brushes = [pg.mkBrush('r')] * len(xs)
        
        target_idx = self.drag_index if self.drag_index is not None else self.hover_index
        if target_idx is not None:
            found_locs = np.where(self.valid_indices == target_idx)[0]
            if len(found_locs) > 0:
                brushes[found_locs[0]] = pg.mkBrush('c')

        self.scatter_item.setData(x=xs, y=ys, brush=brushes)

    # --- UNDO / REDO ---
    def save_snapshot(self):
        state = copy.deepcopy(self.polygons)
        self.undo_stack.append(state)
        if len(self.undo_stack) > self.max_history:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def perform_undo(self):
        if not self.undo_stack: return
        self.redo_stack.append(copy.deepcopy(self.polygons))
        self.polygons = self.undo_stack.pop()
        self._reset_selection_after_history_change()

    def perform_redo(self):
        if not self.redo_stack: return
        self.undo_stack.append(copy.deepcopy(self.polygons))
        self.polygons = self.redo_stack.pop()
        self._reset_selection_after_history_change()
        
    def _reset_selection_after_history_change(self):
        self.drag_index = None
        self.hover_index = None
        self.view_box.setMouseEnabled(x=True, y=True)
        self.rebuild_plot_data()
        self.update_visuals()

    # --- INPUTS ---
    def keyPressEvent(self, event):
        if event.key() in [Qt.Key_Backspace, Qt.Key_Delete]:
            target = self.drag_index if self.drag_index is not None else self.hover_index
            if target is not None:
                self.save_snapshot()
                self.delete_point(target)
                event.accept()
        elif (event.modifiers() & Qt.ControlModifier) and event.key() == Qt.Key_Z:
            self.perform_undo()
            event.accept()
        elif (event.modifiers() & Qt.ControlModifier) and (event.key() == Qt.Key_Y or (event.modifiers() & Qt.ShiftModifier and event.key() == Qt.Key_Z)):
            self.perform_redo()
            event.accept()
        elif event.modifiers() & Qt.ControlModifier and event.key() == Qt.Key_S:
            self.save_json()
            event.accept()
        elif event.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def delete_point(self, flat_idx):
        poly_idx, pt_idx = self.index_map[flat_idx]
        del self.polygons[poly_idx][pt_idx]
        self._reset_selection_after_history_change()

    def on_mouse_click(self, event):
        if event.button() == Qt.LeftButton:
            if self.drag_index is not None:
                # --- DROP EVENT ---
                self.drag_index = None
                self.view_box.setMouseEnabled(x=True, y=True)
                
                # FIX: Rebuild the search tree now that the point has moved
                self.update_kdtree()
                
                self.update_visuals()
                return
            
            # --- GRAB EVENT ---
            if self.hover_index is not None:
                self.save_snapshot()
                self.drag_index = self.hover_index
                self.view_box.setMouseEnabled(x=False, y=False)
                event.accept()

    def on_mouse_move(self, pos):
        mouse_point = self.view_box.mapSceneToView(pos)
        x, y = mouse_point.x(), mouse_point.y()

        if self.drag_index is not None:
            self.x_arr[self.drag_index] = x
            self.y_arr[self.drag_index] = y
            poly_idx, pt_idx = self.index_map[self.drag_index]
            self.polygons[poly_idx][pt_idx] = [x, y]
            
            # Sync loop
            for i, mapping in enumerate(self.index_map):
                if mapping == (poly_idx, pt_idx):
                    self.x_arr[i] = x
                    self.y_arr[i] = y

            self.update_visuals()
            return

        if self.kd_tree:
            dist, idx_in_valid = self.kd_tree.query([x, y])
            px_size = self.view_box.viewPixelSize()[0]
            
            # Use 15px radius for selection
            if dist < (15 * px_size):
                new_hover = self.valid_indices[idx_in_valid]
                if self.hover_index != new_hover:
                    self.hover_index = new_hover
                    self.update_visuals()
            else:
                if self.hover_index is not None:
                    self.hover_index = None
                    self.update_visuals()

    def save_json(self):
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
        self.info_label.setText(f"SAVED: {os.path.basename(self.json_path)}")
        self.info_label.setStyleSheet("background-color: green; color: white; padding: 5px; font-weight: bold;")
        QTimer.singleShot(2000, lambda: self.info_label.setText("CONTROLS: [Drag]: Move | [Hover+Del]: Delete | [Ctrl+Z]: Undo | [Ctrl+Y]: Redo | [Ctrl+S]: Save"))
        QTimer.singleShot(2000, lambda: self.info_label.setStyleSheet("background-color: #333; color: #EEE; padding: 5px; font-weight: bold;"))


# ==========================================
# PART 2: CLI
# ==========================================

def get_pairs(img_dir, json_dir):
    img_extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.tif', '.tiff'}
    if not os.path.exists(img_dir) or not os.path.exists(json_dir):
        print("Error: Directories not found.")
        sys.exit(1)

    img_files = {os.path.splitext(f)[0]: os.path.join(img_dir, f) for f in os.listdir(img_dir) if os.path.splitext(f)[1].lower() in img_extensions}
    json_files = {os.path.splitext(f)[0]: os.path.join(json_dir, f) for f in os.listdir(json_dir) if f.endswith('.json')}

    common_names = sorted(list(set(img_files.keys()) & set(json_files.keys())))
    return [(img_files[n], json_files[n]) for n in common_names]

def cli_menu(pairs):
    while True:
        os.system('cls' if os.name == 'nt' else 'clear')
        try:
            from art import tprint
            tprint("Polygon Editor")
        except ImportError:
            print("=== POLYGON EDITOR ===")
        
        print("="*50)
        print(f" Found {len(pairs)} Image/JSON pairs")
        print("="*50)
        
        for i, (img, _) in enumerate(pairs):
            print(f" [{i+1}] {os.path.basename(img)}")
            
        print("="*50)
        print(" [q] Quit")
        
        choice = input("\nEnter number to edit: ").strip().lower()
        if choice == 'q': break
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(pairs):
                subprocess.run([sys.executable, __file__, "--edit", pairs[idx][0], pairs[idx][1]])
        except ValueError: pass

if __name__ == '__main__':
    if "--edit" in sys.argv:
        try:
            app = QApplication(sys.argv)
            win = PolygonEditor(sys.argv[sys.argv.index("--edit")+1], sys.argv[sys.argv.index("--edit")+2])
            win.show()
            sys.exit(app.exec())
        except: sys.exit(1)
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument("img_dir"); parser.add_argument("json_dir")
        args = parser.parse_args()
        pairs = get_pairs(args.img_dir, args.json_dir)
        if pairs: cli_menu(pairs)
        else: print("No matching pairs found.")