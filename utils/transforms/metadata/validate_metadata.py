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


def _txt_files_for(stem):
    """
    The project-edition txt files that make up one text: the main txt and, for
    dramas, its chāyā companion in the chaya/ subfolder, if there is one.
    """
    main = _TXT_DIR / f"{stem}.txt"
    chaya = _TXT_DIR / "chaya" / f"{stem}.txt"
    return main, [p for p in (main, chaya) if p.is_file()]


def _check_file_size(filename, record):
    """
    "File Size (KB)" must match the project-edition txt on disk.

    The txt is texts/project_editions/txt/<record Filename>.txt, plus
    texts/project_editions/txt/chaya/<record Filename>.txt where a chāyā file
    exists. Their sizes in bytes are added, divided by 1000 (decimal KB, as
    macOS Finder reports it) and rounded half up to the nearest whole number, and that must equal the metadata value exactly. The
    error gives the expected value so it can be copied into the .md file.
    """
    warnings = []
    main, files = _txt_files_for(record.get("Filename", ""))
    if not main.is_file():
        warnings.append(
            f"{filename}: no project-edition txt found at "
            f"{main.relative_to(_PROJECT_ROOT)}, so File Size (KB) can't be checked"
        )
        return warnings

    total_bytes = sum(p.stat().st_size for p in files)
    expected = int(total_bytes / 1000 + 0.5)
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
        parts = " + chāyā" if len(files) > 1 else ""
        warnings.append(
            f"{filename}: File Size (KB) says {raw}, but the txt{parts} on disk is "
            f"{expected} KB ({total_bytes:,} bytes); update it to {expected}"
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
