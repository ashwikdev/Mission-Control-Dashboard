# `frontend/src/styles.css` user manual and safe split plan

## Purpose

`frontend/src/styles.css` is the ordered import manifest for Mission Control's
visual system. The declarations now live under `frontend/src/styles/`, split by
the contiguous ranges documented below.

It is imported once by `frontend/src/main.tsx`. Its rule order is part of the
application's behavior because later Version 4 rules intentionally override
earlier rules.

The original eight owned stylesheets retain all 2,671 pre-split lines in the
same cascade order. `35-ai-analysis.css` is an additional feature stylesheet.

## Current visual ownership

| Area | Main selectors/components |
| --- | --- |
| Tokens/global | `:root`, `html`, `body`, links, form inheritance |
| App shell | `.app-shell`, header, brand, nav, footer |
| Workspace shell | `.workspace-shell`, `.workspace-content`, project sidebar |
| Shared controls | buttons, icon buttons, chips, switches, inputs |
| System feedback | readiness banner, errors, loading/skeleton states |
| Period selection | week selector, month quick control, custom range |
| Metrics | metric cards, progress bars, snapshot/overall cards |
| Portfolio | portfolio grid and project cards |
| Issues | filters, toolbar, cards, badges, pagination, empty states |
| Issue detail | backdrop, drawer, action/date/location/relationship sections |
| Project management | sidebar rows/menu, add/delete modals, project form |
| Motion | spin, pulse, shimmer, fade, slide, reduced-motion rules |
| Responsive | desktop/tablet/mobile layout and drawer/sidebar changes |

## Component-to-style map

| React owner | CSS families |
| --- | --- |
| `AppShell.tsx` | app/header/nav/workspace/footer/banner wrappers |
| `ProjectSidebar.tsx` | project sidebar/rows/status/menu/modal/form |
| `WeekSelector.tsx` | week/month/chip/custom-range/switch rules |
| `OverviewPage.tsx` | portfolio, metric grid, lower panels, empty state |
| `EnvironmentMetricCard.tsx` | metric card/count/progress/completion rules |
| `IssuesPage.tsx` | page layout, filters column, results/list/empty state |
| `IssueFiltersPanel.tsx` | filter sections, inputs, quick/presence filters |
| `IssueCard.tsx` | card identity, metadata, location, presence, badges |
| `IssueDetailDrawer.tsx` | backdrop, drawer, sections, related issues |
| Shared components | buttons, badges, pagination, errors, skeletons |

## CSS invariants

1. Preserve cascade order during the first split.
2. Preserve selector specificity and media-query order.
3. Keep design tokens defined before every consumer.
4. Keep Version 4 project/workspace rules after the original rule set until
   visual equivalence is proven.
5. Keep focus-visible, hover, disabled, loading, warning, and error states.
6. Keep dynamic classes used by React: `is-active`, `is-open`, `is-updating`,
   `is-present`, `is-missing`, `is-current`, `is-running`, `is-warning`, and
   `is-error`.
7. Keep environment/tone variants such as `metric-production`, `badge-uat`, and
   generated `badge-*` classes.
8. Preserve layouts at 1180, 1080, 860, and 680 pixel breakpoints.
9. Preserve reduced-motion behavior.
10. Do not rename classes during the split. Renaming is a separate change.

## Implemented first-stage layout

The first split should follow contiguous source ranges rather than attempting
immediate redesign or deduplication:

```text
frontend/src/
|-- styles.css                 # ordered @import manifest only
`-- styles/
    |-- 00-tokens-base.css     # current lines 1-89
    |-- 10-shell-controls.css  # current lines 90-394
    |-- 20-period-metrics.css  # current lines 395-905
    |-- 30-issues.css          # current lines 906-1374
    |-- 35-ai-analysis.css     # AI score and drawer analysis UI
    |-- 40-drawer-feedback.css # current lines 1375-1724
    |-- 50-responsive.css      # current lines 1725-2025
    |-- 60-projects-v4.css     # current lines 2026-2600
    `-- 70-responsive-v4.css   # current lines 2601-end
```

`styles.css` should contain only these imports in exactly this order:

```css
@import "./styles/00-tokens-base.css";
@import "./styles/10-shell-controls.css";
@import "./styles/20-period-metrics.css";
@import "./styles/30-issues.css";
@import "./styles/35-ai-analysis.css";
@import "./styles/40-drawer-feedback.css";
@import "./styles/50-responsive.css";
@import "./styles/60-projects-v4.css";
@import "./styles/70-responsive-v4.css";
```

The numeric prefixes make cascade order obvious to humans and AI agents. This
initial structure reduces context size without changing selector behavior.

## Why not split directly by component?

Several shared selectors and later Version 4 overrides cross component
boundaries. A direct component split could silently change ordering and visual
specificity. Contiguous extraction first makes the change mechanical and easy
to verify. Component-level cleanup follows only after screenshots match.

## Split sequence and next stages

### Phase 0: capture a visual baseline

Before moving CSS, capture screenshots at approximately:

- 1440 px desktop.
- 1024 px small desktop/tablet landscape.
- 768 px tablet.
- 390 px mobile.

Capture these states:

- Portfolio overview and selected-project overview.
- Issue list with filters open and closed.
- Issue detail drawer.
- Add-project and delete-project modals.
- Loading, empty, warning, error, hover, focus, and disabled states.

Also record computed styles for the header, sidebar, metric card, issue card,
drawer, button, and modal at each relevant breakpoint.

### Phase 1: mechanical contiguous split (completed)

1. Create all eight files.
2. Move rules without editing declarations, selectors, or order.
3. Replace `styles.css` with the ordered import manifest.
4. Run tests/build and compare screenshots.
5. If anything changes, treat it as a split regression and fix ordering before
   continuing.

Only this phase should be included in the first CSS split commit.

### Phase 2: create a selector ownership index

Record each selector's React owner and flag selectors that are unused, shared,
or overridden later. Use code search plus browser coverage; code search alone
misses dynamically constructed classes.

### Phase 3: remove duplication carefully

The block beginning at the Version 4 marker contains intentional overrides and
some duplication. For one selector family at a time:

1. Compare earlier and later declarations.
2. Consolidate into the later canonical owner.
3. Preserve final computed styles at all breakpoints.
4. Commit separately.

Do not combine deduplication with layout reshuffling.

### Phase 4: optional component-level organization

After the cascade is understood, evolve toward:

```text
styles/
|-- tokens.css
|-- base.css
|-- utilities.css
|-- shell.css
|-- project-sidebar.css
|-- controls.css
|-- metrics.css
|-- issues.css
|-- drawer.css
|-- feedback.css
|-- modals.css
`-- responsive.css
```

Keep one shared file per visual capability, not one stylesheet per tiny React
component. That gives AI agents a small relevant context without excessive file
navigation.

### Phase 5: ornamental UI work

Only after structural equivalence:

- Adjust tokens first for global color, spacing, radius, typography, and shadow.
- Change one capability stylesheet at a time.
- Avoid backend/API changes in UI-only commits.
- Validate all four viewport sizes and reduced motion.

## Verification gate after every CSS phase

```bash
cd frontend
npm test
npm run build
```

Automated tests are not enough for CSS. Screenshot comparison and keyboard
focus checks are required. The build must contain all imported styles, and the
browser console/network panel must show no missing CSS files.

## AI navigation rule

For visual work, load `00-tokens-base.css`, the single capability stylesheet,
and the owning React component. Load responsive files only when the change
affects layout. Do not load the entire style system unless changing global
tokens or cascade order.
