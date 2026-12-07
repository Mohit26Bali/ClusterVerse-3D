"""Explicit preprocessing: every change is requested by the user and reported back."""

from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import Field, field_validator
from sklearn.preprocessing import MinMaxScaler, RobustScaler, StandardScaler

from app.ml.common import FloatArray, IntArray, MLError, Notice, StrictModel
from app.ml.ingestion.csv_reader import ParsedDataset

ScalerName = Literal["none", "standard", "minmax", "robust"]

# Squared distances overflow double precision somewhere beyond this magnitude.
MAX_MAGNITUDE = 1e150
HEAVY_IMPUTATION_FRACTION = 0.3
UNSCALED_RANGE_RATIO = 100.0


class PreprocessingConfig(StrictModel):
    features: tuple[str, ...] = Field(min_length=1)
    scaler: ScalerName
    non_finite: Literal["reject", "as_missing", "drop_rows"] = "reject"
    missing: Literal["reject", "mean", "median", "drop_rows"] = "reject"
    drop_constant: bool = True

    @field_validator("features")
    @classmethod
    def unique_features(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(value)) != len(value):
            raise ValueError("features must not repeat")
        return value


@dataclass(frozen=True)
class FeatureChange:
    feature: str
    non_finite: int
    imputed: int
    fill_value: float | None


@dataclass(frozen=True)
class PreprocessingReport:
    rows_in: int
    rows_out: int
    rows_dropped: int
    cells_imputed: int
    rows_affected_by_imputation: int
    changes: list[FeatureChange]
    removed_constant_features: list[str]


@dataclass(frozen=True)
class PreprocessedData:
    X: FloatArray
    """Scaled matrix used for clustering, reduction and evaluation."""
    X_unscaled: FloatArray
    """Same rows and features after missing-value handling, in original units."""
    features: list[str]
    row_indices: IntArray
    """Position of each row of X in the uploaded data."""
    center: FloatArray
    scale: FloatArray
    config: PreprocessingConfig
    report: PreprocessingReport
    warnings: list[Notice]

    def to_original_units(self, points: FloatArray) -> FloatArray:
        """Invert the (affine) scaling, for example for centroids."""
        return np.asarray(points * self.scale + self.center, dtype=np.float64)


def _scaler_parameters(X: FloatArray, name: ScalerName) -> tuple[FloatArray, FloatArray]:
    """Return center and scale such that x' = (x - center) / scale."""
    if name == "standard":
        standard = StandardScaler().fit(X)
        return np.asarray(standard.mean_), np.asarray(standard.scale_)
    if name == "minmax":
        minmax = MinMaxScaler().fit(X)
        return np.asarray(minmax.data_min_), 1.0 / np.asarray(minmax.scale_)
    if name == "robust":
        robust = RobustScaler().fit(X)
        return np.asarray(robust.center_), np.asarray(robust.scale_)
    return np.zeros(X.shape[1]), np.ones(X.shape[1])


def _select(dataset: ParsedDataset, features: tuple[str, ...]) -> FloatArray:
    for name in features:
        info = dataset.column(name)
        if info is None:
            raise MLError("UNKNOWN_FEATURE", f"There is no column named '{name}'.", "features")
        if info.kind == "empty":
            raise MLError(
                "ALL_MISSING_FEATURE", f"'{name}' has no values. Deselect it.", "features"
            )
        if info.kind != "numeric":
            raise MLError(
                "NON_NUMERIC_FEATURE",
                f"'{name}' is {info.kind}, not numeric. Categories are not converted to numbers.",
                "features",
            )
    return np.array(dataset.frame[list(features)].to_numpy(dtype=np.float64), copy=True)


