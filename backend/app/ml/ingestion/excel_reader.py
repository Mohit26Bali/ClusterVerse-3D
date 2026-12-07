"""Excel (.xlsx) reading. Nothing in a workbook is executed, and formulas are never evaluated."""

import datetime as dt
import io
import zipfile
from collections.abc import Iterator
from itertools import zip_longest
from typing import Any

from openpyxl import load_workbook

from app.core.config import Limits
from app.ml.common import MLError, Notice
from app.ml.ingestion.csv_reader import CsvOptions, ParsedDataset, assemble, clean_header

ZIP_SIGNATURE = b"PK\x03\x04"
MAX_ARCHIVE_ENTRIES = 2000
ERROR_VALUES = {"#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A"}


def _inspect_archive(data: bytes, limits: Limits) -> bool:
    """Reject anything that is not a plain, reasonably sized workbook. True if it has formulas."""
    if not data.startswith(ZIP_SIGNATURE):
        raise MLError("NOT_EXCEL", "The file content is not an .xlsx workbook.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            names = {e.filename for e in entries}
            if "xl/workbook.xml" not in names:
                raise MLError("NOT_EXCEL", "The archive does not contain an Excel workbook.")
            if any(name.lower().endswith("vbaproject.bin") for name in names):
                raise MLError("MACROS_NOT_ALLOWED", "Workbooks containing macros are not accepted.")
            unpacked = sum(e.file_size for e in entries)
            if len(entries) > MAX_ARCHIVE_ENTRIES or unpacked > limits.max_excel_unpacked_bytes:
                raise MLError(
                    "FILE_TOO_LARGE",
                    "The workbook unpacks to more than "
                    f"{limits.max_excel_unpacked_bytes / 1_048_576:.0f} MB.",
                )
            return any(
                b"<f>" in (content := archive.read(e)) or b"<f " in content
                for e in entries
                if e.filename.startswith("xl/worksheets/") and e.filename.endswith(".xml")
            )
    except (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError, NotImplementedError) as exc:
        raise MLError("MALFORMED_EXCEL", "The workbook archive is damaged.") from exc


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, dt.datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, dt.date):
        return value.isoformat()
    return str(value)


def _sheet_rows(data: bytes, sheet: str | None, *, cached: bool) -> Iterator[Any]:
    """The names of all sheets first, then the chosen sheet's rows of cell values."""
    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=cached)
    try:
        names = [ws.title for ws in workbook.worksheets]
        if not names:
            raise MLError("EMPTY_DATASET", "The workbook has no worksheets.")
        if sheet is not None and sheet not in names:
            raise MLError(
                "UNKNOWN_SHEET",
                f"There is no sheet '{sheet}'. Sheets: {', '.join(names)}.",
                "sheet",
            )
        chosen = workbook[sheet or names[0]]
        yield names, chosen.title
        # The stored dimensions cannot be trusted.
        chosen.reset_dimensions()
        yield from chosen.iter_rows(values_only=True)
    finally:
        workbook.close()


def _read(
    data: bytes, options: CsvOptions, limits: Limits, has_formulas: bool
) -> tuple[list[str], str, list[str], list[list[str]], int, int]:
    values = _sheet_rows(data, options.sheet, cached=True)
    names, title = next(values)
    formulas = _sheet_rows(data, options.sheet, cached=False) if has_formulas else iter(())
    if has_formulas:
        next(formulas)

    header: list[str] | None = None
    rows: list[list[str]] = []
    too_wide: list[int] = []
    blank = pending_blank = computed = 0
    pairs = (
        zip_longest(values, formulas, fillvalue=()) if has_formulas else ((v, ()) for v in values)
    )
    for number, (row, source) in enumerate(pairs, start=1):
        if number > 2 * limits.max_rows + 1000:
            raise MLError("TOO_MANY_ROWS", "The sheet is far larger than the row limit.")
        for column, formula in enumerate(source):
            if isinstance(formula, str) and formula.startswith("="):
                if column >= len(row) or row[column] is None:
                    raise MLError(
                        "FORMULA_WITHOUT_VALUE",
                        f"Row {number} has a formula with no saved result. Open the workbook in a "
                        "spreadsheet program, let it calculate, save it and upload it again.",
                    )
                computed += 1
        cells = [_text(v) for v in row]
        while cells and not cells[-1].strip():
            cells.pop()
        if not cells:
            pending_blank += header is not None
            continue
        if header is None:
            if len(cells) > limits.max_columns:
                raise MLError(
                    "TOO_MANY_COLUMNS",
                    f"The sheet has {len(cells):,} columns; the limit is {limits.max_columns:,}.",
                )
            header = cells
            continue
        # Blank rows only count when data follows; trailing ones are formatting leftovers.
        blank, pending_blank = blank + pending_blank, 0
        if len(cells) > len(header):
            too_wide.append(number)
            if len(too_wide) >= 20:
                break
            continue
        rows.append(cells + [""] * (len(header) - len(cells)))
        if len(rows) * len(header) > limits.max_excel_cells:
            raise MLError(
                "TOO_MANY_CELLS",
                f"Excel files are limited to {limits.max_excel_cells:,} cells because they are "
                "slow to read. Save the sheet as CSV and upload that instead.",
            )
        if len(rows) > limits.max_rows:
            raise MLError(
                "TOO_MANY_ROWS", f"The sheet has more than {limits.max_rows:,} data rows."
            )
    if header is None:
        raise MLError("EMPTY_DATASET", f"The sheet '{title}' is empty.")
    if too_wide:
        raise MLError(
            "MALFORMED_EXCEL",
            "There are values outside the header's columns in row(s) "
            f"{', '.join(map(str, too_wide))}.",
        )
    if not rows:
        raise MLError("EMPTY_DATASET", "The sheet has a header but no data rows.")
    return names, title, header, rows, blank, computed


def parse_excel(data: bytes, options: CsvOptions, limits: Limits) -> ParsedDataset:
    if len(data) > limits.max_upload_bytes:
        raise MLError(
            "FILE_TOO_LARGE",
            f"The file exceeds the {limits.max_upload_bytes / 1_048_576:.0f} MB limit.",
        )
    has_formulas = _inspect_archive(data, limits)
    try:
        sheets, title, header, rows, blank, computed = _read(data, options, limits, has_formulas)
    except MLError:
        raise
    except Exception as exc:
        # openpyxl and the XML guard raise many types for damaged or hostile content.
        raise MLError("MALFORMED_EXCEL", "The workbook could not be read.") from exc

    names, notices = clean_header(header, options.rename_duplicates)
    if len(sheets) > 1:
        notices.append(
            Notice(
                "MULTIPLE_SHEETS",
                f"Read sheet '{title}'. Other sheets are not included: "
                f"{', '.join(s for s in sheets if s != title)}.",
            )
        )
    if blank:
        notices.append(Notice("BLANK_LINES", f"{blank} blank row(s) were not counted as rows."))
    if computed:
        notices.append(
            Notice(
                "FORMULAS_USE_SAVED_VALUES",
                f"{computed} formula cell(s): the results saved in the file are used.",
            )
        )
    errors = sum(value in ERROR_VALUES - set(options.missing_tokens) for r in rows for value in r)
    if errors:
        notices.append(
            Notice("EXCEL_ERRORS", f"{errors} cell(s) contain spreadsheet error values.")
        )
    return assemble(
        data,
        names,
        rows,
        options,
        notices,
        encoding="xlsx",
        delimiter="",
        decimal=".",
        sheet=title,
        sheets=sheets,
    )
