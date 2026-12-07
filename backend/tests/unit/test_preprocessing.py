import numpy as np
import pytest

from app.ml.common import MLError
from app.ml.preprocessing.pipeline import PreprocessingConfig, preprocess
from tests.unit.helpers import codes, dataset

DATA = "a,b,k,t\n1,10,5,x\n2,,5,y\n3,30,5,z\n10,40,5,w\n"


def config(**kwargs: object) -> PreprocessingConfig:
    base: dict[str, object] = {"features": ["a", "b"], "scaler": "none", "missing": "median"}
    return PreprocessingConfig.model_validate(base | kwargs)


def code_of(text: str, cfg: PreprocessingConfig) -> str:
    with pytest.raises(MLError) as raised:
        preprocess(dataset(text), cfg)
    return raised.value.code


def test_scaler_has_no_default() -> None:
    with pytest.raises(ValueError):
        PreprocessingConfig.model_validate({"features": ["a"]})


def test_missing_values_are_never_silently_imputed() -> None:
    assert code_of(DATA, config(missing="reject")) == "MISSING_VALUES"


@pytest.mark.parametrize(("method", "fill"), [("mean", 80 / 3), ("median", 30.0)])
def test_imputation_is_reported(method: str, fill: float) -> None:
    result = preprocess(dataset(DATA), config(missing=method))

    assert result.X[1, 1] == pytest.approx(fill)
    assert result.report.cells_imputed == 1
    assert result.report.changes[0].feature == "b"
    assert result.report.changes[0].fill_value == pytest.approx(fill)
    assert "VALUES_IMPUTED" in codes(result.warnings)


def test_dropping_rows_keeps_original_positions() -> None:
    result = preprocess(dataset(DATA), config(missing="drop_rows"))

    assert result.row_indices.tolist() == [0, 2, 3]
    assert result.report.rows_dropped == 1
    assert "ROWS_DROPPED" in codes(result.warnings)


def test_original_data_is_unchanged() -> None:
    parsed = dataset(DATA)
    before = parsed.frame.copy(deep=True)

    preprocess(parsed, config(scaler="standard", missing="mean"))

    assert parsed.frame.equals(before)


@pytest.mark.parametrize("scaler", ["none", "standard", "minmax", "robust"])
def test_scalers_match_their_formulas_and_invert(scaler: str) -> None:
    result = preprocess(dataset(DATA), config(scaler=scaler))
    x = result.X_unscaled
    expected = {
        "none": x,
        "standard": (x - x.mean(0)) / x.std(0, ddof=0),
        "minmax": (x - x.min(0)) / (x.max(0) - x.min(0)),
        "robust": (x - np.median(x, 0)) / np.subtract(*np.percentile(x, [75, 25], axis=0)),
    }[scaler]

    np.testing.assert_allclose(result.X, expected, atol=1e-12)
    np.testing.assert_allclose(result.to_original_units(result.X), x, atol=1e-12)


def test_constant_features() -> None:
    removed = preprocess(dataset(DATA), config(features=["a", "k"]))
    kept = preprocess(
        dataset(DATA), config(features=["a", "k"], drop_constant=False, scaler="standard")
    )

    assert removed.features == ["a"] and removed.report.removed_constant_features == ["k"]
    assert kept.X.shape[1] == 2 and np.all(kept.X[:, 1] == 0)
    assert code_of(DATA, config(features=["k"])) == "NO_USABLE_FEATURES"


def test_zero_iqr_warns() -> None:
    text = "a\n" + "0\n" * 9 + "100\n"
    result = preprocess(dataset(text), config(features=["a"], scaler="robust"))

    assert "ZERO_IQR" in codes(result.warnings)
    assert result.X.max() == 100


def test_unscaled_ranges_warn() -> None:
    result = preprocess(dataset("a,b\n0,0\n1,10000\n"), config())

    assert "UNSCALED_RANGES" in codes(result.warnings)


@pytest.mark.parametrize(("policy", "rows"), [("as_missing", [0, 1, 2]), ("drop_rows", [0, 2])])
def test_infinite_values_need_a_choice(policy: str, rows: list[int]) -> None:
    text = "a\n1\ninf\n3\n"
    assert code_of(text, config(features=["a"])) == "INFINITE_VALUES"

    result = preprocess(dataset(text), config(features=["a"], non_finite=policy))

    assert result.row_indices.tolist() == rows
    assert np.isfinite(result.X).all()


@pytest.mark.parametrize(
    ("features", "expected"), [(["t"], "NON_NUMERIC_FEATURE"), (["zz"], "UNKNOWN_FEATURE")]
)
def test_bad_feature_selection(features: list[str], expected: str) -> None:
    assert code_of(DATA, config(features=features)) == expected


def test_all_missing_feature_and_huge_values() -> None:
    assert code_of("a,b\n1,\n2,\n", config()) == "ALL_MISSING_FEATURE"
    assert code_of("a\n1e200\n0\n", config(features=["a"])) == "VALUES_TOO_LARGE"
