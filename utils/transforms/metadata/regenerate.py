#!/usr/bin/env python3
"""
Runs all metadata processing scripts.
0. Only with REDO_FILESIZES=1 in the environment (e.g. `make regen
   REDO_FILESIZES=1`): rewrites File Size (KB) in the .md files to match the
   txt on disk.
1. Renders Markdown to HTML.
2. Consolidates Markdown metadata to JSON.
3. Updates the data version.
"""

import subprocess
import sys
from pathlib import Path
import os

def main():
    """
    Orchestrates the metadata processing pipeline.
    """
    project_root = Path(__file__).resolve().parent.parent.parent.parent

    metadata_dir = project_root / 'metadata'
    html_out_dir = metadata_dir / 'transforms' / 'html'
    
    # Scripts
    update_version_script = project_root / 'utils' / 'transforms' / 'metadata' / 'update_version.py'
    convert_script = project_root / 'utils' / 'transforms' / 'metadata' / 'convert_md_to_html.py'
    jsonify_script = project_root / 'utils' / 'transforms' / 'metadata' / 'jsonify_metadata.py'
    redo_file_sizes_script = project_root / 'utils' / 'transforms' / 'metadata' / 'redo_file_sizes.py'

    # 1. Clean output directories
    print("--- Cleaning output directories ---")
    # Clean HTML directory
    if html_out_dir.exists():
        # Get expected html files from md files
        md_files = metadata_dir.glob('*.md')
        expected_html_stems = {p.stem for p in md_files}
        for html_file in html_out_dir.glob('*.html'):
            if html_file.stem not in expected_html_stems:
                os.remove(html_file)
                print(f"Deleted stale file: {html_file}")

    print("--- Cleaning complete ---\n")

    try:
        # 1b. Optionally rewrite File Size (KB) to match the txt on disk,
        # before anything reads the .md files
        if os.environ.get('REDO_FILESIZES') == '1':
            print("--- Redoing File Size (KB) from the txt on disk ---")
            subprocess.run(['python', str(redo_file_sizes_script)], check=True)
            print("")

        # 2. Update data version
        print("--- Updating data version ---")
        subprocess.run(['python', str(update_version_script)], check=True)
        print("")

        # 3. Render Markdown to HTML
        print("--- Rendering Markdown to HTML ---")
        subprocess.run(['python', str(convert_script), str(project_root)], check=True)
        print("")

        # 4. Consolidate metadata to JSON
        print("--- Consolidating metadata to JSON ---")
        subprocess.run(['python', str(jsonify_script), str(project_root)], check=True)
        print("")

        print("Metadata regeneration complete.")

    except subprocess.CalledProcessError:
        print("\n--- Metadata regeneration FAILED. ---")
        sys.exit(1)

if __name__ == '__main__':
    main()