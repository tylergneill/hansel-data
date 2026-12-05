"""
Break the target's prose into the printed lines of a source (usually raw OCR).

Requirements

Target (the edited text that receives the breaks):
  - Has interword spaces: they decide where unhyphenated breaks go.
  - Prose is in long lines (a paragraph or chunk each) with no leading tab;
    these are the only lines changed.
  - Verse lines begin with a tab and are already broken as wanted; they help
    the alignment but are never changed.
  - Markers stand on lines of their own: <N> pages, {...} structure, [] or
    [...] references. They are skipped.

Source (the transcription with the print's lines, e.g. raw OCR):
  - One line per printed line; interword spaces optional.
  - A word split at a line end is marked by a trailing "-". This is what
    makes the target get a hyphen at exactly that spot.
  - Margin line numbers ("5 ..." or a bare "5" line) are fine; ignored.

Both:
  - The same <N> page markers, each on its own line (<p.N> and === N === are
    not recognised). Pages are paired by number; a page missing from the
    source is reported and skipped.
  - The same text in the same order on each page. Small differences (OCR
    errors, sandhi, spacing, avagraha, verse numbering) are fine, since only
    letters are matched, with diacritics folded away. A page that differs a
    lot drifts and shows up in the report.
  - Roman transliteration: matching uses letters with diacritics stripped,
    so Devanagari pages will not align properly.

Method

On each page, both texts are folded to a stream of letters only (no spaces,
punctuation, digits or diacritics) and aligned character by character. Every
source line end is mapped through the alignment into the target. Where it lands
inside a prose line of the target:

  - if the source line ends in "-" (the print splits a word), the target is
    split at exactly that letter with "-" and a newline, even if the target's
    word ends a letter or two later ("amṛta-" / "m iva"); only a space right
    at that point takes the break without a hyphen;
  - otherwise the break goes to a space at that point, or within --window
    characters of it, failing which the word is split with "-".

Verse lines, markers ({...}, [], <N>) and blank lines are never changed.

Checking the result

The report lists, per page, the source's line count against the target's
after the transfer, and the alignment ratio. A "diff" flag usually means a
lacuna (target "..." vs source "- - -") or a heading present in only one
text; "low ratio" means the page text genuinely differs. Pass
--count-structural if the print gives headings their own line, and pass it
to fill_location_markers.py as well when filling [] with [page,line].

Example:
    python transfer_line_breaks.py --target structured.txt --source raw_ocr.txt -o out.txt --report report.txt
"""
import re
import argparse
import difflib
import unicodedata

PAGE = re.compile(r"^<(\d+)>\s*$")
MARGIN_NUMBER = re.compile(r"^\s*\d+\s+")


def fold(ch):
    """Fold one character to the letters used for matching ("" if none)."""
    s = unicodedata.normalize("NFKD", ch.lower())
    return "".join(c for c in s if c.isalpha() and not unicodedata.combining(c))


def split_pages(lines):
    """Group line indices by page: [(page or None, [line indices])]."""
    pages = [(None, [])]
    for i, line in enumerate(lines):
        m = PAGE.match(line)
        if m:
            pages.append((int(m.group(1)), []))
        else:
            pages[-1][1].append(i)
    return pages


def is_prose(line):
    s = line.strip()
    if not s or line.startswith("\t"):
        return False
    return not (s.startswith("<") or s.startswith("{") or s == "[]"
                or re.fullmatch(r"\[[^\]]*\]", s))


def is_content(line, count_structural):
    s = line.strip()
    if not s or PAGE.match(s) or re.fullmatch(r"\[[^\]]*\]", s):
        return False
    if s.startswith("{"):
        return count_structural
    return True


def target_stream(lines, idxs):
    """Letter stream of the target page with (line index, column) per letter."""
    chars, where = [], []
    for i in idxs:
        line = lines[i]
        if line.strip().startswith(("<", "{")) or re.fullmatch(r"\s*\[[^\]]*\]\s*", line):
            continue
        for col, ch in enumerate(line):
            for c in fold(ch):
                chars.append(c)
                where.append((i, col))
    return "".join(chars), where


def source_stream(lines, idxs):
    """Letter stream of the source page and its line ends.

    Each line end is (stream offset, hyphenated), hyphenated meaning the
    source line ends in "-", i.e. the print splits a word there.
    """
    chars, ends = [], []
    for i in idxs:
        line = MARGIN_NUMBER.sub("", lines[i]).rstrip()
        if not any(fold(c) for c in line):
            continue  # blank, or a stray margin number on its own line
        for ch in line:
            chars.append(fold(ch))
        ends.append((len("".join(chars)), line.endswith("-")))
    return "".join(chars), ends[:-1]  # the page's last line end is the page break


