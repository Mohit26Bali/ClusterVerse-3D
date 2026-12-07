"""Strict CSV parsing. Problems are reported, never silently repaired."""

import csv
import hashlib
import io
import re
from collections import Counter
from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd
from charset_normalizer import from_bytes

from app.core.config import Limits
from app.ml.common import MLError, Notice, StrictModel

ColumnKind = Literal["numeric", "boolean", "datetime", "text", "empty"]

DEFAULT_MISSING_TOKENS = ("", "NA", "N/A", "n/a", "NaN", "nan", "NULL", "null", "None", "#N/A")
DELIMITERS = (",", ";", "\t", "|")
BINARY_SIGNATURES = (b"PK\x03\x04", b"%PDF", b"\x89PNG", b"\xd0\xcf\x11\xe0", b"\x1f\x8b")
BOOLEAN_WORDS = {"true", "false", "yes", "no"}

NUMBER = re.compile(r"[+-]?(?:(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?|(?i:inf|infinity))")
LEADING_ZERO = re.compile(r"[+-]?0\d+")
COMMA_DECIMAL = re.compile(r"[+-]?\d+,\d+")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}([ T].*)?")


class CsvOptions(StrictModel):
    encoding: str | None = None
    delimiter: Literal[",", ";", "\t", "|"] | None = None
    decimal: Literal[".", ","] | None = None
    rename_duplicates: bool = False
    sheet: str | None = None
    """Excel only: which worksheet to read. The first by default."""
    missing_tokens: tuple[str, ...] = DEFAULT_MISSING_TOKENS


@dataclass(frozen=True)
class ColumnInfo:
    name: str
    kind: ColumnKind
    missing: int
    missing_tokens: dict[str, int]
    infinite: int


@dataclass(frozen=True)
class ParsedDataset:
    frame: pd.DataFrame
    """Numeric columns are float64 with NaN for missing; others hold strings or None."""
    columns: list[ColumnInfo]
    encoding: str
    delimiter: str
    decimal: str
    duplicate_rows: int
    file_sha256: str
    content_sha256: str
    warnings: list[Notice]
    sheet: str | None = None
    sheets: tuple[str, ...] = ()
    """Excel only."""

    def column(self, name: str) -> ColumnInfo | None:
        return next((c for c in self.columns if c.name == name), None)


def _decode(data: bytes, encoding: str | None) -> tuple[str, str]:
    if data.startswith(BINARY_SIGNATURES):
        raise MLError("NOT_CSV", "The file content is binary, not CSV text.")
    chosen = encoding or "utf-8-sig"
    try:
        text = data.decode(chosen)
    except LookupError as exc:
        raise MLError(
            "UNKNOWN_ENCODING", "That text encoding is not recognised.", "encoding"
        ) from exc
    except UnicodeError as exc:
        guess = from_bytes(data[:200_000]).best()
        hint = f" It may be '{guess.encoding}'; confirm by selecting it." if guess else ""
        raise MLError(
            "INVALID_ENCODING",
            f"The file is not valid {encoding or 'UTF-8'} text.{hint}",
            "encoding",
        ) from exc
    if "\x00" in text:
        raise MLError("NOT_CSV", "The file contains NUL characters, so it is not plain CSV text.")
    return text.removeprefix("﻿"), encoding or "utf-8"


def _detect_delimiter(text: str) -> str:
    """Pick the delimiter that splits the first records most consistently."""
    best, best_score = ",", (0.0, 0)
    for delimiter in DELIMITERS:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
        widths: list[int] = []
        try:
            for row in reader:
                if row:
                    widths.append(len(row))
                if len(widths) >= 50:
                    break
        except csv.Error:
            continue
        if not widths or widths[0] < 2:
            continue
        score = (widths.count(widths[0]) / len(widths), widths[0])
        if score > best_score:
            best, best_score = delimiter, score
    return best


