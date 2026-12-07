"""Dataset and preprocessing responses."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.results import Out, PreprocessingReportOut


class ColumnOut(Out):
    name: str
    kind: Literal["numeric", "boolean", "datetime", "text", "empty"]
    missing: int
    missing_tokens: dict[str, int]
    infinite: int


class DatasetSummary(BaseModel):
    id: str
    name: str
    size_bytes: int
    n_rows: int
    n_columns: int
    fingerprint: str
    is_sample: bool
    created_at: datetime
    expires_at: datetime


class DatasetDetail(DatasetSummary):
    columns: list[ColumnOut]
    encoding: str
    delimiter: str
    decimal: str
    duplicate_rows: int
    sheet: str | None
    sheets: list[str]
    """Excel only: the sheet that was read and all sheets in the workbook."""


class DatasetList(BaseModel):
    items: list[DatasetSummary]


class DatasetPreview(BaseModel):
    columns: list[str]
    rows: list[list[float | str | None]]
    """Infinite numbers appear as the text 'inf' or '-inf'; missing cells are null."""
    offset: int
    total: int


class NumericSummaryOut(Out):
    count: int
    mean: float | None
    std: float | None
    minimum: float | None
    q1: float | None
    median: float | None
    q3: float | None
    maximum: float | None
    histogram_counts: list[int]
    histogram_edges: list[float]
    iqr_outliers: int | None
    robust_z_outliers: int | None


class ColumnProfileOut(Out):
    info: ColumnOut
    unique: int
    flags: list[str]
    numeric: NumericSummaryOut | None
    top_values: list[tuple[str, int]]


class CorrelationOut(Out):
    columns: list[str]
    values: list[list[float | None]]
    method: str


class DatasetStatistics(BaseModel):
    columns: list[ColumnProfileOut]
    correlation: CorrelationOut
    duplicate_rows: int


class FeaturePreview(BaseModel):
    feature: str
    before: NumericSummaryOut
    """The uploaded values."""
    after: NumericSummaryOut
    """The values that algorithms would receive."""
    center: float
    scale: float


class PreprocessingPreview(BaseModel):
    features: list[str]
    report: PreprocessingReportOut
    summaries: list[FeaturePreview]
    head: list[list[float]]
    head_row_indices: list[int]


class SampleOut(BaseModel):
    name: str
    title: str
    description: str
    label_column: str


class SampleList(BaseModel):
    items: list[SampleOut]
