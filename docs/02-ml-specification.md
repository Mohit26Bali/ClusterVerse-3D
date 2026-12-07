# ClusterVerse: ML Mathematical Specification

Status: proposal, awaiting approval (Phase 0).

## 0. Behaviour verified before writing this

Probed with Python 3.12.3, scikit-learn 1.9.1, NumPy 2.5.5, SciPy 1.18.1.

| Finding | Consequence |
|---|---|
| `davies_bouldin_score` returned **0.0** (the best possible value) for two clusters with identical centroids | Detect coincident centroids; report unavailable |
| `calinski_harabasz_score` returned **1.0** when within-cluster dispersion was zero | The ratio is undefined there; report unavailable |
| `silhouette_score` returned 0.0 when every point was identical | Report unavailable, reason `degenerate_data` |
| `AgglomerativeClustering(compute_distances=True).distances_` matched SciPy `linkage` heights exactly for all four linkages (random 120×4 data) | The dendrogram can come from the fitted model. SciPy is the test oracle, not a second implementation |
| A hand-written Lloyd loop from the same initial centroids matched sklearn centroids to 4e-16 and gave equal labels; iteration counts differed by one (5 vs 6) | Traced replay is viable; define iteration counting explicitly |
| A DBSCAN border point changed cluster when row order was reversed | Flag ambiguous border points |
| `RobustScaler` used scale 1.0 for a non-constant column with zero IQR (values stayed up to 100) | Warn; the column is effectively unscaled |
| PCA on constant data produced NaN variance ratios | Block before fitting |
| `KMeans` returned 2 distinct labels for k=3 with 2 distinct points, with a warning | Report effective cluster count |
| `TSNE(max_iter=250)` (found in Phase 2) ran only early exaggeration and reported a KL divergence of 1.8e308 | Require `max_iter` ≥ 500 |

Each becomes a regression test in Phase 2.

## 1. Notation and pipeline order

n samples, p selected features. All computation is float64.

```
parse → select features → handle non-finite → handle missing → remove constants → scale → X'
X' → clustering → labels → evaluation (in X')
X' → reduction → 2D/3D coordinates (display only)
```

Every step returns a new array and a report of what it changed. Original row indices are carried
through, so dropped rows never misalign labels. Labels, metrics and plots refer to the same X'.

## 2. Ingestion rules

- Detect type from content: reject binary data in a `.csv`; check ZIP structure for `.xlsx`.
- Decode strictly (UTF-8 and UTF-8 with BOM). On failure, suggest an encoding and require confirmation.
- Read the header with the `csv` module before pandas, because pandas renames duplicates silently.
  Duplicates are rejected, or renamed only with consent.
- Rows with the wrong field count are errors with line numbers, never skipped.
- Delimiter and decimal separator are detected, shown and overridable.
- Show which tokens were read as missing; `NA` can be a real value.
- Booleans, dates and numeric-looking text are not numeric features without explicit conversion.
- Flag likely identifiers (unique integers) and low-cardinality integers (likely category codes).
- Categorical columns are excluded in the MVP. No integer encoding.

## 3. Preprocessing

| Step | Definition | Edge handling |
|---|---|---|
| Non-finite | User chooses: treat ±inf as missing, drop rows, or cancel | Never automatic |
| Missing | Mean, median or drop rows. No default | Report cells, rows and features affected. All-null columns cannot be imputed. Warn on heavy missingness |
| Constants | Range zero after imputation | Removal is listed and shown |
| Standard | z = (x − μ)/σ, with **population** σ (ddof=0), as sklearn | Descriptive tables use sample std (ddof=1) and say so |
| MinMax | x' = (x − min)/(max − min) | Sensitive to extremes |
| Robust | x' = (x − median)/(Q3 − Q1) | Zero IQR warning |
| None | Raw values | Warn when feature ranges differ by orders of magnitude |

Mean imputation shrinks variance and can create an artificial dense spot, which affects distances and
density. Duplicate rows are reported and never removed automatically; they add weight to centroids and
density.

Outlier analysis (1.5×IQR and robust z-score) is descriptive. Nothing is removed without a choice.

Comparing before and after scaling: show label agreement (ARI) and each space's own metrics. Metric
values from different spaces are not ranked against each other.

## 4. K-Means

Minimise J = Σᵢ Σ_{x∈Cᵢ} ‖x − μᵢ‖².

