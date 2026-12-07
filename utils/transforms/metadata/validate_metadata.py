"""
Validation checks for parsed metadata records.

Each check function takes (filename, record) and returns a list of warning
strings (empty list = no issues). jsonify_metadata.py prints every problem
it finds and then exits with an error, so any problem halts the pipeline.
Hidden texts are skipped.
"""

import re
from pathlib import Path

# hansel-data root, so checks can look at files on disk (e.g. the project-edition txt)
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_TXT_DIR = _PROJECT_ROOT / "texts" / "project_editions" / "txt"


def _check_edition_pdfs(filename, record):
    warnings = []
    items = record.get("Edition PDFs", [])
    if isinstance(items, str):
        items = [items]
    if not items:
        return warnings
    first = items[0]
    if not first:
        return warnings
    if first.startswith("No "):
        return warnings  # intentional signal that no PDF is available
    if not first.startswith("["):
        warnings.append(
            f"{filename}: Edition PDFs first item does not start with '[' "
            f"and will be ignored by the app: {first!r}"
        )
    elif "](" not in first:
        warnings.append(
            f"{filename}: Edition PDFs first item looks like a link but is "
            f"missing '](' and will be ignored by the app: {first!r}"
        )
    return warnings


def _expected_file_size_kb(txt_path):
    """Size of a file on disk in KB (1 KB = 1024 bytes), rounded to the nearest whole KB."""
    return int(txt_path.stat().st_size / 1024 + 0.5)


def _check_file_size(filename, record):
    """
    "File Size (KB)" must match the project-edition txt on disk.

    The txt is texts/project_editions/txt/<record Filename>.txt. Its size in
    bytes is divided by 1024 and rounded to the nearest whole number, and that
    must equal the metadata value exactly. The error gives the expected value
    so it can be copied into the .md file.
    """
    warnings = []
    txt_path = _TXT_DIR / f"{record.get('Filename', '')}.txt"
    if not txt_path.is_file():
        warnings.append(
            f"{filename}: no project-edition txt found at "
            f"{txt_path.relative_to(_PROJECT_ROOT)}, so File Size (KB) can't be checked"
        )
        return warnings

    expected = _expected_file_size_kb(txt_path)
    raw = record.get("File Size (KB)", "")
    try:
        actual = float(raw)
    except (TypeError, ValueError):
        warnings.append(
            f"{filename}: File Size (KB) is {raw!r}, not a number; "
            f"txt on disk is {expected} KB"
        )
        return warnings

    if actual != expected:
        warnings.append(
            f"{filename}: File Size (KB) says {raw}, but the txt on disk is "
            f"{expected} KB ({txt_path.stat().st_size:,} bytes); update it to {expected}"
        )
    return warnings


_CHECKS = [
    _check_edition_pdfs,
    _check_file_size,
]


def validate_record(filename, record):
    warnings = []
    for check in _CHECKS:
        warnings.extend(check(filename, record))
    return warnings
