# ClusterVerse: Technical Architecture

Status: approved 2026-12-05; updated during Phase 1.

## 1. Environment (inspected 2026-12-05)

| Item | Found |
|---|---|
| Repository | Empty, no commits, local branch `master`, remote `origin` is `Mohit26Bali/ClusterVerse-3D` |
| Conda | 24.11.3. The base interpreter is Python 3.12.3 |
| Node / npm | 22.17.1 / 10.9.2 |
| Postman CLI | 1.73.0 |
| Docker | Not found |
| Machine | 15.3 GB RAM, 12 logical processors, Windows 11 |

**Python:** a dedicated conda environment, `clusterverse`, on Python 3.12.3. Conda creates the
interpreter and pip installs pinned PyPI wheels into it, so numerical libraries come from one source.
The base environment stays untouched.

**Known issue:** `conda search` logged an SSL certificate verification error before succeeding. If
environment creation fails on it, the fix is to point conda at the correct certificate store.
Certificate verification will not be disabled.

## 2. System overview

```mermaid
flowchart LR
  subgraph Browser
    UI[React pages] --> Q[TanStack Query]
    UI --> Z[Zustand: UI and draft config]
    UI --> P[Plotly, lazy loaded]
  end
  Q -->|"/api, same origin"| API[FastAPI routers]
  subgraph Backend
    API --> S[Services]
    S --> J[Job manager]
    J --> W[Worker processes]
    W --> ML[ml: pure functions]
    S --> R[Repositories]
    R --> DB[(SQLite)]
    R --> FS[(Session-scoped files)]
  end
```

## 3. Layering rules

1. `ml/` is pure: arrays and typed configs in, typed results out. No FastAPI, database or file access.
2. `services/` orchestrate ingestion, preprocessing, jobs and persistence.
3. `api/` only validates, calls a service and shapes the response.
4. Only repositories touch storage, and every query takes a `session_id`.
5. The frontend never computes a metric or a cluster label. It renders backend output.

## 4. Folder structure

```
ClusterVerse/
  backend/
    app/
      main.py
      core/            config, limits, logging, errors, security
      api/routes/      health, session, datasets, preprocessing, clustering,
                       visualization, simulations, jobs, experiments
      schemas/         Pydantic request and response models
      services/
      ml/
        ingestion/     sniffing, parsing, profiling, validation
        preprocessing/ pipeline, imputers, scalers
        clustering/    kmeans, dbscan, hierarchical
        evaluation/    metrics, coverage, label alignment
        reduction/     pca, tsne, umap
        simulation/    traced educational implementations
      jobs/            worker pool, timeouts, cancellation
      storage/         database, repositories, dataset files
    tests/             unit, reference, api, smoke, fixtures
    environment.yml
    requirements.txt   pinned
    requirements-dev.txt
    pyproject.toml     ruff, mypy, pytest
  frontend/
    src/
      app/             router, providers, layout
      features/        overview, data-explorer, algorithm-lab, visual-lab,
                       comparison, history, settings, simulators
      components/      ui (shadcn), charts, feedback
      lib/             api client, generated types, schemas, colors, format
      stores/
      styles/          tokens
    tests/             Vitest
    e2e/               Playwright
  scripts/             check.py, generate_api.py
  postman/             API collection
  docs/
  data/                runtime storage, git-ignored
```

## 5. Key decisions

| Decision | Choice | Reason and trade-off |
|---|---|---|
| Dataset storage | Original upload bytes plus parse options, under a server-generated id. Parsed frames held in a bounded in-memory cache | Originals are never overwritten. Re-parsing costs some time on a cache miss |
| Retention | Raw datasets deleted after 24 h of inactivity or on request | Experiment records survive without raw data |
| Experiment storage | SQLite via SQLAlchemy for metadata; results and embeddings as gzipped JSON | No server to run, nothing unpickled. Not suited to multi-instance deployment |
| Long work | Own small pool of worker processes with a job registry | sklearn calls cannot be interrupted inside a thread; a process can be killed on cancel or timeout. A killed worker is replaced. No Redis or Celery, as Docker is absent |
| Progress | Real stages (parse, preprocess, fit, evaluate). Indeterminate within a fit | sklearn exposes no reliable progress callback; percentages would be invented |
| Sessions | Random 256-bit token in an `HttpOnly`, `SameSite=Strict` cookie; Origin check on writes | Isolation between browser sessions. This is not authentication |
| Same origin | Vite dev proxy for `/api` | No permissive CORS |
| Shared types | TypeScript generated from FastAPI's OpenAPI; CI fails on drift | One source of truth. Zod form schemas are hand-written and tested against the same limits |
| Caching | Parsed datasets, and identical deterministic jobs (projections, plot coordinates, k-distance, simulator traces) within one session | Reuse is announced on projections. Clustering runs are always recomputed so timings are real |

## 6. Default limits (all configurable)

| Operation | Limit | Reason |
|---|---|---|
| Upload | 25 MB, 100,000 rows, 200 columns | Fits comfortably in memory here |
| Excel upload | Also 500,000 cells, 150 MB unpacked | Reading time; compression bombs |
| K-Means | 100,000 rows | Linear per iteration |
| DBSCAN | 50,000 rows plus a neighbour-count preflight | A large `eps` needs memory quadratic in n |
| DBSCAN simulator | 1,000 rows | Trace size |
| DBSCAN neighbour pairs | 50 million, estimated before fitting | Memory |
| Hierarchical | 10,000 rows | Quadratic memory |
| t-SNE | 10,000 rows | Run time |
| UMAP | 50,000 rows | Run time and memory |
| Silhouette | Exact up to 10,000 rows, then a labelled seeded-sample estimate | Quadratic time |
| 3D rendering | 20,000 points, disclosed display-only subsample | Browser performance |
| K-Means simulator | 2,000 rows | Trace size |
| Hierarchical simulator | 60 rows | Readability |

