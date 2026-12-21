"""Split raw OCR receipt text into non-blank logical lines (RV6).

Some OCR backends (such as MinerU) return a receipt body as a single-line HTML ``<table>``.
Each table row becomes one receipt line with non-empty cells joined in order by a single
space, tags stripped, and HTML entities decoded. Non-table text keeps its existing
line-by-line behavior untouched, including literal ``<`` or ``>`` characters.
"""

import re
from html.parser import HTMLParser

# Linear token scan for opening/closing <table> tags; no nested quantifiers.
_TABLE_TAG = re.compile(r"<(/?)table(?:\s[^>]*)?>", re.IGNORECASE)
_BREAK_TAGS = frozenset({"br", "div", "p"})


class _TableRowParser(HTMLParser):
    """Extract one normalized text line per non-empty ``<tr>`` inside an HTML table."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[str] = []
        self._in_row = False
        self._row_cells: list[str] = []
        self._in_cell = False
        self._cell_parts: list[str] = []

    def _flush_cell(self) -> None:
        if not self._in_cell:
            return
        cell = " ".join("".join(self._cell_parts).split())
        if cell:
            self._row_cells.append(cell)
        self._cell_parts = []
        self._in_cell = False

    def _flush_row(self) -> None:
        self._flush_cell()
        if not self._in_row:
            return
        if self._row_cells:
            self.rows.append(" ".join(self._row_cells))
        self._row_cells = []
        self._in_row = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._flush_row()
            self._in_row = True
        elif tag in ("td", "th"):
            self._flush_cell()
            if not self._in_row:
                self._in_row = True
            self._in_cell = True
        elif self._in_cell and tag in _BREAK_TAGS:
            self._cell_parts.append(" ")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._in_cell and tag in _BREAK_TAGS:
            self._cell_parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th"):
            self._flush_cell()
        elif tag == "tr":
            self._flush_row()
        elif self._in_cell and tag in _BREAK_TAGS:
            self._cell_parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cell_parts.append(data)

    def finish(self) -> list[str]:
        self.close()
        self._flush_row()
        return self.rows


def _plain_lines(chunk: str) -> list[str]:
    return [line for raw in chunk.splitlines() if (line := raw.strip())]


def _table_rows(html: str) -> list[str]:
    parser = _TableRowParser()
    parser.feed(html)
    return parser.finish()


def split_receipt_lines(text: str) -> list[str]:
    """Every non-blank logical line of a receipt, expanding HTML ``<table>`` rows.

    Runs linearly in ``len(text)``. Text outside ``<table>...</table>`` never passes
    through the HTML parser, so literal ``<`` or ``>`` characters remain intact.
    """
    if "<table" not in text.casefold():
        return _plain_lines(text)

    lines: list[str] = []
    pos = 0
    depth = 0
    table_start = 0

    for match in _TABLE_TAG.finditer(text):
        is_close = bool(match.group(1))
        if not is_close:
            if depth == 0:
                lines.extend(_plain_lines(text[pos : match.start()]))
                table_start = match.start()
            depth += 1
        elif depth > 0:
            depth -= 1
            if depth == 0:
                lines.extend(_table_rows(text[table_start : match.end()]))
                pos = match.end()

    if depth > 0:
        lines.extend(_table_rows(text[table_start:]))
    elif pos < len(text):
        lines.extend(_plain_lines(text[pos:]))

    return lines
