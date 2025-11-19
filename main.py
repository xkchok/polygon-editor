import json
import time
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from PIL import Image

def visualize_polygons(image_path, json_path):
    start = time.perf_counter()
    
    # 1. Setup Image
    try:
        img = Image.open(image_path)
        w, h = img.size
    except FileNotFoundError:
        w, h = 5120, 5120
        img = np.zeros((h, w, 3), dtype=np.uint8)

    # 2. Load Data
    with open(json_path, 'r') as f:
        data = json.load(f)

    # 3. Prepare Batches
    # batch_polys: list of (N, 2) arrays for the lines
    # all_points: single (M, 2) array for all the dots
    batch_polys = []
    all_points_list = []

    for shape in data.get('shapes', []):
        if shape.get('shape_type') == 'polygon':
            points = np.array(shape['points'])
            batch_polys.append(points)
            all_points_list.append(points)

    # Stack all points into one giant array for the scatter/dot plot
    # This is much faster than plotting dots shape-by-shape
    if all_points_list:
        all_points_flat = np.vstack(all_points_list)
    else:
        all_points_flat = np.empty((0, 2))

    # 4. Plotting
    fig, ax = plt.subplots(figsize=(12, 12))
    ax.imshow(img)

    # A. Add Lines (PolyCollection)
    p_collection = PolyCollection(
        batch_polys,
        facecolors='none',
        edgecolors='red',
        linewidths=1.0,
        antialiaseds=True
    )
    ax.add_collection(p_collection)

    # B. Add Points (Single Batch Plot)
    # 'r.' means Red color, Dot marker.
    # markersize controls the size of the dot.
    # linestyle='None' ensures we don't draw lines connecting the unrelated dots
    if len(all_points_flat) > 0:
        ax.plot(all_points_flat[:, 0], all_points_flat[:, 1], 
                marker='.', 
                color='red', 
                markersize=5, 
                linestyle='None',
                zorder=10) # zorder=10 ensures dots sit ON TOP of lines

    # 5. Cleanup
    ax.set_axis_off()
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)
    plt.tight_layout()
    
    end = time.perf_counter()
    print(f"Elapsed time: {end - start:.6f} seconds")
    
    plt.show()

# --- Usage ---
visualize_polygons("../images/4_HD-QFP-67ASA04993D_AOI-043_TJPE42BSK000_0005_0400000029377824_1_4_0.jpg", "../annotations/json/4_HD-QFP-67ASA04993D_AOI-043_TJPE42BSK000_0005_0400000029377824_1_4_0.json")