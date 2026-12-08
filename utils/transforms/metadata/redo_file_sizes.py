#!/usr/bin/env python3
"""
Rewrite "# File Size (KB)" in every metadata .md file to match the
project-edition txt on disk (plus its chāyā file, where there is one).

Uses the same calculation as the File Size check in validate_metadata.py,
so after this runs that check passes. Only the value line under the heading
changes; the rest of each file is left byte-for-byte as it was.

Normally run through `make regen REDO_FILESIZES=1`, which calls this before
the HTML and JSON are rebuilt. Can also be run on its own:

    python utils/transforms/metadata/redo_file_sizes.py
"""

import re
import sys
from pathlib import Path

from validate_metadata import expected_file_size_kb

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_MD_DIR = _PROJECT_ROOT / "metadata" / "markdown"

_SIZE_HEADING = re.compile(r"^# File Size \(KB\)\s*$")
_ANY_HEADING = re.compile(r"^# ")


def redo_one(md_path):
    """
    Set the File Size value in one .md file. Returns (old, new) if the file
    changed, None if it was already right or has no txt to measure.
    Exits with an error if the file has no File Size heading or value.
    """
    result = expected_file_size_kb(md_path.stem)
    if result is None:
        print(f"  skipped {md_path.name}: no project-edition txt to measure")
        return None
    new = str(result[0])

    lines = md_path.read_text(encoding="utf-8").splitlines(keepends=True)
    heading = next((i for i, l in enumerate(lines) if _SIZE_HEADING.match(l)), None)
    if heading is None:
        sys.exit(f"{md_path.name}: no '# File Size (KB)' heading to update")

    # the value is the first non-empty line before the next heading
    for i in range(heading + 1, len(lines)):
        if _ANY_HEADING.match(lines[i]):
            break
        old = lines[i].strip()
        if old:
            if old == new:
                return None
            ending = lines[i][len(lines[i].rstrip("\r\n")):]
            lines[i] = new + ending
            md_path.write_text("".join(lines), encoding="utf-8")
            return old, new
    sys.exit(f"{md_path.name}: '# File Size (KB)' has no value to update")


def main():
    changed = 0
    for md_path in sorted(_MD_DIR.glob("*.md")):
        result = redo_one(md_path)
        if result:
            changed += 1
            print(f"  {md_path.name}: {result[0]} -> {result[1]}")
    print(f"File sizes updated in {changed} file(s).")


if __name__ == "__main__":
    main()
