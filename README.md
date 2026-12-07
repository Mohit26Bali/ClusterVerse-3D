# ClusterVerse

**Explore the hidden structure of your data.**

ClusterVerse is an interactive clustering studio that runs on your own machine. Upload a CSV or Excel
file, inspect it, decide exactly how it is prepared, run K-Means, DBSCAN and hierarchical clustering,
watch each algorithm work step by step, project the data into 2D and 3D, and compare the algorithms
on the same footing.

It is built to teach as well as to compute. Nothing is applied silently, undefined scores are shown as
undefined, and no result is presented as the "right" grouping: internal metrics describe geometry,
not meaning.

| | |
| --- | --- |
| ![Overview](docs/screenshots/01-overview.png) | ![Data Explorer](docs/screenshots/02-data-explorer.png) |
| **Overview.** Start from a file or a labelled sample. | **Data Explorer.** Profiles, distributions, correlations, outliers. |
| ![Preprocessing](docs/screenshots/03-preprocessing.png) | ![Algorithm Lab](docs/screenshots/04-algorithm-lab.png) |
| **Preprocessing.** Every transformation is chosen and shown before and after. | **Algorithm Lab.** Metrics with reasons when unavailable, plus a plot. |
| ![Simulator](docs/screenshots/05-simulator.png) | ![Visual Lab](docs/screenshots/06-visual-lab.png) |
| **Learn step by step.** Recorded states of the real algorithm. | **Visual Lab.** PCA, t-SNE and UMAP, with their caveats. |
| ![Comparison Studio](docs/screenshots/07-comparison-studio.png) | ![Experiment History](docs/screenshots/08-experiment-history.png) |
| **Comparison Studio.** DBSCAN follows the crescents; the others cut across them. | **Experiment History.** Reopen, compare, export and rerun. |

The screenshots are taken from the running application on its built-in sample data.

### Neon theme

A switchable theme brightens the interface and adds glow to panels, buttons and centroid markers. Turn
it on with the button at the bottom of the sidebar, or under Settings. It is off by default, and your
choice is remembered. Data points never glow, and 3D plots have no halos.

| | | |
|---|---|---|
| ![Neon Algorithm Lab](docs/screenshots/neon-2-algorithm-lab.png) | ![Neon Visual Lab in 3D](docs/screenshots/neon-3-visual-lab.png) | ![Neon Comparison Studio](docs/screenshots/neon-4-comparison.png) |

Both themes use cluster colours that were checked for colour-vision differences and contrast against
their own backgrounds (see [docs/04-ui-design-system.md](docs/04-ui-design-system.md)).

## Contents

