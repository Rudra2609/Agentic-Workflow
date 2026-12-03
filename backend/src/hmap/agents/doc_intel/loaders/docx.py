
"""DOCX (python-docx): body paragraphs and tables in document order.

Styles give the structure: Title / Heading N -> headings,
List styles or numbering -> list items, small print -> notes.
Hidden runs are excluded from extracted paragraph and table text.
"""

import io
import re
from typing import Any

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from hmap.agents.doc_intel.loaders.base import (
    TOTAL_LINE_RE,
    Loaded,
    RawBlock,
    clean_spaces,
    rows_to_markdown,
)

HEADING_STYLE_RE = re.compile(r"^heading\s*(\d)$", re.IGNORECASE)


def _is_on(element: Any | None) -> bool:
    """Return True if a WordprocessingML on/off element is enabled."""
    if element is None:
        return False

    value = element.get(qn("w:val"))

    # An omitted value means enabled.
    # Explicit false values mean disabled.
    return value is None or value.lower() not in {"0", "false", "off", "no"}


def _is_hidden(run: Any) -> bool:
    """Return True when a DOCX run is marked hidden."""
    properties = run._r.rPr

    if properties is None:
        return False

    return _is_on(properties.find(qn("w:vanish"))) or _is_on(
        properties.find(qn("w:webHidden"))
    )


def _visible_paragraph_text(p: Paragraph) -> str:
    """Extract paragraph text without hidden runs."""
    return clean_spaces(
        "".join(run.text for run in p.runs if not _is_hidden(run))
    )


def _paragraph_block(p: Paragraph) -> RawBlock | None:
    text = _visible_paragraph_text(p)

    if not text:
        return None

    style = (p.style.name if p.style is not None else "") or ""
    m = HEADING_STYLE_RE.match(style)

    if m:
        return RawBlock("heading", text, level=int(m.group(1)))

    if style.lower() == "title":
        return RawBlock("heading", text, level=1)

    ppr = p._p.pPr

    if style.lower().startswith("list") or (
        ppr is not None and ppr.numPr is not None
    ):
        return RawBlock("list_item", text)

    sizes = [
        r.font.size.pt
        for r in p.runs
        if r.font.size is not None and not _is_hidden(r)
    ]

    if sizes and max(sizes) <= 8.5:
        return RawBlock("note", text)

    visible_runs = [r for r in p.runs if r.text.strip() and not _is_hidden(r)]

    if (
        visible_runs
        and all(r.bold for r in visible_runs)
        and len(text) < 100
        and not text.endswith(".")
        and not TOTAL_LINE_RE.search(text)
    ):
        return RawBlock("heading", text, level=3)

    return RawBlock("paragraph", text)


def _visible_cell_text(cell: Any) -> str:
    """Extract visible paragraph text from a table cell."""
    return clean_spaces(
        " ".join(
            text
            for paragraph in cell.paragraphs
            if (text := _visible_paragraph_text(paragraph))
        )
    )


def _table_rows(table: Table) -> list[list[str]]:
    rows: list[list[str]] = []

    for row in table.rows:
        cells: list[str] = []
        seen: list[Any] = []

        for cell in row.cells:
            # A horizontally merged cell appears several times in the same row.
            if any(cell._tc is s for s in seen):
                cells.append("")
                continue

            seen.append(cell._tc)
            cells.append(_visible_cell_text(cell))

        rows.append(cells)

    return [r for r in rows if any(r)]


def load_docx(data: bytes) -> Loaded:
    loaded = Loaded(kind="docx")

    try:
        doc = Document(io.BytesIO(data))
    except Exception as exc:
        loaded.warnings.append(
            f"could not open the DOCX file: {type(exc).__name__}"
        )
        return loaded

    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]

        if tag == "p":
            block = _paragraph_block(Paragraph(child, doc))

            if block is not None:
                loaded.blocks.append(block)

        elif tag == "tbl":
            rows = _table_rows(Table(child, doc))

            if rows:
                loaded.blocks.append(
                    RawBlock("table", rows_to_markdown(rows), rows=rows)
                )

    return loaded
