# UI revamp tasks

- [x] Recover the committed baseline and preserve dirty NVMe work separately.
- [x] Implement viewport fitting and column-owned card widths; validate fitting
  at five/four columns with oversized-column overflow regressions.
- [x] Compact column controls and board toolbar; preserve existing action signals.
- [x] Scroll/rescale sidebar and bound initial window/dialog geometry.
- [x] Add reproducible populated preview and capture commands.
- [x] Run baseline suite (132 passed) and revised suite (138 passed).
- [ ] Complete physical 1920×1080 desktop review at 100% and 125%, including
  panel/decorations, long names, images, wide code, and 1280×720 logical resizing.
- [ ] Complete manual CRUD, drag-and-drop, undo, import/export, archive/restore,
  backup/reopen, keyboard navigation, and dialog reachability walkthrough.
- [x] Implement scrollable long-dialog forms and aspect-preserving inline image fitting; add regressions.
- [x] Build local executable and uniquely versioned Debian preview; smoke-test bundle from /tmp.
- [x] Record serial baseline/revised startup measurements and client renders.
- [ ] Obtain physical desktop visual acceptance before release qualification.
- [ ] Clean VM install/upgrade/removal qualification; no system install yet.

Attention-system reintegration, task CLI, recurrence, sync, SQLite/event storage,
and Android are deferred. Do not confuse old prototype changes with this baseline.

## Consistency and recovery

- [x] Save imported boards and template instances independently. Verify
  separate edits after reopening. Confirm template replacement and expose
  save recovery before quit.
- [x] Create a uniquely named board on the first click and focus its title.
  Test creation in a workspace with existing generated names.
- [x] Position filtered drops using visible cards, expose a keyboard move
  command, and restore the original full order with Undo.
- [x] Open blank dates on the current month, provide Today and Clear date,
  and use urgency labels in both densities.
- [x] Confirm closing a changed settings draft, theme dark dialogs and the
  calendar, clarify command scope, and expose manual backup actions.
- [ ] Add a backup restore preview showing archive date and affected categories.

## Stack navigation and completion

- [x] Use resolved Done columns for date display and filtering across card and
  payload paths. Verify legacy formats, completed work, and local date rollover.
- [x] Add keyboard board jumps, a toolbar category selector, and stable stage
  positions and counts during search. Verify with 12 boards and a tall stack.
- [x] Inspect both presets at the two 1080p scales and at 1120×720 with larger text.

