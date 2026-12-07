import io
import zipfile
from collections.abc import Callable
from datetime import date

import pytest
from openpyxl import Workbook

from app.core.config import Limits
from app.ml.common import MLError
from app.ml.ingestion.csv_reader import CsvOptions, ParsedDataset
from app.ml.ingestion.excel_reader import parse_excel
from app.ml.ingestion.reader import parse_dataset
from tests.unit.helpers import LIMITS, codes, dataset

ROWS = [["a", "b", "label"], [1, 2.5, "x"], [2, None, "y"], [3, 4.5, "x"]]


def workbook(rows: list = ROWS, extra: dict[str, list] | None = None) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "data"
    for row in rows:
        sheet.append(row)
    for name, more in (extra or {}).items():
        other = book.create_sheet(name)
        for row in more:
            other.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def read(data: bytes, limits: Limits = LIMITS, **options: object) -> ParsedDataset:
    return parse_excel(data, CsvOptions.model_validate(options), limits)


def code(data: bytes, limits: Limits = LIMITS, **options: object) -> str:
    with pytest.raises(MLError) as raised:
        read(data, limits, **options)
    return raised.value.code


def rewrite(data: bytes, change: Callable[[str, bytes], bytes], add: dict | None = None) -> bytes:
    source, target = zipfile.ZipFile(io.BytesIO(data)), io.BytesIO()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        for name in source.namelist():
            out.writestr(name, change(name, source.read(name)))
        for name, content in (add or {}).items():
            out.writestr(name, content)
    return target.getvalue()


def test_reads_like_the_equivalent_csv() -> None:
    parsed = read(workbook())
    reference = dataset("a,b,label\n1,2.5,x\n2,,y\n3,4.5,x\n")

    assert [(c.name, c.kind, c.missing) for c in parsed.columns] == [
        (c.name, c.kind, c.missing) for c in reference.columns
    ]
    assert parsed.frame.equals(reference.frame)
    assert (parsed.sheet, parsed.sheets, parsed.encoding) == ("data", ("data",), "xlsx")


def test_types_blank_rows_and_trailing_formatting() -> None:
    parsed = read(
        workbook(
            [
                ["n", "d", "f", "e"],
                [1, date(2026, 1, 2), True, "#DIV/0!"],
                [],
                [2, date(2026, 1, 3), False, 5],
                [],
                [],
            ]
        )
    )

    assert {c.name: c.kind for c in parsed.columns} == {
        "n": "numeric",
        "d": "datetime",
        "f": "boolean",
        "e": "text",
    }
    assert len(parsed.frame) == 2
    assert {"BLANK_LINES", "EXCEL_ERRORS"} <= codes(parsed.warnings)
    assert next(w for w in parsed.warnings if w.code == "BLANK_LINES").message.startswith("1 ")


def test_sheet_selection() -> None:
    data = workbook(extra={"second": [["z"], [9]]})

    assert "MULTIPLE_SHEETS" in codes(read(data).warnings)
    assert list(read(data, sheet="second").frame) == ["z"]
    assert code(data, sheet="third") == "UNKNOWN_SHEET"


def test_uncalculated_formulas_are_not_silently_missing() -> None:
    assert code(workbook([["a"], [1], ["=A2*2"]])) == "FORMULA_WITHOUT_VALUE"


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([], "EMPTY_DATASET"),
        ([["a"]], "EMPTY_DATASET"),
        ([["a"], [1, 2]], "MALFORMED_EXCEL"),
        ([["a", "a"], [1, 2]], "DUPLICATE_COLUMNS"),
    ],
)
def test_invalid_sheets(rows: list, expected: str) -> None:
    assert code(workbook(rows)) == expected


@pytest.mark.parametrize(
    ("limits", "expected"),
    [
        (Limits(max_upload_bytes=100), "FILE_TOO_LARGE"),
        (Limits(max_rows=2), "TOO_MANY_ROWS"),
        (Limits(max_columns=2), "TOO_MANY_COLUMNS"),
        (Limits(max_excel_unpacked_bytes=100), "FILE_TOO_LARGE"),
        (Limits(max_excel_cells=8), "TOO_MANY_CELLS"),
    ],
)
def test_limits(limits: Limits, expected: str) -> None:
    assert code(workbook(), limits) == expected


def test_compression_bomb_is_refused_before_unpacking() -> None:
    bomb = rewrite(
        workbook(), lambda _, content: content, add={"xl/media/big.bin": b"\0" * 5_000_000}
    )

    assert len(bomb) < 100_000
    assert code(bomb, Limits(max_excel_unpacked_bytes=1_000_000)) == "FILE_TOO_LARGE"


def test_xml_entity_expansion_is_refused() -> None:
    declaration = b'<!DOCTYPE x [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;">]>'

    def inject(name: str, content: bytes) -> bytes:
        if name != "xl/workbook.xml":
            return content
        start = content.index(b"<workbook") if content.startswith(b"<?xml") else 0
        return content[:start] + declaration + content[start:]

    assert code(rewrite(workbook(), inject)) == "MALFORMED_EXCEL"


def test_content_that_is_not_a_plain_workbook() -> None:
    plain = io.BytesIO()
    with zipfile.ZipFile(plain, "w") as archive:
        archive.writestr("readme.txt", "hello")
    macros = rewrite(workbook(), lambda _, c: c, add={"xl/vbaProject.bin": b"x"})

    assert code(b"a,b\n1,2\n") == "NOT_EXCEL"
    assert code(plain.getvalue()) == "NOT_EXCEL"
    assert code(b"PK\x03\x04 broken") == "MALFORMED_EXCEL"
    assert code(macros) == "MACROS_NOT_ALLOWED"


def test_stored_uploads_are_read_by_content() -> None:
    options = CsvOptions()

    assert parse_dataset(workbook(), options, LIMITS).sheet == "data"
    assert parse_dataset(b"a\n1\n", options, LIMITS).sheet is None
