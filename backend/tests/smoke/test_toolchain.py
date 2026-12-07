"""Phase 1 smoke tests: confirm the pinned numerical stack works on this machine."""

import numpy as np
import pytest
import umap
from sklearn.datasets import make_blobs
from threadpoolctl import threadpool_limits


@pytest.mark.parametrize("n_components", [2, 3])
def test_umap_runs_and_repeats_with_a_fixed_seed(n_components: int) -> None:
    X, _ = make_blobs(n_samples=200, n_features=6, centers=3, random_state=0)

    def embed() -> np.ndarray:
        reducer = umap.UMAP(
            n_components=n_components,
            n_neighbors=15,
            random_state=42,
            n_jobs=1,
            # umap-learn 0.6: pin the layout pipeline so a new default cannot change results.
            compatibility_layout=True,
        )
        return np.asarray(reducer.fit_transform(X))

    with threadpool_limits(limits=1):
        first, second = embed(), embed()

    assert first.shape == (200, n_components)
    assert np.isfinite(first).all()
    np.testing.assert_allclose(first, second, rtol=0, atol=1e-6)