- Parameters: k, `init` (`k-means++`, `random`), `n_init` (default 10, explicit), `max_iter`, `tol`,
  `random_state`. Algorithm: Lloyd.
- Validation: 1 ≤ k ≤ n. Warn when k exceeds the number of distinct rows and report non-empty clusters.
- J is a local minimum; different seeds can differ.
- Convergence: sklearn does not report which criterion stopped it. We report `n_iter_` and
  `reached_max_iter`; hitting the limit is shown as "convergence not confirmed".
- `tol` is relative to the mean feature variance in sklearn.
- Centroids are also shown in original units (valid for these affine scalers). With imputation they
  reflect imputed values.

**K selection.** Inertia against k (never increases at the true optimum, though local minima can break
this) and silhouette for k ≥ 2. An elbow heuristic, if shown, is labelled a heuristic and may report
"no clear elbow". No k is declared optimal.

**Traced simulator.** Our own Lloyd implementation records initial centroids, distances, assignments,
updates and J per step. It documents empty-cluster handling and the stopping rule. Initial centroids
come from `sklearn.cluster.kmeans_plusplus` (greedy variant, explained in the UI) or random rows. The
same initial array is passed to sklearn with `n_init=1` and a parity badge shows whether results agree
within tolerance. The simulator is labelled as a separate run: sklearn does not expose the history or
winning start of a multi-start fit. Frames are discrete real states; any tween is visual only and
off in "exact steps" mode. If p > 2, states are drawn in a PCA projection (the projected centroid is
the mean of the projected members) while distances are computed in p dimensions.

## 5. DBSCAN

- N_ε(x) = { y : d(x, y) ≤ ε }, **including x**. x is core if |N_ε(x)| ≥ `min_samples`.
- Border: not core, within ε of a core point. Noise: label −1.
- Validation: ε > 0 and finite; integer `min_samples` ≥ 1 (warn at 1 and 2, and when above n).
- Metrics: Euclidean, Manhattan, cosine. Cosine rejects zero vectors and explains its geometry.
- Zero clusters, all noise and one cluster are valid results.
- Ambiguous border points (within ε of cores from two or more clusters) are flagged.
- Preflight: estimate mean neighbour count on a seeded sample and refuse runs that would exceed memory.
- k-distance graph: distance to the `min_samples`-th neighbour **counting the point itself**, sorted.
  With this convention a point is core exactly when its value ≤ ε. No ε is chosen automatically.
- ε circles or spheres are drawn only when p equals the plot dimension, the metric is Euclidean and
  axes have equal scale. Never in PCA, t-SNE or UMAP views of higher-dimensional data.
- No convex hulls as "boundaries": DBSCAN defines none, and its clusters may be non-convex.

## 6. Agglomerative hierarchical

| Linkage | Distance between clusters | Metrics |
|---|---|---|
| Ward | Increase in within-cluster sum of squares | Euclidean only |
| Complete | Maximum pairwise | Euclidean, Manhattan, cosine |
| Average | Mean pairwise | Euclidean, Manhattan, cosine |
| Single | Minimum pairwise (chaining) | Euclidean, Manhattan, cosine |

- Validation: 1 ≤ k ≤ n, n ≥ 2. Cosine rejects zero vectors.
- Fit with `compute_full_tree=True, compute_distances=True`.
- Dendrogram: build the linkage matrix from `children_`, `distances_` and subtree sizes; use SciPy
  `dendrogram(no_plot=True)` for coordinates only. Truncated trees are labelled.
- Ward heights follow SciPy's convention; they are not raw sums of squares. The axis says so.
- Cutting is by **number of clusters** (undo the last k−1 merges). With tied heights no distance
  threshold gives that k; the UI says the cut depends on tie-breaking.
- Duplicates and ties can make trees depend on row order.
- The model has no `predict`; new points are not assigned.

## 7. Evaluation

Every metric returns `{value, status, reason, n_used, n_excluded, distance, estimated}`.

| Metric | Definition | Direction |
|---|---|---|
| Silhouette | mean of s(i) = (b−a)/max(a,b); singletons score 0 | Higher, range −1 to 1 |
| Davies-Bouldin | mean over clusters of max (Sᵢ+Sⱼ)/Mᵢⱼ | Lower |
| Calinski-Harabasz | [B/(k−1)] / [W/(n−k)] | Higher |
| Inertia | J | K-Means only |