def boundary_map(a, b):
    """Map each boundary 0..len(a) in `a` to a boundary in `b` via alignment."""
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    m = [0] * (len(a) + 1)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        for k in range(i1, i2 + 1):
            if tag == "equal":
                m[k] = j1 + (k - i1)
            else:  # interpolate across replaced / inserted / deleted spans
                frac = (k - i1) / (i2 - i1) if i2 > i1 else 0
                m[k] = j1 + round(frac * (j2 - j1))
    return m, sm.ratio()


def choose_cut(line, left_col, right_col, window, hyphenated):
    """Pick where to break `line` between the letters at left_col and right_col.

    Returns (column, kind): kind "space" replaces line[column] with a newline;
    kind "hyphen" inserts "-\\n" before column.

    If the source splits a word here (`hyphenated`), the split is kept exactly
    where the print has it, even if the target's word ends a letter or two
    later (amṛta- / m iva); only a space right at that point takes the break
    without a hyphen. Otherwise the break goes to the nearest space.
    """
    gap = [c for c in range(left_col + 1, right_col) if line[c] == " "]
    if gap:
        return gap[-1], "space"  # last space, so a danda stays on the line before
    if hyphenated:
        window = 0
    best = None
    for d in range(1, window + 1):
        for c in (right_col + d - 1, left_col - d + 1):
            if 0 < c < len(line) - 1 and line[c] == " ":
                if best is None:
                    best = c
        if best is not None:
            return best, "space"
    col = right_col
    while col - 1 > left_col and line[col - 1] in "'’‘":
        col -= 1  # keep an avagraha with the word part it belongs to: rakṣo-/'ṅganā
    return col, "hyphen"


def transfer_line_breaks(target_src, source_src, window=3, count_structural=False):
    t_lines = target_src.split("\n")
    s_lines = source_src.split("\n")
    s_pages = dict(split_pages(s_lines))
    cuts = {}  # target line index -> set of (column, kind)
    report_rows = []

    for page, idxs in split_pages(t_lines):
        if page not in s_pages:
            if page is not None:
                report_rows.append((page, None, None, None, "no source page"))
            continue
        t_str, where = target_stream(t_lines, idxs)
        s_str, ends = source_stream(s_lines, s_pages[page])
        if not t_str or not s_str:
            continue
        bmap, ratio = boundary_map(s_str, t_str)
        for e, hyphenated in ends:
            tb = bmap[e]
            if tb <= 0 or tb >= len(t_str):
                continue
            (li, lc), (ri, rc) = where[tb - 1], where[tb]
            if li != ri or not is_prose(t_lines[li]):
                continue  # already a line break here, or not prose
            cuts.setdefault(li, set()).add(choose_cut(t_lines[li], lc, rc, window, hyphenated))
        report_rows.append([page, ratio, sum(1 for i in s_pages[page] if any(fold(c) for c in s_lines[i])), idxs, ""])

    out_lines = list(t_lines)
    for li, cs in cuts.items():
        line = out_lines[li]
        for col, kind in sorted(cs, reverse=True):
            if kind == "space":
                line = line[:col] + "\n" + line[col + 1:]
            else:
                line = line[:col] + "-\n" + line[col:]
        out_lines[li] = line

    result = "\n".join(out_lines)

    # Report: per page, source line count vs target content lines after transfer.
    report = ["page\tratio\tsource_lines\ttarget_lines\tflag"]
    flagged = 0
    for row in report_rows:
        page, ratio, s_count, idxs, note = row
        if idxs is None:
            report.append(f"{page}\t-\t-\t-\t{note}")
            flagged += 1
            continue
        t_count = sum(
            sum(1 for sub in out_lines[i].split("\n") if is_content(sub, count_structural))
            for i in idxs
        )
        flag = []
        if t_count != s_count:
            flag.append(f"diff {t_count - s_count:+d}")
        if ratio < 0.9:
            flag.append("low ratio")
        flagged += bool(flag)
        report.append(f"{page}\t{ratio:.3f}\t{s_count}\t{t_count}\t{', '.join(flag)}")
    report.insert(0, f"{flagged} of {len(report_rows)} pages flagged\n")
    return result, "\n".join(report) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Transfer printed prose line breaks from a source (e.g. raw OCR) into the target.")
    parser.add_argument("--target", required=True, help="Edited text whose prose gets the line breaks")
    parser.add_argument("--source", required=True, help="Text with the printed line breaks, same <N> page markers")
    parser.add_argument("-o", "--output", required=True, help="Output text file")
    parser.add_argument("--report", help="Optional per-page report file")
    parser.add_argument("--window", type=int, default=3,
                        help="How far (in characters) to look for a space before splitting a word (default 3)")
    parser.add_argument("--count-structural", action="store_true",
                        help="Count {structural} lines as printed lines in the report")
    args = parser.parse_args()

    with open(args.target, encoding="utf-8") as f:
        target_src = f.read()
    with open(args.source, encoding="utf-8") as f:
        source_src = f.read()

    result, report = transfer_line_breaks(target_src, source_src, args.window, args.count_structural)

    with open(args.output, "w", encoding="utf-8") as f:
        f.write(result)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            f.write(report)
