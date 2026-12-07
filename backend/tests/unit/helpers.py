from collections.abc import Sequence

from app.core.config import Limits
from app.ml.common import Notice
from app.ml.ingestion.csv_reader import CsvOptions, ParsedDataset, parse_csv

LIMITS = Limits()


def dataset(text: str, **options: object) -> ParsedDataset:
    return parse_csv(text.encode(), CsvOptions.model_validate(options), LIMITS)


def codes(notices: Sequence[Notice]) -> set[str]:
    return {n.code for n in notices}
