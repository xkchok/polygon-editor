"""Entry point for running polygon_editor as a module."""

import sys
import argparse

from PySide6.QtWidgets import QApplication

from . import PolygonEditor, get_pairs, cli_menu, setup_pyqtgraph


def main():
    """Main entry point."""
    # Check for direct edit mode (used by subprocess)
    if "--edit" in sys.argv:
        try:
            edit_idx = sys.argv.index("--edit")
            image_path = sys.argv[edit_idx + 1]
            json_path = sys.argv[edit_idx + 2]
            
            setup_pyqtgraph()
            app = QApplication(sys.argv)
            win = PolygonEditor(image_path, json_path)
            win.show()
            sys.exit(app.exec())
        except Exception as e:
            print(f"Error launching editor: {e}")
            sys.exit(1)
    else:
        # CLI menu mode
        parser = argparse.ArgumentParser(
            description="Interactive polygon annotation editor",
            prog="python -m polygon_editor"
        )
        parser.add_argument("img_dir", help="Directory containing images")
        parser.add_argument("json_dir", help="Directory containing JSON annotations")
        
        args = parser.parse_args()
        pairs = get_pairs(args.img_dir, args.json_dir)
        
        if pairs:
            cli_menu(pairs)
        else:
            print("No matching image/JSON pairs found.")


if __name__ == "__main__":
    main()