def preprocess(dataset: ParsedDataset, config: PreprocessingConfig) -> PreprocessedData:
    features = list(config.features)
    raw = _select(dataset, config.features)
    rows_in = raw.shape[0]
    notices: list[Notice] = []

    infinite = np.isinf(raw)
    if infinite.any() and config.non_finite == "reject":
        raise MLError(
            "INFINITE_VALUES",
            f"{int(infinite.sum())} infinite value(s) in the selection. "
            "Choose to treat them as missing or to drop those rows.",
            "non_finite",
        )
    drop = np.zeros(rows_in, dtype=bool)
    if config.non_finite == "drop_rows":
        drop |= infinite.any(axis=1)
    missing = np.isnan(raw)
    if config.non_finite == "as_missing":
        missing |= infinite
    if missing.any():
        if config.missing == "reject":
            raise MLError(
                "MISSING_VALUES",
                f"{int(missing.sum())} missing value(s) in the selection. "
                "Choose mean imputation, median imputation or dropping rows.",
                "missing",
            )
        if config.missing == "drop_rows":
            drop |= missing.any(axis=1)

    keep = np.flatnonzero(~drop)
    if keep.size == 0:
        raise MLError("NO_ROWS_LEFT", "Dropping incomplete rows would remove every row.", "missing")
    X = raw[keep]
    missing = missing[keep]
    dropped = rows_in - keep.size
    if dropped:
        notices.append(
            Notice(
                "ROWS_DROPPED",
                f"{dropped} of {rows_in} rows were dropped. Results describe only the rest, "
                "which may not be representative.",
            )
        )

    changes: list[FeatureChange] = []
    for j, name in enumerate(features):
        gaps = missing[:, j]
        count = int(gaps.sum())
        fill: float | None = None
        if count:
            observed = X[~gaps, j]
            if observed.size == 0:
                raise MLError(
                    "ALL_MISSING_FEATURE",
                    f"'{name}' has no usable values to impute from.",
                    "features",
                )
            fill = float(observed.mean() if config.missing == "mean" else np.median(observed))
            X[gaps, j] = fill
            if count / keep.size > HEAVY_IMPUTATION_FRACTION:
                notices.append(
                    Notice(
                        "HEAVY_IMPUTATION",
                        f"{count / keep.size:.0%} of '{name}' was imputed, which can create an "
                        "artificial dense group.",
                        {"feature": name},
                    )
                )
        non_finite = int(infinite[:, j].sum())
        if count or non_finite:
            changes.append(FeatureChange(name, non_finite, count, fill))
    cells = int(missing.sum())
    if cells:
        notices.append(
            Notice(
                "VALUES_IMPUTED",
                f"{cells} value(s) were replaced by the feature {config.missing}.",
            )
        )

    if np.abs(X).max() > MAX_MAGNITUDE:
        raise MLError(
            "VALUES_TOO_LARGE",
            "Some values are too large for reliable distance calculations. Rescale them first.",
        )

    constant = np.ptp(X, axis=0) == 0
    removed: list[str] = []
    if constant.any():
        names = [f for f, c in zip(features, constant, strict=True) if c]
        listed = ", ".join(names)
        if config.drop_constant:
            removed = names
            features = [f for f in features if f not in removed]
            X = X[:, ~constant]
            if not features:
                raise MLError(
                    "NO_USABLE_FEATURES", "Every selected feature is constant.", "features"
                )
            notices.append(
                Notice("CONSTANT_FEATURES_REMOVED", f"Removed constant feature(s): {listed}.")
            )
        else:
            notices.append(Notice("CONSTANT_FEATURES_KEPT", f"Constant feature(s) kept: {listed}."))

    center, scale = _scaler_parameters(X, config.scaler)
    scaled = np.asarray((X - center) / scale, dtype=np.float64)
    if config.scaler == "robust":
        q1, q3 = np.percentile(X, [25, 75], axis=0)
        flat = (q3 == q1) & (np.ptp(X, axis=0) > 0)
        if flat.any():
            names = [f for f, z in zip(features, flat, strict=True) if z]
            notices.append(
                Notice(
                    "ZERO_IQR",
                    f"Interquartile range is zero for {', '.join(names)}, so robust scaling "
                    "leaves their spread unscaled.",
                    {"features": names},
                )
            )
    if config.scaler == "none":
        spreads = np.ptp(X, axis=0)
        spreads = spreads[spreads > 0]
        if spreads.size > 1 and spreads.max() / spreads.min() > UNSCALED_RANGE_RATIO:
            notices.append(
                Notice(
                    "UNSCALED_RANGES",
                    "Feature ranges differ by more than 100 times and no scaling is applied. "
                    "Distances will be dominated by the widest features.",
                )
            )

    report = PreprocessingReport(
        rows_in=rows_in,
        rows_out=int(keep.size),
        rows_dropped=int(dropped),
        cells_imputed=cells,
        rows_affected_by_imputation=int(missing.any(axis=1).sum()),
        changes=changes,
        removed_constant_features=removed,
    )
    return PreprocessedData(
        X=scaled,
        X_unscaled=X,
        features=features,
        row_indices=keep.astype(np.int64),
        center=center,
        scale=scale,
        config=config,
        report=report,
        warnings=notices,
    )
