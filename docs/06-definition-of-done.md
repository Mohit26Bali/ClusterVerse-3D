# ClusterVerse: Definition of Done, Traced to Tests

Each condition from the project brief and what checks it. Run everything with
`python scripts/check.py --e2e`. Browser tests are in `frontend/e2e/`, API and ML tests in
`backend/tests/`.

| # | A user can… | Browser test | API and ML tests |
|---|---|---|---|
| 1 | Upload a real dataset | `journey` (Iris CSV), `hardening` (Iris Excel) | `test_datasets_api`, `test_ingestion`, `test_excel` |
| 2 | Inspect and select features | `journey`: inspect | `test_upload_describes_the_file`, `test_bad_feature_selection` |
| 3 | Preprocess with transparent settings | `journey`: preprocess without anything applied silently | `test_preprocessing` |
| 4 | Execute all three algorithms | `journey` | `test_each_algorithm_runs_end_to_end` |
| 5 | Explore their parameters | `journey`: explore k, k-distance | `test_k_exploration_and_k_distance` |
| 6 | Visualise in 2D and 3D | `journey` (3D result), `studio`: Visual Lab | `test_points_for_plotting_match_the_clustering_rows` |
| 7 | Understand PCA, t-SNE and UMAP | `studio`: Visual Lab shows method, parameters, caveat and PCA detail | `test_reduction` |
| 8 | Evaluate with valid metrics | `journey`: coverage shown for DBSCAN | `test_metrics` |
| 9 | Compare algorithms fairly | `studio`: Comparison Studio | `test_comparison`, `test_comparison_flags_runs_that_are_not_comparable` |
| 10 | Watch actual algorithm operations | `studio`: three simulators | `test_simulation` (parity with scikit-learn) |
| 11 | Save and revisit experiments | `studio`: history | `test_experiments_api` |
| 12 | Export meaningful results | `studio`: CSV downloads | `test_save_reopen_export_and_delete` |
| 13 | Receive helpful errors | `journey`: an impossible request is explained | `test_invalid_uploads`, `test_data_problems_fail_the_job_with_a_clear_error` |
| 14 | Run without critical errors | `journey`, `studio` and `hardening` fail on page errors | `test_jobs_api` (timeouts, crashes, cancellation) |
| 15 | Pass the automated test suite | `scripts/check.py --e2e` | |

## What tests cannot establish

- Condition 7 asks that a user *understands* the projections. Tests show the explanations and
  caveats are present; whether they teach well needs people to try them.
- Accessibility is checked with automated rules and a keyboard test. It has not been tried with a
  screen reader, and chart internals are covered only by the data tables beside them.
- Browser tests run in Chromium only, in both themes for the main screens.
- Nothing here is a security audit. The application is built for one machine.