Measured on this machine in Phase 2, single runs on synthetic normal data, including evaluation:

| Case | Total time | Peak process memory |
|---|---|---|
| Parse 21.7 MB CSV (100,000 × 13) | 11.7 s | 415 MB |
| K-Means, 100,000 × 10, k=8 | 8.8 s | 431 MB |
| DBSCAN, 50,000 × 3, 1,787 clusters | 4.0 s | 419 MB |
| Hierarchical (Ward), 10,000 × 10 | 8.1 s | 918 MB |

Measured in Phase 6, single runs with four threads:

| Case | Total time | Peak process memory |
|---|---|---|
| t-SNE, 10,000 × 10, 1,000 iterations | 73.9 s | 212 MB |
| UMAP, 50,000 × 10 (after warm-up) | 208 s | 657 MB |
| Explore k = 1 to 10, 100,000 × 10 | 28.5 s | 432 MB |
| Read a 16.3 MB workbook, 100,000 × 13 | 79.8 s | 255 MB |

The last two led to changes: the job timeout is 600 s, and workbooks are limited to 500,000 cells.
Almost all workbook time is spent in the XML parser behind openpyxl, kept for its protections.

An operation over its limit is refused with an explanation. Data is subsampled only when the user
chooses it, and the sample size and seed are stored with the result. Limits are starting values, to be
benchmarked in Phase 6.

## 7. Dependencies

### Backend (resolved for Python 3.12.3 on 2026-12-05)

| Package | Version | Purpose |
|---|---|---|
| fastapi, uvicorn | 0.165.1, 0.55.0 | API and server |
| pydantic, pydantic-settings | 2.14.4, 2.16.4 | Schemas and configuration |
| python-multipart | 0.0.34 | Streaming uploads |
| numpy, scipy | 2.5.5, 1.18.1 | Arrays, linkage and distance reference |
| pandas | 3.1.2 | Tables and profiling |
| scikit-learn | 1.9.1 | Clustering, scaling, PCA, t-SNE, metrics |
| umap-learn (numba, pynndescent) | 0.6.0 | UMAP |
| sqlalchemy | 2.1.10 | Experiment persistence |
| charset-normalizer | 3.5.3 | Encoding suggestions |
| openpyxl, defusedxml | 3.1.5, to pin | Excel (later phase), safer XML |
| pytest, httpx2, hypothesis | 9.2.0, 2.18.0, 6.170.28 | Tests, API client, property tests |
| ruff, mypy | 0.17.6, 2.4.1 | Lint and types |

### Frontend (exact pins are in `frontend/package.json`)

| Package | Version | Purpose |
|---|---|---|
| react, react-dom | 19.3.1 | UI |
| vite | 8.4.1 | Build and dev server |
| typescript | **5.9.x, not 7.0.2** | See below |
| tailwindcss | 4.3.5 | Styling tokens |
| shadcn, lucide-react | 4.24.1, 1.88.0 | Accessible components and icons |
| react-router | 7.18.7 | Routing (addition to the brief). Version 8 needs Node 22.22; this machine has 22.17 |
| buffer | pinned | Browser implementation of a Node module that Plotly's WebGL code references |
| @tanstack/react-query | 5.108.4 | Server state and job polling |
| zustand | 5.1.0 | Client state |
| react-hook-form, zod | 7.92.0, 4.6.7 | Forms and validation |
| plotly.js, react-plotly.js | 4.3.1, 4.1.0 | Charts; custom partial bundle, 2.1 MB minified, lazy loaded |
| openapi-typescript | 7.13.0 | Type generation (addition) |
| vitest, @testing-library/react, msw | 5.1.2, to pin | Unit tests and API mocking |
| @playwright/test, @axe-core/playwright | 1.65.2, to pin | End-to-end and accessibility checks |

## 8. Proposed changes to the requested stack

1. **TypeScript 5.9 instead of 7.0.** `openapi-typescript` declares `typescript ^5.x` and
   `typescript-eslint` declares `<6.1.0`.
2. **Additions:** react-router, openapi-typescript, SQLAlchemy with SQLite, msw, hypothesis,
   axe-core, ruff, mypy.
3. **Conda environment** on Python 3.12.3, as requested.

## 9. Technical risks

| Risk | Mitigation |
|---|---|
| First UMAP call compiles with numba: about 30 s measured on this machine | Pre-warm workers; show a "warming up" stage |
| Windows process spawning is slow | Long-lived workers, not one process per request |
| BLAS and OpenMP oversubscription across workers | Fix thread counts per worker; record them with the experiment |
| Plotly bundle size and WebGL context limits | Partial bundle, lazy loading, cap simultaneous 3D plots |
| New major versions (pandas 3, Plotly 4, Vitest 5) | Pin exactly; smoke-test in Phase 1 before building on them |
| Public deployment | Out of scope until authentication, TLS, rate limiting and a security review exist |
