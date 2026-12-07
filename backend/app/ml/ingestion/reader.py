"""Read a stored upload according to what it actually contains."""

from app.core.config import Limits
from app.ml.ingestion.csv_reader import CsvOptions, ParsedDataset, parse_csv
from app.ml.ingestion.excel_reader import ZIP_SIGNATURE, parse_excel


def parse_dataset(data: bytes, options: CsvOptions, limits: Limits) -> ParsedDataset:
    parser = parse_excel if data.startswith(ZIP_SIGNATURE) else parse_csv
    return parser(data, options, limits)
