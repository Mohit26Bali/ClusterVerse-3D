"""Built-in example data, always labelled as such. Group columns are text, never features."""

import io
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pandas as pd
from sklearn.datasets import load_iris, load_wine, make_blobs, make_moons


@dataclass(frozen=True)
class Sample:
    title: str
    description: str
    label_column: str
    build: Callable[[], pd.DataFrame]


def _bundled(loader: Callable[[], Any], label: str) -> pd.DataFrame:
    data = loader()
    frame = pd.DataFrame(data.data, columns=list(data.feature_names))
    frame[label] = [str(data.target_names[t]) for t in data.target]
    return frame


def _generated(points: object, groups: object) -> pd.DataFrame:
    frame = pd.DataFrame(points, columns=["x", "y"])
    frame["true_group"] = [f"group_{g}" for g in groups]  # type: ignore[attr-defined]
    return frame


SAMPLES: dict[str, Sample] = {
    "iris": Sample(
        "Iris measurements",
        "150 flowers, four measurements, three species. Fisher's classic dataset.",
        "species",
        lambda: _bundled(load_iris, "species"),
    ),
    "wine": Sample(
        "Wine chemistry",
        "178 wines, thirteen chemical measurements on very different scales.",
        "cultivar",
        lambda: _bundled(load_wine, "cultivar"),
    ),
    "blobs": Sample(
        "Synthetic blobs",
        "Generated data: 300 points in three round groups.",
        "true_group",
        lambda: _generated(*make_blobs(n_samples=300, centers=3, random_state=7)),
    ),
    "moons": Sample(
        "Synthetic two moons",
        "Generated data: two interleaved crescents, a hard case for centroid methods.",
        "true_group",
        lambda: _generated(*make_moons(n_samples=300, noise=0.06, random_state=7)),
    ),
}


def sample_csv(name: str) -> bytes:
    buffer = io.StringIO()
    SAMPLES[name].build().to_csv(buffer, index=False, lineterminator="\n")
    return buffer.getvalue().encode()
