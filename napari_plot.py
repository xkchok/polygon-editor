import json
import numpy as np
import napari
from PIL import Image
import os

def editor(image_path, json_path):
    # 1. Load Image
    # Napari handles large images efficiently
    try:
        # We use PIL to load, but you could pass the path directly to napari too.
        # converting to numpy allows us to control the data type easily.
        img_pil = Image.open(image_path)
        img = np.array(img_pil)
    except FileNotFoundError:
        # Dummy 5k image
        img = np.zeros((5120, 5120, 3), dtype=np.uint8)

    # 2. Load JSON Data
    with open(json_path, 'r') as f:
        data = json.load(f)

    # 3. Prepare Shapes for Napari
    # Napari expects a list of (N, 2) arrays for polygons
    polygons = []
    shape_types = [] 
    
    # We keep track of the original indices to map back to the JSON logic if needed,
    # but for simple editing, we just reload the lists.
    for shape in data.get('shapes', []):
        if shape.get('shape_type') == 'polygon':
            # Napari uses (y, x) coordinates (row, col), 
            # but standard JSON usually stores (x, y).
            # We must flip them for display.
            points = np.array(shape['points'])
            points[:] = points[:, ::-1] # Flip x,y to y,x
            polygons.append(points)
            shape_types.append('polygon')

    # 4. Initialize Viewer
    viewer = napari.Viewer(title="Annotation Editor")

    # Add Image Layer
    viewer.add_image(img, name='base_image')

    # Add Shapes Layer
    # This layer handles all the interaction logic (drag, add, delete)
    shapes_layer = viewer.add_shapes(
        polygons,
        shape_type=shape_types,
        edge_width=3,
        edge_color='lime',
        face_color='transparent',
        name='Annotations'
    )

    # 5. Define Save Function
    @viewer.bind_key('s')
    def save_json(viewer):
        print("Saving changes...")
        
        # Get the data from the layer
        # shapes_layer.data returns a list of numpy arrays
        updated_polys = shapes_layer.data
        
        # We need to update the 'data' dictionary structure
        # WARNING: This simple logic assumes the number of shapes hasn't changed
        # or simply overwrites the 'shapes' list.
        # A robust solution would reconstruct the shapes list entirely.
        
        new_shapes = []
        
        for i, poly in enumerate(updated_polys):
            # Convert back from (y, x) to (x, y)
            poly_xy = poly[:, ::-1].tolist()
            
            # Create shape entry
            # We try to preserve original metadata if possible, 
            # otherwise create new generic entries
            if i < len(data['shapes']):
                shape_entry = data['shapes'][i]
                shape_entry['points'] = poly_xy
            else:
                # New shape added in editor
                shape_entry = {
                    "label": "frame", # Default label
                    "points": poly_xy,
                    "group_id": None,
                    "shape_type": "polygon",
                    "flags": {}
                }
            new_shapes.append(shape_entry)
            
        data['shapes'] = new_shapes
        
        # Write back to disk
        with open(json_path, 'w') as f:
            json.dump(data, f, indent=2)
            
        print(f"Saved {len(new_shapes)} polygons to {json_path}")
        viewer.status = f"Saved to {os.path.basename(json_path)}"

    # Start the event loop
    napari.run()

# --- Usage ---
editor("../images/4_HD-QFP-67ASA04993D_AOI-043_TJPE42BSK000_0005_0400000029377824_1_4_0.jpg", "../annotations/json/4_HD-QFP-67ASA04993D_AOI-043_TJPE42BSK000_0005_0400000029377824_1_4_0.json")