def _read_rows(text: str, delimiter: str, limits: Limits) -> tuple[list[str], list[list[str]], int]:
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    header: list[str] | None = None
    rows: list[list[str]] = []
    bad_lines: list[int] = []
    blank = 0
    try:
        for row in reader:
            if header is None:
                if not row:
                    continue
                header = row
                if len(header) > limits.max_columns:
                    raise MLError(
                        "TOO_MANY_COLUMNS",
                        f"The file has {len(header):,} columns; "
                        f"the limit is {limits.max_columns:,}.",
                    )
                continue
            if not row:
                if len(header) > 1:
                    blank += 1
                    continue
                row = [""]
            if len(row) != len(header):
                bad_lines.append(reader.line_num)
                if len(bad_lines) >= 20:
                    break
                continue
            rows.append(row)
            if len(rows) > limits.max_rows:
                raise MLError(
                    "TOO_MANY_ROWS", f"The file has more than {limits.max_rows:,} data rows."
                )
    except csv.Error as exc:
        raise MLError(
            "MALFORMED_CSV", f"The CSV is malformed near line {reader.line_num}: {exc}."
        ) from exc
    if header is None:
        raise MLError("EMPTY_DATASET", "The file is empty.")
    if bad_lines:
        listed = ", ".join(map(str, bad_lines))
        raise MLError(
            "MALFORMED_CSV",
            f"Rows with the wrong number of fields (expected {len(header)}) at line(s) {listed}.",
        )
    if not rows:
        raise MLError("EMPTY_DATASET", "The file has a header but no data rows.")
    return header, rows, blank


def clean_header(header: list[str], rename: bool) -> tuple[list[str], list[Notice]]:
    notices: list[Notice] = []
    names = [name.strip() for name in header]
    unnamed = [i for i, name in enumerate(names) if not name]
    for i in unnamed:
        names[i] = f"column_{i + 1}"
    if unnamed:
        notices.append(
            Notice("UNNAMED_COLUMNS", f"{len(unnamed)} column(s) had no name and were numbered.")
        )
    duplicates = [name for name, count in Counter(names).items() if count > 1]
    if duplicates:
        listed = ", ".join(duplicates[:10])
        if not rename:
            raise MLError(
                "DUPLICATE_COLUMNS",
                f"Duplicate column names: {listed}. Fix the file or allow renaming.",
                "rename_duplicates",
            )
        taken = set(names)
        used: set[str] = set()
        for i, name in enumerate(names):
            candidate, n = name, 1
            while candidate in used or (candidate != name and candidate in taken):
                n += 1
                candidate = f"{name}_{n}"
            used.add(candidate)
            names[i] = candidate
        notices.append(Notice("DUPLICATE_COLUMNS_RENAMED", f"Renamed duplicate columns: {listed}."))
    if all(NUMBER.fullmatch(name) for name in names):
        notices.append(
            Notice(
                "HEADER_LOOKS_NUMERIC",
                "Every column name is a number. The first row is treated as a header; "
                "check that the file really has one.",
            )
        )
    return names, notices


def _detect_decimal(rows: list[list[str]], delimiter: str) -> str:
    if delimiter == ",":
        return "."
    sample = [value.strip() for row in rows[:500] for value in row]
    commas = sum(bool(COMMA_DECIMAL.fullmatch(v)) for v in sample)
    dots = sum("." in v and bool(NUMBER.fullmatch(v)) for v in sample)
    return "," if commas > 0 and dots == 0 else "."


