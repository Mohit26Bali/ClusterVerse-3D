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

## 6. Neon theme (optional)

Off by default; switched in the sidebar or Settings and remembered in the browser. It changes colour
tokens, adds glow to panels, primary buttons, the active navigation item, focus rings and centroid
markers, and a faint violet and cyan wash to the page background. Data points never glow, 3D plots
have no halos, and nothing animates.

| Token | Standard | Neon |
|---|---|---|
| `bg` / `surface` / `elevated` | #080B14 / #101626 / #151E30 | #05020F / #0B0618 / #120A26 |
| `border` | #232E47 | #2A1B55 |
| `text` / `muted` | #E6EAF5 / #9AA5BF | #F1ECFF / #A79BD1 |
| `violet` / hover | #8B5CF6 / #A78BFA | #B266FF / #C58CFF |
| `cyan` | #22D3EE | #00F0FF |
| `success` / `warning` / `error` | #34D399 / #FBBF24 / #FB7185 | #39FF9A / #FFE14D / #FF4D8D |

**Cluster hues, neon:** #2E8BFF, #FF5F12, #00B89A, #CC9000, #FF3D9A, #0FB82E, #A07BFF, #FF4D58, with
noise #8C84AD and "other" #B7AEE0. The first attempt (more luminous hues) failed the lightness band of
the colour validator, so yellow, orange and green were darkened until all checks passed against the
plot surface #0B0618: lightness band, chroma floor, colour-vision separation (worst adjacent pair ΔE
10.7), normal-vision separation (ΔE 20.6) and contrast of at least 3:1. For scatter plots, the first
three hues pass the all-pairs checks, with one tritan pair in the floor band (ΔE 6.4). That is
acceptable only because shapes, number labels, a legend and a table view also carry identity, and they
do.

**Text contrast on the neon surfaces:** body text 17.8:1, muted text 7.5 to 8.1:1, primary button
label on violet 6.1:1 (8.4:1 on hover), error 6.4:1, violet 5.9:1. A browser test audits the neon
theme's main screens with the same automated accessibility rules as the standard theme.

**Mechanics:** the theme is a `data-theme` attribute on the page. Interface colours are CSS variables,
and `neon:` styles apply only while it is on. Chart colours come from `lib/theme.ts` and are read
when a chart is built, so switching rebuilds the page.
