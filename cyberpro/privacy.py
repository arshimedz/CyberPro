"""Find personal information in PDF page text and redact selected occurrences."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
import re

import pymupdf

from .errors import InputError, read_limited


PATTERNS = (
    ("Email address", re.compile(
        r"(?<![\w.+-])[A-Z0-9_+%-]+(?:\.[A-Z0-9_+%-]+)*@"
        r"(?:[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?\.)+[A-Z]{2,}(?![\w-])",
        re.IGNORECASE,
    ), 0),
    ("Phone number", re.compile(
        r"(?<![\w+])(?:\+1[ .-]?)?(?:\([2-9]\d{2}\)[ .-]?|[2-9]\d{2}[ .-])"
        r"[2-9]\d{2}[ .-]\d{4}(?![\w-])",
        re.ASCII,
    ), 0),
    ("Student ID", re.compile(r"\bStudent\s+ID\s*:\s*(CP-\d{6})\b", re.IGNORECASE | re.ASCII), 1),
)
MAX_PAGES = 150
MAX_FINDINGS = 2_000
Glyph = tuple[str, float, float]


@dataclass(frozen=True)
class PrivacyFinding:
    page: int
    kind: str
    value: str
    bounds: tuple[float, float, float, float]
    glyphs: tuple[Glyph, ...] = field(repr=False)


@dataclass(frozen=True)
class PrivacyReport:
    source: Path
    data: bytes = field(repr=False)
    findings: tuple[PrivacyFinding, ...]
    pages: int
    textless_pages: int
    skipped_lines: int


def _lines(page):
    for block in page.get_text("rawdict", flags=pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        yield from block.get("lines", ())


def _glyph_key(char) -> Glyph:
    # The PDF writer can round text coordinates during redaction.
    x, y = char["origin"]
    return char["c"], round(x, 2), round(y, 2)


def _page_glyphs(page):
    return [
        (_glyph_key(char), char["bbox"])
        for line in _lines(page)
        for span in line["spans"]
        for char in span["chars"]
        if char["c"].strip()
    ]


def _line_findings(line, page_index):
    chars = [char for span in line["spans"] for char in span["chars"]]
    if not chars:
        return
    text = "".join(char["c"] for char in chars)
    indexed = [index for index, char in enumerate(chars) for _ in char["c"]]
    for kind, pattern, group in PATTERNS:
        for match in pattern.finditer(text):
            start, end = match.span(group)
            matched_chars = chars[indexed[start]:indexed[end - 1] + 1]
            rect = pymupdf.Rect(matched_chars[0]["bbox"])
            for char in matched_chars[1:]:
                rect |= pymupdf.Rect(char["bbox"])
            if rect.is_empty or rect.is_infinite:
                continue
            # Keep the edges inside the end glyphs when adjacent boxes touch.
            inset = min(0.15, rect.width / 4)
            rect.x0 += inset
            rect.x1 -= inset
            keys = tuple(_glyph_key(char) for char in matched_chars if char["c"].strip())
            yield PrivacyFinding(page_index, kind, match[group], tuple(rect), keys)


def _redaction_area(page_number, bounds, remaining):
    mask = pymupdf.Rect(bounds)
    center_y = (mask.y0 + mask.y1) / 2
    for _, (x0, y0, x1, y1) in remaining:
        if x0 >= mask.x1 or x1 <= mask.x0 or y0 >= mask.y1 or y1 <= mask.y0:
            continue
        # Clip the visible bar to the space around the removed text.
        neighbor_center_y = (y0 + y1) / 2
        if neighbor_center_y < center_y:
            mask.y0 = y1
        elif neighbor_center_y > center_y:
            mask.y1 = y0
        else:
            break
    else:
        if not mask.is_empty:
            return mask
    raise InputError(f"Text overlaps on page {page_number}. CyberPro could not mark the redaction without covering other text.")


def _redact_page(page, findings):
    original = _page_glyphs(page)
    before = Counter(key for key, _ in original)
    selected = Counter(key for finding in findings for key in finding.glyphs)
    expected = before - selected
    protected = [glyph for glyph in original if glyph[0] in expected]
    areas = [_redaction_area(page.number + 1, finding.bounds, protected) for finding in findings]

    for area in areas:
        target = pymupdf.Rect(area)
        # A shallow, transparent removal region avoids deleting nearby glyphs.
        inset = target.height * 0.4
        target.y0 += inset
        target.y1 -= inset
        page.add_redact_annot(target, fill=False, cross_out=False)
    page.apply_redactions(
        images=pymupdf.PDF_REDACT_IMAGE_NONE,
        graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
        text=pymupdf.PDF_REDACT_TEXT_REMOVE,
    )

    if not selected <= before or Counter(key for key, _ in _page_glyphs(page)) != expected:
        raise InputError(f"CyberPro could not remove only the selected text on page {page.number + 1}. Try selecting a different set of findings.")
    for area in areas:
        page.draw_rect(area, color=None, fill=(0, 0, 0), width=0)


def inspect_pdf(path: Path) -> PrivacyReport:
    if path.suffix.lower() != ".pdf":
        raise InputError("Choose a text-based .pdf file.")
    data = read_limited(path, 32 * 1024 * 1024, "PDF")
    if b"%PDF-" not in data[:1024]:
        raise InputError("This file does not have a PDF header. Choose a valid .pdf file.")

    findings = []
    textless_pages = skipped_lines = 0
    try:
        pymupdf.TOOLS.set_small_glyph_heights(True)
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if not doc.is_pdf:
                raise InputError("This file could not be recognized as a PDF.")
            if doc.needs_pass or doc.is_encrypted:
                raise InputError("This PDF is password-protected. Use an authorized, unlocked copy.")
            if doc.page_count == 0 or doc.page_count > MAX_PAGES:
                raise InputError(f"Choose a PDF with 1 to {MAX_PAGES} pages.")
            if doc.is_form_pdf:
                raise InputError("This PDF contains interactive forms. Choose a static, text-based PDF.")
            for page in doc:
                if any(annot.type[0] == pymupdf.PDF_ANNOT_REDACT for annot in page.annots()):
                    raise InputError("This PDF already contains pending redaction marks. Choose a copy without them.")
                page_has_text = False
                for line in _lines(page):
                    if not any(char["c"].strip() for span in line["spans"] for char in span["chars"]):
                        continue
                    page_has_text = True
                    if line["wmode"] != 0 or line["dir"][0] < 0.9999:
                        skipped_lines += 1
                        continue
                    findings.extend(_line_findings(line, page.number))
                    if len(findings) > MAX_FINDINGS:
                        raise InputError(f"This PDF has more than {MAX_FINDINGS:,} matches. Scan a smaller PDF.")
                if not page_has_text:
                    textless_pages += 1
            pages = doc.page_count
    except (RuntimeError, ValueError, OSError):
        raise InputError("Could not read this PDF. Check that it opens in a PDF reader.") from None
    if textless_pages == pages:
        raise InputError("This PDF has no extractable page text. It may be blank or scanned. Choose a text-based PDF.")
    return PrivacyReport(path.absolute(), data, tuple(findings), pages, textless_pages, skipped_lines)


def redact_pdf(report: PrivacyReport, indices: tuple[int, ...], destination: Path) -> int:
    if not indices:
        raise InputError("Select at least one finding to redact.")
    if destination.suffix.lower() != ".pdf":
        raise InputError("Save the redacted copy with a .pdf extension.")
    try:
        if destination.resolve() == report.source.resolve() or destination.exists() or destination.is_symlink():
            raise InputError("Choose a new filename. CyberPro keeps existing files unchanged.")
    except (OSError, RuntimeError):
        raise InputError("Could not access the destination. Choose a writable folder.") from None

    selected = defaultdict(list)
    for index in sorted(set(indices)):
        finding = report.findings[index]
        selected[finding.page].append(finding)
    try:
        pymupdf.TOOLS.set_small_glyph_heights(True)
        with pymupdf.open(stream=report.data, filetype="pdf") as doc:
            for index, findings in selected.items():
                _redact_page(doc[index], findings)
            output = doc.tobytes(garbage=4, deflate=True)
    except (RuntimeError, ValueError, OSError):
        raise InputError("Could not create a redacted PDF from this document.") from None

    created = False
    try:
        with destination.open("xb") as stream:
            created = True
            stream.write(output)
    except FileExistsError:
        raise InputError("Choose a new filename. CyberPro keeps existing files unchanged.") from None
    except OSError:
        if created:
            try:
                destination.unlink()
            except OSError:
                raise InputError("Could not finish saving or remove the incomplete copy. Check the output folder.") from None
        raise InputError("Could not save the copy. Check folder permissions and available disk space.") from None
    return sum(len(findings) for findings in selected.values())
