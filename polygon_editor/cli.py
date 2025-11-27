"""Command-line interface for the polygon editor."""

import os
import sys
import subprocess

from . import config


def get_pairs(img_dir, json_dir):
    """Find matching image/JSON file pairs in directories.
    
    Args:
        img_dir: Directory containing images
        json_dir: Directory containing JSON annotation files
        
    Returns:
        List of (image_path, json_path) tuples
    """
    if not os.path.exists(img_dir) or not os.path.exists(json_dir):
        print("Error: Directories not found.")
        sys.exit(1)

    img_files = {
        os.path.splitext(f)[0]: os.path.join(img_dir, f)
        for f in os.listdir(img_dir)
        if os.path.splitext(f)[1].lower() in config.IMG_EXTENSIONS
    }
    
    json_files = {
        os.path.splitext(f)[0]: os.path.join(json_dir, f)
        for f in os.listdir(json_dir)
        if f.endswith('.json')
    }

    common_names = sorted(set(img_files.keys()) & set(json_files.keys()))
    return [(img_files[n], json_files[n]) for n in common_names]


def cli_menu(pairs):
    """Display interactive menu for selecting files to edit.
    
    Args:
        pairs: List of (image_path, json_path) tuples
    """
    while True:
        os.system('cls' if os.name == 'nt' else 'clear')
        
        try:
            from art import tprint
            tprint("Polygon Editor")
        except ImportError:
            print("=== POLYGON EDITOR ===")

        print("=" * 50)
        print(f" Found {len(pairs)} Image/JSON pairs")
        print("=" * 50)

        for i, (img, _) in enumerate(pairs):
            print(f" [{i + 1}] {os.path.basename(img)}")

        print("=" * 50)
        print(" [q] Quit")

        choice = input("\nEnter number to edit: ").strip().lower()
        if choice == 'q':
            break
            
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(pairs):
                launch_editor(pairs[idx][0], pairs[idx][1])
        except ValueError:
            pass


def launch_editor(image_path, json_path):
    """Launch the editor in a subprocess.
    
    Args:
        image_path: Path to image file
        json_path: Path to JSON annotation file
    """
    subprocess.run([
        sys.executable, "-m", "polygon_editor",
        "--edit", image_path, json_path
    ])

