"""Descriptive statistics for the Data Explorer. Nothing here changes the data."""

from dataclasses import dataclass

import numpy as np

from app.ml.common import FloatArray
from app.ml.ingestion.csv_reader import ColumnInfo, ParsedDataset

MAX_HISTOGRAM_BINS = 50
HIGH_MISSING_FRACTION = 0.3


@dataclass(frozen=True)
class NumericSummary:
    count: int
    mean: float | None
    std: float | None
    """Sample standard deviation (ddof=1)."""
    minimum: float | None
    q1: float | None
    median: float | None
    q3: float | None
    maximum: float | None
    histogram_counts: list[int]
    histogram_edges: list[float]
    iqr_outliers: int | None
    robust_z_outliers: int | None
    """None when the median absolute deviation is zero."""


@dataclass(frozen=True)
class ColumnProfile:
    info: ColumnInfo
    unique: int
    flags: list[str]
    numeric: NumericSummary | None
    top_values: list[tuple[str, int]]


@dataclass(frozen=True)
class CorrelationMatrix:
    columns: list[str]
    values: list[list[float | None]]
    method: str


def summarise_numeric(values: FloatArray) -> NumericSummary:
    """Summary of the finite values only; missing and infinite counts are reported separately."""
    finite = values[np.isfinite(values)]
    n = int(finite.size)
    if n == 0:
        return NumericSummary(0, None, None, None, None, None, None, None, [], [], None, None)
    q1, median, q3 = (float(q) for q in np.percentile(finite, [25, 50, 75]))
    bins = min(len(np.histogram_bin_edges(finite, bins="sturges")) - 1, MAX_HISTOGRAM_BINS)
    counts, edges = np.histogram(finite, bins=bins)
    iqr = q3 - q1
    outside = (finite < q1 - 1.5 * iqr) | (finite > q3 + 1.5 * iqr)
    mad = float(np.median(np.abs(finite - median)))
    robust = None if mad == 0 else int((np.abs(0.6745 * (finite - median) / mad) > 3.5).sum())
    return NumericSummary(
        count=n,
        mean=float(finite.mean()),
        std=float(finite.std(ddof=1)) if n > 1 else None,
        minimum=float(finite.min()),
        q1=q1,
        median=median,
        q3=q3,
        maximum=float(finite.max()),
        histogram_counts=[int(c) for c in counts],
        histogram_edges=[float(e) for e in edges],
        iqr_outliers=int(outside.sum()),
        robust_z_outliers=robust,
    )


def profile_columns(dataset: ParsedDataset) -> list[ColumnProfile]:
    rows = len(dataset.frame)
    profiles = []
    for info in dataset.columns:
        series = dataset.frame[info.name]
        unique = int(series.nunique(dropna=True))
        flags = []
        if info.kind == "empty":
            flags.append("all_missing")
        elif unique == 1:
            flags.append("constant")
        if info.missing / rows > HIGH_MISSING_FRACTION:
            flags.append("high_missing")
        numeric = None
        top: list[tuple[str, int]] = []
        if info.kind == "numeric":
            values = series.to_numpy(dtype=np.float64, copy=True)
            numeric = summarise_numeric(values)
            finite = values[np.isfinite(values)]
            integral = finite.size > 0 and bool(np.all(finite == np.round(finite)))
            if integral and unique == rows and rows > 20:
                flags.append("likely_identifier")
            elif integral and 2 < unique <= 10 and rows > 50:
                flags.append("possible_category_code")
        elif info.kind != "empty":
            top = [(str(k), int(v)) for k, v in series.value_counts().head(10).items()]
        profiles.append(ColumnProfile(info, unique, flags, numeric, top))
    return profiles


def correlation_matrix(dataset: ParsedDataset, method: str = "pearson") -> CorrelationMatrix:
    """Pairwise-complete correlations of numeric columns; undefined entries are None."""
    names = [c.name for c in dataset.columns if c.kind == "numeric"]
    numeric = dataset.frame[names].replace([np.inf, -np.inf], np.nan)
    matrix = numeric.corr(method=method, min_periods=2).to_numpy()
    values = [[float(v) if np.isfinite(v) else None for v in row] for row in matrix]
    return CorrelationMatrix(names, values, method)
