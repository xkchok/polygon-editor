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
try:
    from art import tprint
except ImportError:
    # Fallback if art library isn't installed
    def tprint(text): print(text)

# ==========================================
# PART 1: THE GUI EDITOR CLASS
# ==========================================

# Configuration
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
        
        # --- UNDO / REDO STATE ---
        self.undo_stack = []
        self.redo_stack = []
        self.max_history = 30  # Limit to last 30 actions to prevent memory issues
        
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
            
            # Close loop
            x_list.append(points[0][0])
            y_list.append(points[0][1])
            self.index_map.append((p_idx, 0))
            
            # NaN separator
            x_list.append(np.nan)
            y_list.append(np.nan)
            self.index_map.append(None)

        self.x_arr = np.array(x_list)
        self.y_arr = np.array(y_list)
        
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

    # --- UNDO / REDO LOGIC ---
    def save_snapshot(self):
        """Saves the current state of polygons to the undo stack."""
        # Deep copy is essential here because list of lists is mutable
        state = copy.deepcopy(self.polygons)
        self.undo_stack.append(state)
        
        # Enforce History Limit
        if len(self.undo_stack) > self.max_history:
            self.undo_stack.pop(0)
            
        # Clear redo stack because we branched off into a new timeline
        self.redo_stack.clear()

    def perform_undo(self):
        if not self.undo_stack:
            print("Nothing to undo.")
            return

        # Save current state to redo stack before reverting
        current_state = copy.deepcopy(self.polygons)
        self.redo_stack.append(current_state)

        # Pop previous state
        prev_state = self.undo_stack.pop()
        self.polygons = prev_state
        
        # Reset selection states
        self.drag_index = None
        self.hover_index = None
        self.view_box.setMouseEnabled(x=True, y=True)

        # Refresh
        self.rebuild_plot_data()
        self.update_visuals()
        print("Undone.")

    def perform_redo(self):
        if not self.redo_stack:
            print("Nothing to redo.")
            return

        # Save current state to undo stack
        current_state = copy.deepcopy(self.polygons)
        self.undo_stack.append(current_state)

        # Pop future state
        next_state = self.redo_stack.pop()
        self.polygons = next_state
        
        # Reset selection
        self.drag_index = None
        self.hover_index = None
        self.view_box.setMouseEnabled(x=True, y=True)

        # Refresh
        self.rebuild_plot_data()
        self.update_visuals()
        print("Redone.")

    # --- INPUT HANDLING ---
    def keyPressEvent(self, event):
        # DELETE
        if event.key() in [Qt.Key_Backspace, Qt.Key_Delete]:
            target = self.drag_index if self.drag_index is not None else self.hover_index
            if target is not None:
                self.save_snapshot() # <--- SAVE STATE
                self.delete_point(target)
                event.accept()
        
        # UNDO (Ctrl + Z)
        elif (event.modifiers() & Qt.ControlModifier) and event.key() == Qt.Key_Z:
            self.perform_undo()
            event.accept()

        # REDO (Ctrl + Y) or (Ctrl + Shift + Z)
        elif (event.modifiers() & Qt.ControlModifier) and \
             (event.key() == Qt.Key_Y or (event.modifiers() & Qt.ShiftModifier and event.key() == Qt.Key_Z)):
            self.perform_redo()
            event.accept()

        # SAVE (Ctrl + S)
        elif event.modifiers() & Qt.ControlModifier and event.key() == Qt.Key_S:
            self.save_json()
            event.accept()
            
        # EXIT
        elif event.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def delete_point(self, flat_idx):
        poly_idx, pt_idx = self.index_map[flat_idx]
        del self.polygons[poly_idx][pt_idx]
        self.drag_index = None
        self.hover_index = None
        self.view_box.setMouseEnabled(x=True, y=True)
        self.rebuild_plot_data()
        self.update_visuals()

    def on_mouse_click(self, event):
        if event.button() == Qt.LeftButton:
            if self.drag_index is not None:
                # Drop
                self.drag_index = None
                self.view_box.setMouseEnabled(x=True, y=True)
                self.update_visuals()
                return
            
            # Grab
            if self.hover_index is not None:
                self.save_snapshot() # <--- SAVE STATE BEFORE MODIFICATION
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
        # Update source dict
        # We need to be careful: self.polygons stores the lists, 
        # but if we undid/redid, we replaced the lists with new objects.
        # We must sync self.data['shapes'] to point to the current self.polygons
        
        # Reconstruct shapes list in data
        new_shapes = []
        # Assuming order didn't change for this simple editor (no add/remove polygons, only points)
        # If you deleted points, self.polygons structure is still valid
        
        # Simple syncing strategy:
        # Since self.polygons is just a list of list of points, we can rebuild the JSON structure
        # mapping 1:1 if we assume no polygons were deleted entirely.
        
        # Robust way: Clear old points, insert new ones
        current_shapes_idx = 0
        
        # We need to map our current self.polygons back into self.data['shapes']
        # This is slightly complex if we want to preserve other tags in JSON.
        # Strategy: Iterate over existing json shapes, if it's a polygon, take from self.polygons
        
        poly_iter = iter(self.polygons)
        for shape in self.data.get('shapes', []):
            if shape.get('shape_type') == 'polygon':
                try:
                    shape['points'] = next(poly_iter)
                except StopIteration:
                    # Should not happen unless logic error
                    pass
        
        with open(self.json_path, 'w') as f:
            json.dump(self.data, f, indent=2)
        print(f"Saved to {os.path.basename(self.json_path)}")
        self.info_label.setText(f"SAVED: {os.path.basename(self.json_path)}")
        self.info_label.setStyleSheet("background-color: green; color: white; padding: 5px; font-weight: bold;")
        QTimer.singleShot(2000, lambda: self.info_label.setText("CONTROLS: [Drag]: Move | [Hover+Del]: Delete | [Ctrl+Z]: Undo | [Ctrl+Y]: Redo | [Ctrl+S]: Save"))
        QTimer.singleShot(2000, lambda: self.info_label.setStyleSheet("background-color: #333; color: #EEE; padding: 5px; font-weight: bold;"))