def _type_column(
    name: str, raw: list[str], tokens: set[str], decimal: str
) -> tuple[pd.Series, ColumnInfo, list[Notice]]:
    values = [v.strip() for v in raw]
    missing = [v in tokens for v in values]
    present = [v for v, m in zip(values, missing, strict=True) if not m]
    seen = dict(Counter(v for v, m in zip(values, missing, strict=True) if m))
    notices: list[Notice] = []
    kind: ColumnKind = "text"
    infinite = 0
    series: pd.Series | None = None

    if decimal == ",":
        normalised = [v.replace(",", ".") if COMMA_DECIMAL.fullmatch(v) else v for v in present]
    else:
        normalised = present
    numeric = sum(bool(NUMBER.fullmatch(v)) for v in normalised)
    padded = sum(bool(LEADING_ZERO.fullmatch(v)) for v in present)

    if not present:
        kind = "empty"
    elif numeric == len(present) and padded == 0:
        kind = "numeric"
        numbers = [float(v) for v in normalised]
        converted = iter(numbers)
        array = np.array([np.nan if m else next(converted) for m in missing], dtype=np.float64)
        infinite = int(np.isinf(array).sum())
        series = pd.Series(array, dtype="float64")
        if any(np.isfinite(v) and abs(v) > 2**53 for v in numbers):
            notices.append(
                Notice(
                    "PRECISION_LOSS",
                    f"'{name}' has values beyond exact double precision; they may be identifiers.",
                    {"column": name},
                )
            )
    elif {v.lower() for v in present} <= BOOLEAN_WORDS:
        kind = "boolean"
    elif all(ISO_DATE.fullmatch(v) for v in present):
        kind = "datetime"
    elif padded and numeric == len(present):
        notices.append(
            Notice(
                "LEADING_ZEROS",
                f"'{name}' has values with leading zeros, so it is kept as text.",
                {"column": name},
            )
        )
    elif numeric / len(present) >= 0.9:
        examples = sorted({v for v in normalised if not NUMBER.fullmatch(v)})[:3]
        notices.append(
            Notice(
                "MOSTLY_NUMERIC_TEXT",
                f"'{name}' is mostly numeric but {len(present) - numeric} value(s) are not, "
                "so it is kept as text.",
                {"column": name, "examples": examples},
            )
        )

    if series is None:
        series = pd.Series(
            [None if m else v for v, m in zip(values, missing, strict=True)], dtype="object"
        )
    return series, ColumnInfo(name, kind, sum(missing), seen, infinite), notices


def _content_hash(names: list[str], rows: list[list[str]]) -> str:
    """Hash of the parsed cells, independent of line endings and delimiter."""
    digest = hashlib.sha256()
    for record in (names, *rows):
        for value in record:
            encoded = value.strip().encode()
            digest.update(len(encoded).to_bytes(8, "big") + encoded)
        digest.update(b"\xff")
    return digest.hexdigest()


def parse_csv(data: bytes, options: CsvOptions, limits: Limits) -> ParsedDataset:
    if len(data) > limits.max_upload_bytes:
        raise MLError(
            "FILE_TOO_LARGE",
            f"The file exceeds the {limits.max_upload_bytes / 1_048_576:.0f} MB limit.",
        )
    if not data.strip():
        raise MLError("EMPTY_DATASET", "The file is empty.")

    text, encoding = _decode(data, options.encoding)
    delimiter = options.delimiter or _detect_delimiter(text)
    header, rows, blank = _read_rows(text, delimiter, limits)
    names, notices = clean_header(header, options.rename_duplicates)
    decimal = options.decimal or _detect_decimal(rows, delimiter)
    if decimal == ",":
        notices.append(Notice("COMMA_DECIMAL", "Commas are read as decimal separators."))
    if blank:
        notices.append(Notice("BLANK_LINES", f"{blank} blank line(s) were not counted as rows."))
    return assemble(
        data, names, rows, options, notices, encoding=encoding, delimiter=delimiter, decimal=decimal
    )


def assemble(
    data: bytes,
    names: list[str],
    rows: list[list[str]],
    options: CsvOptions,
    notices: list[Notice],
    *,
    encoding: str,
    delimiter: str,
    decimal: str,
    sheet: str | None = None,
    sheets: list[str] | None = None,
) -> ParsedDataset:
    """Type the columns of a table of text cells. Shared by every file format."""
    tokens = set(options.missing_tokens) | {""}
    series: dict[str, pd.Series] = {}
    columns: list[ColumnInfo] = []
    for index, name in enumerate(names):
        values, info, extra = _type_column(name, [row[index] for row in rows], tokens, decimal)
        series[name] = values
        columns.append(info)
        notices.extend(extra)

    duplicates = len(rows) - len({tuple(v.strip() for v in row) for row in rows})
    if duplicates:
        notices.append(
            Notice(
                "DUPLICATE_ROWS",
                f"{duplicates} duplicate row(s). They are kept and add weight to clusters.",
            )
        )
    return ParsedDataset(
        frame=pd.DataFrame(series),
        columns=columns,
        encoding=encoding,
        delimiter=delimiter,
        decimal=decimal,
        duplicate_rows=duplicates,
        file_sha256=hashlib.sha256(data).hexdigest(),
        content_sha256=_content_hash(names, rows),
        warnings=notices,
        sheet=sheet,
        sheets=tuple(sheets or ()),
    )