- [ClusterVerse](#clusterverse)
  - [Contents](#contents)
  - [Features](#features)
  - [Architecture](#architecture)
  - [Installation](#installation)
    - [Run](#run)
  - [Configuration](#configuration)
  - [Using your data](#using-your-data)
  - [Algorithms and mathematics](#algorithms-and-mathematics)
    - [Preprocessing](#preprocessing)
    - [K-Means](#k-means)
    - [DBSCAN](#dbscan)
    - [Hierarchical clustering](#hierarchical-clustering)
    - [Metrics](#metrics)
    - [Projections](#projections)
    - [Library behaviours the code guards against](#library-behaviours-the-code-guards-against)
  - [API](#api)
  - [Security and privacy](#security-and-privacy)
  - [Limits and performance](#limits-and-performance)
  - [Testing](#testing)
  - [Limitations](#limitations)
  - [Project documents](#project-documents)

## Features

| Section | What it does |
| --- | --- |
| **Overview** | Entry point, sample datasets, and the library versions the engine runs on |
| **Data Explorer** | Upload CSV, TSV or Excel (.xlsx); preview; column types; missing, infinite and duplicate counts; histograms; Pearson or Spearman correlation; outlier counts |
| **Preprocessing** | Choose features, missing-value handling, infinite-value handling, constant-feature removal, scaling (standard, min-max, robust or none) and optional sampling, with before and after views |
| **Algorithm Lab** | K-Means, DBSCAN and hierarchical clustering with validated parameters; elbow and silhouette exploration; k-distance graph; dendrogram; 2D and 3D plots; "does scaling change the answer?" |
| **Learn step by step** | Play, pause and step through K-Means, DBSCAN and hierarchical clustering using the algorithms' real intermediate states |
| **Visual Lab** | PCA (scree plot, eigenvectors, loadings), t-SNE and UMAP in 2D or 3D; colour by clusters or a feature; point details; optional clustering of the projection, behind an explicit warning |
| **Comparison Studio** | One shared pipeline for all three algorithms; aligned colours; two ways of scoring noise; agreement between groupings; optional held-out label column; plain notes on why they differ |
| **Experiment History** | Save, reopen, compare, rerun, export (CSV or JSON) and delete |
| **Settings** | Standard or Neon theme, server limits, retention, and deletion of your session data |

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[React pages] --> Q[TanStack Query]
    UI --> Z[Zustand: choices only]
    UI --> P[Plotly, loaded on demand]
  end
  Q -->|"/api, same origin"| API[FastAPI routers]
  subgraph Backend
    API --> S[Services]
    S --> J[Job manager]
    J --> W[Worker processes]
    W --> ML[ml: pure functions]
    S --> R[Repositories]
    R --> DB[(SQLite)]
    R --> FS[(Session folders)]
  end
```

- **`backend/app/ml/`** holds the mathematics as pure functions: arrays and typed configurations in,
  typed results out. It knows nothing about HTTP or storage.
- **Computations run in worker processes**, not in request handlers. A running scikit-learn call cannot
  be interrupted, so cancelling or timing out a job kills its process and starts a replacement. Workers
  warm up UMAP when they start.
- **The frontend never computes a metric or a cluster label.** It draws what the server returns.
- **TypeScript types are generated from the API's OpenAPI document**, and the check script fails if they
  drift.
- **Storage:** original uploads under `data/sessions/<id>/`, experiment metadata in SQLite, saved
  results as compressed JSON. No raw feature values are saved with an experiment.

```text
backend/app/
  api/routes/       thin HTTP layer          services/     orchestration
  core/             settings, errors, guards jobs/         worker pool
  ml/ingestion/     CSV and Excel reading    ml/clustering/ k-means, dbscan, hierarchical
  ml/preprocessing/ explicit pipeline        ml/reduction/  pca, tsne, umap
  ml/evaluation/    metrics, agreement       ml/simulation/ traced algorithms
  schemas/          request and response     storage/       SQLite and files
frontend/src/
  features/         one folder per section   lib/api/       typed client and job hooks
  components/       charts, UI, feedback     stores/        client-side choices
```

## Installation

**Requirements:** conda, and Node.js 22.12 or later. Developed and tested on Windows 11 with Python
3.12.3. The code is portable, but macOS and Linux have not been tried.

```powershell
# 1. Python environment. The two variables keep other packages on your machine out of it.
$env:PYTHONNOUSERSITE = "1"; $env:PYTHONPATH = ""
conda env create -f backend/environment.yml

# 2. Frontend packages
cd frontend
npm ci
```

`environment.yml` creates an environment named `clusterverse` on Python 3.12.3 and installs the exact
versions in `backend/requirements.txt`. `backend/requirements-lock.txt` records every installed package.

### Run

Two terminals.

```powershell
# Backend (from backend/)
conda activate clusterverse
python -E -s -m uvicorn app.main:app --port 8000

# Frontend (from frontend/)
npm run dev
```

Open <http://localhost:5173>. Interactive API documentation is at <http://localhost:8000/api/docs>.

The first projection after the server starts can take about 30 seconds while UMAP's code is compiled.
`-E -s` stops a machine-wide `PYTHONPATH` or per-user packages from leaking into the environment.

## Configuration

Settings are environment variables with the prefix `CLUSTERVERSE_`, or lines in `backend/.env`
(copy `backend/.env.example`). Nested limits use a double underscore, for example
`CLUSTERVERSE_LIMITS__MAX_ROWS=50000`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `DATA_DIR` | `<project>/data` | Uploads and the experiment database |
| `DATASET_TTL_HOURS` | 24 | Uploads unused for this long are deleted |
| `ALLOWED_HOSTS` | `["localhost","127.0.0.1"]` | Accepted `Host` headers |
| `ALLOWED_ORIGINS` | the local app and API addresses | Browser origins allowed to change data |
| `COOKIE_SECURE` | false | Set true when served over HTTPS |
| `WORKERS` | 2 | Computation processes |
| `WARM_WORKERS` | true | Prepare UMAP at start-up |
| `JOB_TIMEOUT_SECONDS` | 600 | A job running longer is stopped |
| `MAX_ACTIVE_JOBS_PER_SESSION` | 4 | Queued or running jobs per session |
| `MAX_QUEUED_JOBS` | 40 | Queue length across sessions |
| `MAX_FINISHED_JOBS_PER_SESSION` | 20 | Kept separately for results and plot helpers |
| `MAX_FINISHED_JOBS_TOTAL` | 200 | Results held in memory, all sessions |
| `MAX_DATASETS_PER_SESSION` / `MAX_EXPERIMENTS_PER_SESSION` | 20 / 500 | |
| `LOG_LEVEL` | INFO | |
| `LIMITS__*` | see [limits](#limits-and-performance) | Size limits |

The frontend needs no configuration. Its development server forwards `/api` to
`http://127.0.0.1:8000`; set `CLUSTERVERSE_API_URL` to change that.

## Using your data

**Files.** CSV, TSV and plain text (`.csv`, `.tsv`, `.txt`), or Excel `.xlsx`. The first row must be
the header. The file's content is checked, not its name: a spreadsheet renamed to `.csv` is refused.

**Text files.** Delimiter and decimal mark are detected and shown; override them under *Reading
options*. UTF-8 (with or without a BOM) is read by default; if the file is not valid UTF-8 you are
told, with a suggested encoding to select. Rows with the wrong number of fields are an error that names
the lines, not something skipped. Duplicate column names are refused unless you allow renaming.

**Excel.** The first sheet is read unless you name another; other sheets are listed, not merged.
Formulas use the results saved in the file; a formula with no saved result stops the upload and tells
you to open, calculate and save the workbook. Macro-enabled files, older `.xls` files and unpacking
bombs are refused.

**Types.** A column is numeric only if every non-missing value is a number. Values with leading zeros
(such as postcodes) stay text. Words like `NA`, `NaN`, `null` and empty cells are read as missing, and the
count per column is shown. (Through the API, the `missing_tokens` option replaces that list, for
example to keep `NA` as a real value; the interface has no control for it.) Likely identifiers and
possible category codes are flagged, because they can dominate distances.

**Features.** Only numeric columns can be features. Text columns are never converted to numbers,
because arbitrary integer codes would invent distances that do not exist. A text column can still be
chosen as a *held-out label column* in Comparison Studio, to report how much a grouping resembles it.

**Preprocessing is explicit.** Missing values, infinite values and scaling each need a choice. Until
you choose a scaling method nothing runs. The bar at the top of every page always states what is
applied.

**Samples.** Iris, wine, three blobs and two moons are built in and labelled as samples. Their group
columns are text, so they are never used as features.

Uploaded files are deleted after 24 idle hours. See [limits](#limits-and-performance) for sizes.

## Algorithms and mathematics

The full specification, with the reasoning behind each decision, is in
[docs/02-ml-specification.md](docs/02-ml-specification.md). In summary:

### Preprocessing

| Method | Definition |
| --- | --- |
| Standard | `z = (x − μ) / σ`, with the population standard deviation (ddof 0) |
| Min-max | `x′ = (x − min) / (max − min)` |
| Robust | `x′ = (x − median) / IQR`; a warning appears if a varying feature has zero IQR |
| Missing | Mean or median of the observed values, or drop the rows; the number of values and features changed is reported |

Constant features have no spread and are removed (optionally kept, with a warning). Original data is
never overwritten, and the algorithm sees only the table the preprocessing report describes.

### K-Means

Minimises `J = Σᵢ Σ_{x∈Cᵢ} ‖x − μᵢ‖²` with scikit-learn's Lloyd algorithm: parameters `k`,
initialisation, number of starts, iteration limit, tolerance and seed. Reports centroids (also in
original units), inertia, iterations, and whether the iteration limit stopped it, in which case
convergence is not confirmed. The elbow is a labelled geometric heuristic and may report "no clear
elbow". Inertia is comparable only between K-Means runs on the same data.

### DBSCAN

A point is **core** if at least `min_samples` points, itself included, lie within distance `ε`.
Clusters grow through core points; **border** points are within `ε` of a core point; the rest is
**noise** (label −1, never treated as a cluster). Zero clusters, one cluster and all noise are valid
results. Border points reachable from two clusters are flagged because their assignment depends on
row order. The k-distance graph uses the same convention (distance to the `min_samples`-th neighbour,
counting the point), so a point is core exactly when its value is at most `ε`. `ε` means something
different under different scaling and metrics.

### Hierarchical clustering

Agglomerative clustering with Ward, complete, average or single linkage. Ward requires Euclidean
distance, and other combinations are validated. The dendrogram is built from the fitted model's own
merge distances (checked against SciPy). Cutting is by number of clusters; if merges on both sides of
the cut have the same height, the result depends on tie-breaking and you are told. Ward heights follow
SciPy's convention, not raw sums of squares.

### Metrics

| Metric | Definition | Better |
| --- | --- | --- |
| Silhouette | mean of `(b − a) / max(a, b)`; `a` mean distance within the cluster, `b` smallest mean distance to another cluster | higher, −1 to 1 |
| Davies-Bouldin | mean over clusters of the largest `(sᵢ + sⱼ) / dᵢⱼ` | lower |
| Calinski-Harabasz | between-cluster dispersion over within-cluster dispersion, scaled by degrees of freedom | higher |

A metric is "unavailable", with a reason, whenever it is undefined: a single cluster, all noise, all
singletons, identical data, coincident centroids, or zero spread within every cluster. No score is
invented. For DBSCAN, scores cover only the non-noise rows, and the share excluded is shown beside them.
Comparison Studio offers a second view where every algorithm is scored on the same rows, which the
algorithms themselves chose. There is **no overall winner**: these scores favour compact round
clusters, and a correct grouping of two interleaved crescents can score worse than a wrong convex split.
Silhouette above 10,000 points is a labelled estimate from a seeded sample.

### Projections

Clustering always runs on the preprocessed features, never on a projection, unless you opt in
explicitly. A projection is a picture.

- **PCA** centres the data (it does not rescale), with a deterministic solver. Shows explained and
  cumulative variance, eigenvectors and loadings, and how much variance the view leaves out. The sign
  of a component is arbitrary.
- **t-SNE** (Barnes-Hut) keeps near neighbours near. Perplexity must be below the row count, and at
  least 500 iterations are required. Distances between groups, group sizes and gaps are not reliable,
  and new points cannot be added.
- **UMAP** builds a neighbour graph and lays it out. Run single-threaded with a fixed layout pipeline
  so results are reproducible and do not change with library defaults. Global geometry and density are
  not guaranteed.

A fixed seed repeats a result on the same machine, library versions and thread settings.

### Library behaviours the code guards against

Found by testing the installed versions, each with a regression test:

- `davies_bouldin_score` returns 0 (its best value) when two clusters share a centroid.
- `calinski_harabasz_score` returns 1.0 when there is no spread within clusters.
- `silhouette_score` returns 0 when all points are identical.
- `TSNE(max_iter=250)` performs no refinement and reports a KL divergence of 1.8e308.
- `RobustScaler` silently leaves a column unscaled when its interquartile range is zero.
- `KMeans` asked for more clusters than distinct points quietly returns fewer.
- DBSCAN border points change cluster when the rows are reordered.
- Excel formulas saved without results read as empty cells.

## API

Interactive documentation is served at `/api/docs`, and the machine-readable schema at
`/api/openapi.json`. Design notes are in [docs/03-api-contract.md](docs/03-api-contract.md).

Every success has the shape `{ "data": …, "warnings": […], "meta": { "request_id", "versions" } }`.
Every error has `{ "error": { "code", "message", "details" }, "request_id" }` and never contains a
stack trace. Computations return `202` with a job id; poll the job for its stage and result. Non-finite
numbers are never sent: they become `null` with a reason.

| Area | Routes |
| --- | --- |
| Health and session | `GET /api/health`, `POST /api/session`, `DELETE /api/session` |
| Datasets | `POST /api/datasets/upload`, `GET /api/datasets`, `GET`/`DELETE /api/datasets/{id}`, `…/preview`, `…/statistics`, `GET /api/datasets/samples`, `POST /api/datasets/samples/{name}` |
| Preprocessing | `POST /api/preprocessing/preview` |
| Computations (jobs) | `POST /api/clustering/run`, `/compare`, `/k-selection`, `/k-distance`; `POST /api/visualization/reduce`, `/points`; `POST /api/simulations/kmeans`, `/dbscan`, `/hierarchical` |
| Jobs | `GET`/`DELETE /api/jobs/{id}`, `POST /api/jobs/agreement` |
| Experiments | `POST`/`GET /api/experiments`, `GET`/`DELETE /api/experiments/{id}`, `GET …/export?format=csv\|json`, `POST /api/experiments/compare` |

A short example (the session cookie is kept in `jar`):

```bash
curl -c jar -X POST localhost:8000/api/session
curl -b jar -X POST localhost:8000/api/datasets/samples/iris          # returns a dataset id
curl -b jar -H "Content-Type: application/json" localhost:8000/api/clustering/run -d '{
  "dataset_id": "ds_…",
  "preprocessing": {"features": ["sepal length (cm)", "petal length (cm)"], "scaler": "standard"},
  "algorithm": {"name": "kmeans", "params": {"k": 3}}
}'                                                                     # returns a job id
curl -b jar localhost:8000/api/jobs/job_…                              # poll until succeeded
```

A Postman collection that walks through a whole session is in `postman/collections`. With the backend
running: `postman collection run "postman/collections/ClusterVerse API"`.

## Security and privacy

- **Sessions isolate browsers; they are not authentication.** A random token in an `HttpOnly`,
  `SameSite=Strict` cookie scopes every query. Another session's data answers "not found".
- Uploaded content is checked, never trusted by name or declared type. Filenames are labels only and
  never part of a path. Files are parsed as data and nothing in them is executed. Excel archives are
  inspected before unpacking and parsed with XML entity protection.
- Writes from a foreign browser origin are refused. Request bodies are size-limited, including chunked
  uploads. Errors never expose internals. CSV exports neutralise spreadsheet formulas in text.
- Raw uploads are kept for 24 hours without use. Saved experiments hold settings, labels and metrics,
  not raw feature values, and you can delete everything from Settings.
- Messages between the server and its workers stay inside the machine.

**This has not been security-audited, and it has no login, HTTPS or rate limiting.** Run it on your own
machine. Do not expose it to a network without adding those.

## Limits and performance

All limits are configurable and are refused with an explanation, never applied by silently shortening
data. Sampling happens only when you choose it.

| Operation | Default limit |
| --- | --- |
| Upload | 25 MB, 100,000 rows, 200 columns |
| Excel | also 500,000 cells and 150 MB unpacked |
| K-Means | 100,000 rows |
| DBSCAN | 50,000 rows, and a memory estimate of neighbour pairs is checked first |
| Hierarchical | 10,000 rows |
| t-SNE / UMAP | 10,000 / 50,000 rows |
| Exact silhouette | up to 10,000 rows, then a labelled estimate |
| Simulators | K-Means 2,000, DBSCAN 1,000, hierarchical 60 rows |
| 3D drawing | 20,000 points (display only) |

Measured on the development machine (12 logical processors, 15 GB), single runs on synthetic data:

| Task | Time | Peak memory |
| --- | --- | --- |
| Read a 21.7 MB CSV, 100,000 × 13 | 11.7 s | 415 MB |
| K-Means, 100,000 × 10 | 8.8 s | 431 MB |
| DBSCAN, 50,000 × 3 | 4.0 s | 419 MB |
| Hierarchical, 10,000 × 10 | 8.1 s | 918 MB |
| t-SNE, 10,000 × 10 | 73.9 s | 212 MB |
| UMAP, 50,000 × 10 | 208 s | 657 MB |
| Explore k = 1 to 10, 100,000 rows | 28.5 s | 432 MB |
| Read a 16.3 MB workbook, 100,000 × 13 | 79.8 s | 255 MB |

DBSCAN time and memory depend strongly on `ε`. Workbooks are far slower to read than CSV, which is why
Excel has its own cell limit. Other machines will differ.

## Testing

```powershell
python scripts/check.py --e2e
```

runs formatting, lint and strict type checks, the backend tests, a check that the generated API types
match the server, frontend type checks, lint, unit tests and a production build, and then the browser
tests. Details:

- **Backend (pytest):** mathematics is checked against independent implementations written in the
  tests and against SciPy and scikit-learn, never against hardcoded scores. Property-based tests cover
  row order, scalers and the file parser. API tests start real worker processes and cover session
  isolation, limits, cancellation, timeouts, crashes and expiry.
- **Frontend (Vitest):** forms, states, colour rules, replay logic and wording.
- **Browser (Playwright, Chromium):** real uploads of CSV and Excel files through every section, with
  automated accessibility checks and phone-width layout checks. They use their own ports, so a running
  app is not disturbed.
- **Postman collection:** run separately against a live server.

The first browser run needs `npx playwright install chromium` in `frontend/`. If your conda environment
is not at the default location, set `CLUSTERVERSE_PYTHON` to its `python.exe`.
[docs/06-definition-of-done.md](docs/06-definition-of-done.md) maps each project requirement to the
tests that check it.

## Limitations

- **Local use only.** No accounts, HTTPS or rate limiting. SQLite and in-memory jobs mean one server
  process: jobs and unsaved results are lost on restart.
- **Numeric features only.** Categorical variables are excluded rather than encoded. Encoding such as
  one-hot changes distance geometry and needs its own workflow.
- **No assignment of new points.** Hierarchical clustering, t-SNE and UMAP have no out-of-sample
  step here, and clusters are not exported as a reusable model.
- **Internal metrics only**, plus agreement with an optional held-out column. They cannot show that a
  grouping is useful in the real world.
- **Projections are pictures.** PCA discards variance; t-SNE and UMAP distort distances.
- **Estimates and samples are labelled**: silhouette above 10,000 points, and any sampling you choose.
- **Excel:** `.xlsx` only, one sheet at a time, and limited in size because it is slow to read.
- **Reproducibility** is promised for the same machine, versions and thread settings, not across
  platforms.
- **Switching theme rebuilds the page**, so text typed into a field is lost; choices and results are kept.
- **Tested** on Windows 11 with Chromium. Other platforms and browsers are unverified. Accessibility
  is checked with automated rules and a keyboard test, not with screen readers.
- **Experiments whose data has expired** keep their metrics and labels, but plots in the original
  features can be redrawn only after the same file is uploaded again.
- There is no continuous-integration workflow and no licence file in this repository yet.

## Project documents

| Document | Contents |
| --- | --- |
| [docs/00-implementation-plan.md](docs/00-implementation-plan.md) | Phases and decisions |
| [docs/01-architecture.md](docs/01-architecture.md) | Design, dependencies, limits and measurements |
| [docs/02-ml-specification.md](docs/02-ml-specification.md) | Mathematical specification and pitfalls |
| [docs/03-api-contract.md](docs/03-api-contract.md) | API design |
| [docs/04-ui-design-system.md](docs/04-ui-design-system.md) | Interface and colour decisions |
| [docs/05-testing-strategy.md](docs/05-testing-strategy.md) | Test approach |
| [docs/06-definition-of-done.md](docs/06-definition-of-done.md) | Requirements traced to tests |