# ==========================================
# PART 2: CLI & FILE MATCHING LOGIC
# ==========================================

def get_pairs(img_dir, json_dir):
    img_extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.tif', '.tiff'}
    
    if not os.path.exists(img_dir):
        print(f"Error: Directory not found: {img_dir}")
        sys.exit(1)
    if not os.path.exists(json_dir):
        print(f"Error: Directory not found: {json_dir}")
        sys.exit(1)

    img_files = {
        os.path.splitext(f)[0]: os.path.join(img_dir, f) 
        for f in os.listdir(img_dir) 
        if os.path.splitext(f)[1].lower() in img_extensions
    }

    json_files = {
        os.path.splitext(f)[0]: os.path.join(json_dir, f) 
        for f in os.listdir(json_dir) 
        if f.endswith('.json')
    }

    common_names = sorted(list(set(img_files.keys()) & set(json_files.keys())))
    
    pairs = []
    for name in common_names:
        pairs.append((img_files[name], json_files[name]))
        
    return pairs

def cli_menu(pairs):
    while True:
        os.system('cls' if os.name == 'nt' else 'clear')
        tprint("Polygon Editor")
        
        print("="*50)
        print(f" Found {len(pairs)} Image/JSON pairs")
        print("="*50)
        
        for i, (img, _) in enumerate(pairs):
            filename = os.path.basename(img)
            print(f" [{i+1}] {filename}")
            
        print("="*50)
        print(" [q] Quit")
        
        choice = input("\nEnter number to edit: ").strip().lower()
        
        if choice == 'q':
            print("Goodbye.")
            break
            
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(pairs):
                img_path, json_path = pairs[idx]
                print(f"\nLaunching editor for {os.path.basename(img_path)}...")
                subprocess.run([sys.executable, __file__, "--edit", img_path, json_path])
            else:
                print("Invalid number.")
                input("Press Enter to continue...")
        except ValueError:
            print("Invalid input.")
            input("Press Enter to continue...")

# ==========================================
# PART 3: ENTRY POINT
# ==========================================

if __name__ == '__main__':
    if "--edit" in sys.argv:
        try:
            img_idx = sys.argv.index("--edit") + 1
            json_idx = sys.argv.index("--edit") + 2
            img_path = sys.argv[img_idx]
            json_path = sys.argv[json_idx]
            
            app = QApplication(sys.argv)
            window = PolygonEditor(img_path, json_path)
            window.show()
            sys.exit(app.exec())
        except (IndexError, ValueError):
            print("Error: Internal CLI usage incorrect.")
            sys.exit(1)
    else:
        parser = argparse.ArgumentParser(description="Polygon Editor CLI")
        parser.add_argument("img_dir", help="Directory containing images")
        parser.add_argument("json_dir", help="Directory containing JSON files")
        args = parser.parse_args()

        pairs = get_pairs(args.img_dir, args.json_dir)
        
        if not pairs:
            print("No matching image and JSON filename pairs found")
        else:
            cli_menu(pairs)