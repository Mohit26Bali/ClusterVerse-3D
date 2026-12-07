# ClusterVerse: Testing Strategy

Status: proposal, awaiting approval (Phase 0).

## 1. Oracles

Expected values come from, in order: hand derivation on tiny fixtures; an independent NumPy
implementation written in the test; SciPy or scikit-learn reference calls. Calling the same function
the code wraps proves only wiring, so metrics are also checked against independent implementations.
Floats use stated tolerances. Partitions are compared up to label permutation (ARI = 1).

## 2. Layers

| Layer | Tool | Focus |
|---|---|---|
| Unit and reference | pytest | `ml/` correctness |
| Property | hypothesis | Row permutation, scaler invariants, J non-increasing in traced Lloyd, parser never crashes |
| API | pytest, httpx2 | Contract, errors, limits, isolation |
| Contract | Postman CLI, local only | Collection against the running server |
| Frontend | Vitest, Testing Library, msw | Forms, states, colour mapping, unavailable metrics |
| End to end | Playwright | Upload → preprocess → run → visualise → compare → save → reopen |
| Accessibility | axe-core | Main pages |

## 3. Required cases

| Area | Cases |
|---|---|
| K-Means | Cluster count; k < 1 and k > n; duplicates; identical rows; constant features; seeds; max_iter reached; k = 1; traced parity with sklearn |
| DBSCAN | Separated blobs; moons; all noise; one cluster; hand-built core/border/noise; ambiguous border under reordering; invalid ε and min_samples; cosine zero vector; k-distance convention; preflight refusal |
| Hierarchical | Each linkage and valid metric against SciPy; Ward with Manhattan or cosine rejected; invalid k; duplicates; n = 2; tied heights; dendrogram matrix validity |
| PCA | Component limits; ratios sum ≤ 1; full set reconstructs; eigen-decomposition parity up to sign; p < 3 rejects 3D; constant data |
| t-SNE / UMAP | Parameter bounds; 2D and 3D shapes; same-seed repeatability; small n |
| Metrics | One cluster; all noise; one cluster plus noise; two valid clusters; all singletons; coincident centroids; zero within-dispersion; non-finite input; coverage arithmetic; sampled silhouette labelled |
| Preprocessing | Each formula by hand; zero variance; zero IQR; imputation counts; row index alignment; original unchanged |
| Ingestion | Wrong content; empty; header only; malformed rows; duplicate names; bad encoding; BOM; all-null column; infinities; text columns; oversize; ZIP bomb (Excel phase) |
| System | Invalid requests; session isolation on every resource; path traversal in filenames; cancellation; timeout; no traceback in errors; CSV formula export |

## 4. Gates

- A phase ends only when its tests pass. No skipped or expected-failure mathematical tests without a
  written reason that you accept.
- Backend: ruff, mypy, pytest with coverage; target ≥ 90% line coverage for `ml/`.
- Frontend: type check, lint, Vitest, production build.
- Generated API types must match the committed file.
- Tests that need identical stochastic output pin threads and run on the same machine.