Silhouette distance blocks are capped at 128 MiB (the library default is 1 GiB). Davies-Bouldin is
computed in blocks, because DBSCAN can return tens of thousands of clusters.

Availability: 2 ≤ k ≤ n−1 on the evaluated points. Unavailable reasons: `single_cluster`,
`all_noise`, `too_few_points`, `all_singletons`, `coincident_centroids`,
`zero_within_dispersion`, `degenerate_data`, `exceeds_limit`.

**Noise.** −1 is never a cluster. DBSCAN metrics use non-noise points, with coverage shown beside the
value.

**Fair comparison.**
- All algorithms in a comparison share the same rows, features and preprocessing.
- Excluding noise usually flatters scores. The Studio offers two views: *native* (each on its own
  covered points) and *common subset* (all evaluated on the points DBSCAN did not mark as noise, which
  is itself a DBSCAN-chosen subset, and the UI says so).
- Cross-algorithm metrics use Euclidean distance. For a non-Euclidean run, silhouette in the run's own
  metric is shown separately.
- Davies-Bouldin and Calinski-Harabasz are centroid-based, and all three favour compact convex
  clusters. A correct two-moons result can score worse than a wrong convex split; the education mode
  demonstrates this.
- No composite score and no overall "winner".
- Execution time is wall-clock fit time on this machine, excluding queueing and warm-up, and is not a
  benchmark.
- Runs from different datasets, features or preprocessing are shown side by side with a "not directly
  comparable" notice.

**Label colours.** Cluster ids are arbitrary. For display, labels are matched to a reference run by
maximum overlap (Hungarian assignment) so colours align. Stored labels are never changed. Matching is
not a claim that two clusters mean the same thing. Agreement between runs is reported as ARI.

**Optional external check (proposed).** The user may mark a held-out label column, excluded from
features, to get ARI and NMI. It is presented as agreement with that column, not as truth.

## 8. Dimensionality reduction

Display only by default. Clustering on an embedding requires an explicit toggle and warning; the
result is tagged `space: reduced`, and so are its metrics.

**PCA.** Eigenvectors of the covariance of centred X'. It centres but does not scale. Use a
deterministic solver (`full`). 1 ≤ components ≤ min(n, p); 2D needs p ≥ 2 and 3D needs p ≥ 3; at
most n−1 components carry variance. Ratios are relative to total variance. Show eigenvectors
(contributions) and loadings (eigenvector × √eigenvalue) as distinct quantities. Component signs are
arbitrary. Show variance not retained.

**t-SNE.** 0 < perplexity < n (warn when 3·perplexity ≥ n−1); `max_iter` ≥ 500; Barnes-Hut for 2D and
3D. Store seed, init, learning rate, iterations run and KL divergence. Global distances, cluster sizes
and gaps are not reliable. KL values are not comparable across perplexities. New points cannot be
projected.

**UMAP.** umap-learn 0.6.0 runs with `compatibility_layout=True` (the 0.5.x pipeline), set
explicitly and stored with each result, because the library announces that its default will change
embeddings. 2 ≤ `n_neighbors` < n (rejected rather than silently truncated); 0 ≤ `min_dist` ≤ spread;
`n_components` 2 or 3 and n large enough for the chosen initialisation. A fixed seed forces
single-threaded execution. Warn on disconnected neighbour graphs. Global geometry is not guaranteed.

**Reproducibility.** Fixed seeds are tested for repeatability on the same machine, versions and thread
settings. Bit-identical results across platforms are not promised.

## 9. Pitfall checklist

1. Silent imputation, encoding, scaling, row dropping or subsampling.
2. Noise treated as a cluster.
3. Library fallback values shown as real scores (section 0).
4. Metrics compared across different feature spaces.
5. Clustering on embeddings by accident.
6. Circles, hulls or centroids drawn in spaces where they have no meaning. Centroids are not overlaid
   on t-SNE or UMAP.
7. Identifier columns dominating distances.
8. High p: distances concentrate and ε becomes hard to choose; warn.
9. One-hot encoding (future) changes distance geometry and weights.
10. Arbitrary label ids causing false "differences" between runs.
11. Row-order dependence (DBSCAN borders, hierarchical ties).
12. Very large magnitudes overflowing squared distances; validate and require scaling.
