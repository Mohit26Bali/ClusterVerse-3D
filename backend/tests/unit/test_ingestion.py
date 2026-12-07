import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.core.config import Limits
from app.ml.common import MLError
from app.ml.ingestion.csv_reader import CsvOptions, parse_csv
from app.ml.ingestion.profile import correlation_matrix, profile_columns
from tests.unit.helpers import LIMITS, codes, dataset


def error_code(data: bytes, limits: Limits = LIMITS) -> str:
    with pytest.raises(MLError) as raised:
        parse_csv(data, CsvOptions(), limits)
    return raised.value.code


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"", "EMPTY_DATASET"),
        (b"   \n\n", "EMPTY_DATASET"),
        (b"a,b\n", "EMPTY_DATASET"),
        (b"PK\x03\x04junk", "NOT_CSV"),
        (b"%PDF-1.7", "NOT_CSV"),
        (b"a,b\n1,\x002\n", "NOT_CSV"),
        (b"a,b\n1,2\n3\n", "MALFORMED_CSV"),
        (b'a,b\n1,"2\n', "MALFORMED_CSV"),
        (b"a,a\n1,2\n", "DUPLICATE_COLUMNS"),
        (b"a,b\n\xff\xfe,2\n", "INVALID_ENCODING"),
    ],
)
def test_invalid_files_are_rejected(data: bytes, expected: str) -> None:
    assert error_code(data) == expected


def test_malformed_rows_report_line_numbers() -> None:
    with pytest.raises(MLError, match=r"line\(s\) 3"):
        dataset("a,b\n1,2\n3,4,5\n")


@pytest.mark.parametrize(
    ("limits", "expected"),
    [
        (Limits(max_upload_bytes=5), "FILE_TOO_LARGE"),
        (Limits(max_rows=1), "TOO_MANY_ROWS"),
        (Limits(max_columns=1), "TOO_MANY_COLUMNS"),
    ],
)
def test_limits(limits: Limits, expected: str) -> None:
    assert error_code(b"a,b\n1,2\n3,4\n", limits) == expected


def test_duplicate_names_renamed_only_with_consent() -> None:
    parsed = dataset("a,a,a_2\n1,2,3\n", rename_duplicates=True)

    assert list(parsed.frame.columns) == ["a", "a_3", "a_2"]
    assert "DUPLICATE_COLUMNS_RENAMED" in codes(parsed.warnings)


def test_bom_and_explicit_encoding() -> None:
    assert list(parse_csv(b"\xef\xbb\xbfa,b\n1,2\n", CsvOptions(), LIMITS).frame) == ["a", "b"]
    latin = parse_csv("ville\nOrléans\n".encode("latin-1"), CsvOptions(encoding="latin-1"), LIMITS)
    assert latin.frame["ville"][0] == "Orléans"


def test_semicolon_with_comma_decimals() -> None:
    parsed = dataset("a;b\n1,5;2\n2,5;3\n")

    assert (parsed.delimiter, parsed.decimal) == (";", ",")
    assert parsed.frame["a"].tolist() == [1.5, 2.5]
    assert "COMMA_DECIMAL" in codes(parsed.warnings)


def test_column_types_and_missing_tokens() -> None:
    parsed = dataset(
        "num,flag,day,zip,word,none,inf\n"
        "1,true,2026-01-02,00123,x,,inf\n"
        "NA,false,2026-01-03,00456,y,NA,2\n"
        "3e2,true,2026-01-04,00789,z,,-Infinity\n"
    )
    kinds = {c.name: c.kind for c in parsed.columns}

    assert kinds == {
        "num": "numeric",
        "flag": "boolean",
        "day": "datetime",
        "zip": "text",
        "word": "text",
        "none": "empty",
        "inf": "numeric",
    }
    num = parsed.column("num")
    assert num is not None and num.missing == 1 and num.missing_tokens == {"NA": 1}
    inf = parsed.column("inf")
    assert inf is not None and inf.infinite == 2
    assert "LEADING_ZEROS" in codes(parsed.warnings)


def test_na_can_be_kept_as_a_value() -> None:
    parsed = dataset("country,x\nNA,1\nIN,2\n", missing_tokens=[""])

    assert parsed.frame["country"].tolist() == ["NA", "IN"]


def test_mostly_numeric_text_is_not_coerced() -> None:
    rows = "\n".join(str(i) for i in range(20))
    parsed = dataset(f"a\n{rows}\noops\n")

    assert parsed.columns[0].kind == "text"
    assert "MOSTLY_NUMERIC_TEXT" in codes(parsed.warnings)


def test_duplicate_rows_and_fingerprints() -> None:
    unix = dataset("a,b\n1,2\n1,2\n")
    windows = dataset("a,b\r\n1,2\r\n1,2\r\n")

    assert unix.duplicate_rows == 1 and len(unix.frame) == 2
    assert unix.content_sha256 == windows.content_sha256
    assert unix.file_sha256 != windows.file_sha256
    assert dataset("a,b\n12,\n").content_sha256 != dataset("a,b\n1,2\n").content_sha256


@settings(max_examples=300, deadline=None)
@given(st.binary(max_size=300))
def test_parser_only_fails_in_described_ways(data: bytes) -> None:
    try:
        parse_csv(data, CsvOptions(), LIMITS)
    except MLError as error:
        assert error.message


def test_profile_matches_numpy_reference() -> None:
    values = [1.0, 2, 3, 4, 100]
    parsed = dataset("x,k\n" + "\n".join(f"{v},7" for v in values))
    x, k = profile_columns(parsed)

    assert x.numeric is not None
    assert x.numeric.mean == pytest.approx(np.mean(values))
    assert x.numeric.std == pytest.approx(np.std(values, ddof=1))
    assert x.numeric.iqr_outliers == 1
    assert sum(x.numeric.histogram_counts) == 5
    assert "constant" in k.flags
    assert k.numeric is not None and k.numeric.robust_z_outliers is None


def test_correlation_of_constant_column_is_undefined() -> None:
    parsed = dataset("x,y,k\n1,2,5\n2,4,5\n3,6,5\n")
    matrix = correlation_matrix(parsed)

    assert matrix.values[0][1] == pytest.approx(1.0)
    assert matrix.values[0][2] is None