See the [stack navigation review](docs/ui-review/detail-compact/REPORT.md#stack-navigation-and-completion).

## Card and column spacing

- [x] In Classic GTK and Bento, give card stacks equal column insets, space out
  Detailed cards, and preserve Compact and editor density.
- [x] Verify actual widget geometry, live and loading cards, and rendered layout
  at both 1080p target scales and 1120×720 with enlarged text.

See the [card spacing review](docs/ui-review/detail-compact/REPORT.md#card-and-column-spacing).

## Workspace interaction fixes

- [x] Preserve Advanced drafts across tab changes, merge independent settings edits,
  and test all three choices for conflicts. Verify percentage-to-factor round trips
  and the resolved board heading font.
- [x] Verify first-column Add Card promotion, per-column creation, focused and
  scrolled shortcut destinations, delayed board loading, and read-only controls.
- [x] Verify rendered links with a local URL handler, alongside drag and selection.
- [x] Exercise menu mnemonics, arrows, tour and hint targets after category switches.
  Check one labeled reset per search/filter combination and focus after clearing.
- [x] Run the Qt suite and inspect both layouts at the 1080p target scales and
  in a 1120×720 client with enlarged text.

Verification is recorded in the [workspace interaction review](docs/ui-review/detail-compact/REPORT.md#workspace-interaction-fixes).

## Backup and card recovery

- [x] Restrict rotation and latest-backup status to generated archives. Verified
  mixed directories, the newest 20 app backups, and ignored symlinks.
- [x] Restore deleted cards by board and column ID. Verified a column rename,
  another column taking the old name, a read-only retry, and reloading the
  restored card at its original position with its metadata.
- [x] Run the full offscreen Qt suite. All 178 tests passed.

## Detail + Compact Stack

- [x] Reduce the theme catalog to four palettes. Verify preference migration,
  live switching, and viewer, editor, and drop-target colors in both layouts.
  See the [layout review](docs/ui-review/detail-compact/REPORT.md#four-color-themes).

- [x] Drag from the card viewer and Compact summary. Verify Shift selection,
  edit and lock restrictions, same-board moves, and desktop dragging.
  See the [layout review](docs/ui-review/detail-compact/REPORT.md#viewer-card-dragging).

- [x] Remove unused desktop controls and rendering options. Verify shared
  menu shortcuts, column swatches, delete confirmations, and both layouts.
  See the [layout review](docs/ui-review/detail-compact/REPORT.md#desktop-ui-cleanup).

- [x] Retire the four legacy layout presets. Verify saved profile migration,
  selector parity, both card densities, and 1080p geometry in Classic GTK and Bento.
  See the [layout review](docs/ui-review/detail-compact/REPORT.md#two-layout-presets).

- [x] Card lane (Luna). Add compact rows and inline expansion to existing cards and
  lazy previews. Verify full-text filtering, inline editing, and keyboard access.
- [x] Board lane (Luna). Add the density selector, local persistence, and collapsed
  counts. Verify initial collapse, stable board identity, and unchanged exports.
- [x] Appearance lane (Luna). Add Classic GTK appearance and synthetic mixed-density
  fixtures. Verify fitted columns and reachable controls at default scaling.
- [x] Integration (Sol). Run the full Qt suite, verify card drops and persisted
  order, inspect captures at both scales, and compare serial startup measurements.
- [x] Check five/four fully visible columns on a physical 1080p monitor at
  100%/125% effective app scale. See the [review](docs/ui-review/detail-compact/REPORT.md).
- [ ] Qualify physical 1080p at native 125% compositor scaling and complete
  manual desktop acceptance. Keep personal data and existing settings intact.

### Classic GTK visual refinement

- [x] Reduce passive outlines and tune header, column, and card spacing against
  the stacked mockup. Reserve a fixed action slot in Compact rows.
- [x] Check the populated stack at both effective app scales and the 1280×720
  larger-text layout. Verify focus, disclosure, hover stability, editing, and
  drop behavior. See the [review](docs/ui-review/detail-compact/REPORT.md).

### Full-width proportions

- [x] Reduce Classic GTK toolbar and Detailed card height while preserving
  Markdown, density, and font settings. Keep Detailed hover geometry stable.
- [x] Compare both density combinations at 100% and 125% effective app scale
  and exercise the smaller client with larger text.
  See the [review](docs/ui-review/detail-compact/REPORT.md).

### Shadow separation

- [x] Replace passive Classic GTK outlines with shadows and preserve focus and
  drop indicators. Verify paint and 1080p geometry in both palettes.
  See the [review](docs/ui-review/detail-compact/REPORT.md).

### Desktop workspace redesign

- [x] Put creation and filters in the command bar and save, backup, lock,
  and undo feedback in the footer. Verify empty and filtered states.
- [x] Repair covered Settings and Column Types dialogs and remove stale
  task editor event filters and timers during disposal.
- [x] Verify the inline editor, workspace actions, and both density mixes
  at 1080p app scales. See the [review](docs/ui-review/detail-compact/REPORT.md).

### Approved mockup

- [x] Match the approved Plain metadata mockup in the Classic GTK preset.
- [x] Verify active category commands and hints, both card densities, and
  the rendered preview at both 1080p effective app scales. See the
  [review](docs/ui-review/detail-compact/REPORT.md).

### Card spacing

- [x] Open up Detailed cards and quiet column headers while preserving Compact
  spacing. Verify both 1080p app scales and the larger-text view. See the
  [review](docs/ui-review/detail-compact/REPORT.md).

### Sidebar and menu

- [x] Refine the Classic GTK category list and top bars, and set the board
  gutter to 14 px. Verify the 1080p column fit, large text, category creation
  and selection, keyboard search, and responsive filters. See the
  [review](docs/ui-review/detail-compact/REPORT.md#classic-gtk-sidebar-and-menu--2026-12-01).

### Column navigation and filtered editing

- [x] Restore board overflow scrolling, add the Columns menu, and reveal
  keyboard focus. Verify scrolling and column fit at both 1080p app scales.
- [x] Show filter scopes, counts and clear controls. Verify collapsed and
  loaded boards, narrow layouts, and combined search and priority filters.
- [x] Open new cards for editing and keep editors visible under filters.
  Verify both densities, delayed creation during board loading, and read-only
  categories. See the [review](docs/ui-review/detail-compact/REPORT.md).

### Inline Markdown editor

- [x] Add writing room and aligned section spacing while keeping plain cards
  compact. Verify the resolved checklist font, wrapping, and 1080p fit.

- [x] Match the viewer to the Source editor with visible heading and list
  markers. Verify checklist shorthand and opening the saved card again.

- [x] Apply uniform, indented headings and section tints. Add heading
  toggles with nested task membership and Undo. Verify save and reopen.

- [x] Use structural Markdown colors in the editor and viewer. Verify rich
  editing, Source and Preview, and Markdown preservation.

- [x] Apply Quiet accents to rendered Markdown. Verify theme contrast,
  checklist and nested list rendering, and 1080p column fit.
  See the [rendered Markdown review](docs/ui-review/detail-compact/REPORT.md#quiet-accents-for-rendered-markdown).

- [x] Keep one row of editor actions, expand the writing surface, and disclose
  card details on demand. Verify keyboard access, Markdown round trips,
  details, and editor fit in both layouts. See the
  [inline writing space review](docs/ui-review/detail-compact/REPORT.md#inline-writing-space).

- [x] Make formatted text editable in Classic GTK and Bento. Verify native
  formatting, rich paste, source switching, and reopening in both densities.

- [x] Preserve the first edit request while a board loads. Verify Detailed
  double-click and the Compact card menu in Classic GTK and Bento.

- [x] Add formatting controls and inline preview. Verify editing, undo,
  Markdown round-tripping, and formatted paste in both card densities.
- [x] Refine the Classic GTK editor's typography, surfaces, and action row.
  Verify source and preview in light and dark palettes, at 1080p app scales,
  and with larger text.
- [x] Align rendered Markdown headings, plain card titles, and Compact
  summaries. Verify text sizes, link targets, list structure, and both
  1080p app scales.
- [x] Apply GTK typography, padding and workspace proportions to Bento.
  Verify preset switching and the mixed stack at both 1080p app scales.
- [x] Quiet Bento outlines and verify rounded shadows, focus, drag targets,
  and light and dark palette rendering.
- [x] Reduce viewer text and increase card insets. Verify the Terracotta
  stack at both 1080p app scales and with 120% text in a narrow window.
- [x] Share Compact padding, type and actions across presets. Verify row
  stability during hover and hydration, inline editing, and Bento at both
  1080p app scales.
