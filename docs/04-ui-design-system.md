# ClusterVerse: UI Layout and Design System

Status: proposal, awaiting approval (Phase 0).

## 1. Tokens

| Token | Value | Use |
|---|---|---|
| `bg` | #080B14 | App background |
| `surface` | #101626 | Panels, sidebar |
| `elevated` | #151E30 | Cards, popovers |
| `border` | #232E47 | Hairlines |
| `text` / `muted` | #E6EAF5 / #9AA5BF | Primary / secondary text |
| `violet` | #8B5CF6 | Primary action, selection |
| `violet-hover` | #A78BFA | Primary action on hover (lighter, to keep label contrast) |
| `cyan` | #22D3EE | Secondary accent, data highlight |
| `success` / `warning` / `error` | #34D399 / #FBBF24 / #FB7185 | Status, always with icon and text |
| `noise` | #6B7280 | DBSCAN noise, with a cross marker |

- Type: Inter for UI, JetBrains Mono with tabular numbers for values. Self-hosted. Sizes 12, 13, 14,
  16, 20, 24.
- Spacing: 4 px grid. Radius: 6 controls, 10 cards, 14 dialogs.
- Elevation by surface and border; glow only on primary action and selection; blur only on overlays.
- Motion: 120–220 ms, ease-out; honour `prefers-reduced-motion`.
- Contrast of text and chart colours is checked in Phase 4 against WCAG AA and tokens adjusted if it
  fails.

**Cluster palette:** eight dark-surface categorical hues. Validation against `surface` passes for
adjacent marks, but in scatter plots (any two marks can touch) only the first three stay apart for
every reader, so each cluster also has a marker shape, a number label, a legend entry, a highlight
control and a table view. Hues never repeat: clusters 8 and above share a neutral colour. One
label-to-colour map per experiment, shared by every view.

## 2. Shell

```
┌────────┬──────────────────────────────────────────────────────────────┐
│ ◆ CV   │ Dataset ▾  1,000 × 8 │ Pipeline: median → standard │ Jobs ● │
│        ├──────────────────────────────────────────┬───────────────────┤
│ Overview│                                          │ Inspector         │
│ Data    │              Workspace                   │ parameters        │
│ Lab     │         (the plot is the hero)           │ warnings          │
│ Visual  │                                          │ maths             │
│ Compare ├──────────────────────────────────────────┤                   │
│ History │ Result strip: metrics with status        │                   │
│ Settings│                                          │                   │
└────────┴──────────────────────────────────────────┴───────────────────┘
```

Dimensions in the sketch are illustrative. The pipeline chip in the top bar is always visible, so no
transformation is hidden.

## 3. Pages

| Page | Content |
|---|---|
| Overview | Upload or pick a labelled sample; pipeline progress; recent experiments. Empty until real data exists |
| Data Explorer | Tabs: Preview, Columns, Missing and duplicates, Distributions, Correlation, Outliers. Preprocessing Lab is a second step here with before/after |
| Algorithm Lab | Algorithm switcher; parameter panel; result plot; diagnostics (elbow and silhouette, k-distance, dendrogram); Learn mode |
| Visual Lab | Full-bleed 2D/3D; method and parameters in a fixed banner with a projection caveat; colour by cluster or feature; selection table; PCA scree and contributions |
| Comparison Studio | One shared pipeline; three synchronised plots; metric table with coverage; native / common-subset toggle; size distributions; pairwise ARI; "why they differ" notes derived from actual results |
| Experiment History | Table, filters, reopen, diff, export, delete |
| Settings | Limits, retention, motion, delete my session data |

**Comparison layout:** three plot columns on top, the metric matrix beneath. Unavailable metrics show
"n/a" with the reason, never blank or zero.

**Learn mode:** plot centre; formula with current numbers on the right; Play, Pause, Previous, Next,
Reset and a step scrubber below.

**"Why they differ"** is rule-based text citing observed facts (noise share, size imbalance, linkage
chaining) and phrased as possible explanations.

## 4. States

| State | Treatment |
|---|---|
| Empty | One sentence and one action |
| Loading | Skeleton, real job stage, elapsed time, Cancel |
| Success | Result with config stamp |
| Warning | Inline, next to the affected control or value |
| Error | Plain cause, suggested fix, request id; input preserved |
| Stale | Results dimmed and labelled when parameters changed since the run |

## 5. Responsive and accessibility

- ≥1280 px: three columns. 768–1279: inspector becomes a drawer. <768: single column, bottom sheet,
  3D with explicit rotate mode.
- Keyboard operation, visible focus, labelled controls, data-table alternative for charts, no
  colour-only meaning, `aria-live` for job status.
