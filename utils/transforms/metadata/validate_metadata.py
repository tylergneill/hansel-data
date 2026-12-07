"""
Validation checks for parsed metadata records.

Each check function takes (filename, record) and returns a list of warning
strings (empty list = no issues). jsonify_metadata.py prints every problem
it finds and then exits with an error, so any problem halts the pipeline.
Hidden texts get only the checks in _HIDDEN_CHECKS (File Size and Pandit ID
headings), so they are already right when unhidden.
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


def expected_file_size_kb(stem):
    """
    What "File Size (KB)" should say for the text with this filename stem.

    The txt is texts/project_editions/txt/<stem>.txt, plus
    texts/project_editions/txt/chaya/<stem>.txt where a chāyā file exists.
    Their sizes in bytes are added, divided by 1000 (decimal KB, as macOS
    Finder reports it) and rounded half up to the nearest whole number.

    Returns (kb, total_bytes, includes_chaya), or None if there is no main txt.
    Also used by redo_file_sizes.py, so the check and the fix always agree.
    """
    main, files = _txt_files_for(stem)
    if not main.is_file():
        return None
    total_bytes = sum(p.stat().st_size for p in files)
    return int(total_bytes / 1000 + 0.5), total_bytes, len(files) > 1


def _check_file_size(filename, record):
    """
    "File Size (KB)" must equal expected_file_size_kb() for the text's txt on
    disk. The error gives the expected value; `make regen REDO_FILESIZES=1`
    writes it into the .md files.
    """
    warnings = []
    stem = record.get("Filename", "")
    result = expected_file_size_kb(stem)
    if result is None:
        warnings.append(
            f"{filename}: no project-edition txt found at "
            f"{(_TXT_DIR / (stem + '.txt')).relative_to(_PROJECT_ROOT)}, "
            f"so File Size (KB) can't be checked"
        )
        return warnings

    expected, total_bytes, includes_chaya = result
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
        parts = " + chāyā" if includes_chaya else ""
        warnings.append(
            f"{filename}: File Size (KB) says {raw} but the txt{parts} on disk is "
            f"{expected} KB ({total_bytes:,} bytes); update it to {expected} "
            f"(or run make regen REDO_FILESIZES=1)"
        )
    return warnings


# "Pandit Work ID", "Pandit Author IDs", "Pandit Attributed Author ID", etc.
_PANDIT_HEADING = re.compile(r"^Pandit (Work|Author|Attributed Author) IDs?$")


def pandit_ids(value):
    """
    The Pandit IDs under one heading, as a list of strings. jsonify gives a
    list when every line is a bullet and a string otherwise; a string may hold
    several IDs separated by commas or whitespace.
    """
    if isinstance(value, list):
        return [v.strip() for v in value if v.strip()]
    return [v for v in re.split(r"[,\s]+", str(value)) if v]


def _check_pandit_id_headings(filename, record):
    """
    Each Pandit ID heading's number must match how many IDs it holds:
    one ID -> "Pandit Work ID" / "Pandit Author ID" / "Pandit Attributed Author ID",
    more than one -> the same with "IDs". The heading passes through as written
    to the JSON key, the HTML and the app, so it has to be right here.

    A Pandit author heading must also agree with the text's own author heading
    on "Attributed": "Attributed Author" goes with "Pandit Attributed Author
    ID(s)", "Author"/"Authors" with "Pandit Author ID(s)".
    """
    warnings = []
    seen_kinds = {}
    for heading, value in record.items():
        if not heading.startswith("Pandit ") or " ID" not in heading:
            continue
        m = _PANDIT_HEADING.match(heading)
        if not m:
            warnings.append(
                f"{filename}: unknown Pandit heading {heading!r}; use Pandit "
                f"Work/Author/Attributed Author ID (one ID) or IDs (several)"
            )
            continue
        kind = m.group(1)
        seen_kinds.setdefault(kind, []).append(heading)
        ids = pandit_ids(value)
        if not ids:
            warnings.append(f"{filename}: {heading!r} has no ID under it")
            continue
        right = f"Pandit {kind} ID" + ("s" if len(ids) > 1 else "")
        if heading != right:
            n = f"{len(ids)} ID" + ("s" if len(ids) > 1 else "")
            warnings.append(
                f"{filename}: {heading!r} has {n} ({', '.join(ids)}); "
                f"rename the heading to {right!r}"
            )

    for kind, headings in seen_kinds.items():
        if len(headings) > 1:
            warnings.append(
                f"{filename}: both {' and '.join(repr(h) for h in headings)}; "
                f"keep one heading with all the IDs under it"
            )

    attributed = any(h.startswith("Attributed Author") for h in record)
    plain = any(h in ("Author", "Authors") for h in record)
    if "Attributed Author" in seen_kinds and plain and not attributed:
        warnings.append(
            f"{filename}: Pandit heading says Attributed Author but the text's "
            f"author heading is Author/Authors; make them agree"
        )
    if "Author" in seen_kinds and attributed and not plain:
        warnings.append(
            f"{filename}: the text's author heading is Attributed Author but the "
            f"Pandit heading is {seen_kinds['Author'][0]!r}; use "
            f"'Pandit Attributed Author ID' (or IDs)"
        )
    return warnings


_CHECKS = [
    _check_edition_pdfs,
    _check_file_size,
    _check_pandit_id_headings,
]


# checks that also apply to hidden texts
_HIDDEN_CHECKS = [
    _check_file_size,
    _check_pandit_id_headings,
]


def validate_record(filename, record, hidden=False):
    warnings = []
    for check in (_HIDDEN_CHECKS if hidden else _CHECKS):
        warnings.extend(check(filename, record))
    return warnings
