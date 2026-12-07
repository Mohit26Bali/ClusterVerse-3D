# ClusterVerse: Implementation Plan

Status: **approved 2026-12-05.** All seven phases complete.

Companion documents: [architecture](01-architecture.md), [ML specification](02-ml-specification.md),
[API contract](03-api-contract.md), [UI design](04-ui-design-system.md),
[testing](05-testing-strategy.md).

## Phases

| Phase | Work | Exit criteria |
|---|---|---|
| 0 Planning | These documents | Plan and decisions approved |
| 1 Foundation | `main` branch, `.gitignore`, conda env, pinned dependencies, FastAPI health, Vite app with tokens and shell, proxy, type generation, CI scripts | Both servers run; health shown in the UI; smoke tests pass for Plotly 3D, UMAP and the pinned toolchain |
| 2 ML core | In order: ingestion → preprocessing → metrics → K-Means → DBSCAN → hierarchical → reduction → traced simulators. Tests written with each | All ML tests pass, including every finding in specification section 0 |
| 3 API | Sessions, storage, jobs, routes, errors, limits, Postman collection | API tests and real requests pass; isolation verified |
| 4 Visual experience | Data Explorer, Preprocessing Lab, Algorithm Lab, basic 2D/3D, Overview | A real upload runs all three algorithms end to end |
| 5 Advanced | Visual Lab, three simulators, dendrogram, Comparison Studio, History and export | End-to-end journey passes |
| 6 Hardening | Excel upload, accessibility, responsive, performance benchmarks, limit tuning | Full suite passes; no critical errors |
| 7 Documentation | README, diagrams, setup, screenshots of real runs, limitations | Clean-machine setup follows the README |

Each phase ends with a report of what passed, what did not and what changed from this plan.

## Definition of done

The fifteen conditions in the project brief, each mapped to an end-to-end or API test in Phase 6.

## Decisions needing approval

| # | Question | Recommendation |
|---|---|---|
| 1 | Conda setup | New `clusterverse` env on Python 3.12.3, leaving base untouched |
| 2 | Deployment target | Local single machine, with anonymous session isolation. Public hosting is a separate later effort |
| 3 | Retention | Raw data 24 h; experiments until deleted |
| 4 | Limits | As in architecture section 6 |
| 5 | Held-out label column for ARI and NMI | Include |
| 6 | Built-in sample datasets (Iris, Wine, generated blobs and moons), clearly labelled | Include |
| 7 | Categorical features | Excluded from the MVP |
| 8 | Excel | Phase 6 |
| 9 | TypeScript 5.9 and listed additions | Accept |
| 10 | Git | Use `main`; commit at phase ends only when you ask |
