# Changelog

## 2026-12-02 — Checklist indentation

- Inset heading checkboxes within their bands and indent rendered checklist
  rows beneath their owning heading.

## 2026-12-02 — Markdown heading checkbox scope

- Scope heading checkboxes to their own tasks in the card viewer and rich
  editor. The next heading starts a separate group.

## 2026-12-02 — Markdown spacing and checklist typography

- Give the editor a 16 px inset, share heading spacing with the viewer, and
  use slightly larger headings and smaller monospace checklist text.

## 2026-12-02 — Source-style Markdown markers

- Show heading hashes and unordered list dashes in formatted cards. Match
  editor body type and heading spacing, and accept bare checklist lines.

## 2026-12-02 — Markdown sections and checklists

- Give Markdown headings one size, progressive indentation, arrows, and
  section tints. Add accessible heading checkboxes that toggle nested
  tasks, with individual toggles and Undo in the viewer and rich editor.

## 2026-12-02 — Markdown structure colors

- Color heading bands by level in the editor and rendered cards. Add labeled
  callouts, fenced code panels, and styled Markdown tables.

## 2026-12-02 — Quiet accents for rendered Markdown

- Add colored section headings, blue links, a thin quote rule, and tinted
  code in both layouts. Unordered checklist items display one marker, and
  indented lists stay nested when they have a parent item.

## 2026-12-02 — Markdown typing in rich cards

- Convert common Markdown block prefixes and inline emphasis while typing in
  rich text. Show checklist markers in the card viewer.

## 2026-12-02 — Inline writing space

- Give the card document more writing room and a single toolbar. Move Markdown
  modes and images into Editor options, and place priority, due date, and
  archive status under Card details.

## 2026-12-02 — Workspace consistency and recovery

- Imports and template instances save to independent board files. Template
  name conflicts prompt for replacement or a new copy. Failed saves on quit
  allow retry, continued editing, or explicit exit.
- New boards receive a unique title immediately. Filtered drops show the
  insertion position, and card menus offer Move to column and session Undo.
- Due dates open on the current month when unset. Card editors can set today
  or clear the date. Open cards label Today and Overdue in both densities.
- Settings protect changed Advanced drafts on close. Dark Settings and date
  picker controls follow the active palette. The stack menu identifies its
  scope and the backup status offers backup and folder commands.

## 2026-12-02 — Stack navigation and completion-aware dates

Done-type columns preserve the card’s due date and exclude completed work from
Overdue, Today, and Upcoming. Deadline labels and filters refresh when the local
date changes.

The toolbar offers Jump to board and shows the board name when its header
scrolls away. A category selector appears when the sidebar is hidden. Search
keeps all stages visible on matching boards, with match totals and distinct
empty states just below the header.

## 2026-12-02 — Column menu colors

Column action menus use the active KanbanPMS palette in Classic GTK and Bento,
including after switching themes.

## 2026-12-02 — Card and column spacing

Classic GTK and Bento give card stacks balanced 10 px column insets at
default scale. Detailed cards use 16 px horizontal and 12 px vertical
padding, with 12 px between cards. Compact rows keep their 5 px gap.

## 2026-12-01 — Workspace interaction fixes

Card creation follows the focused column or board, including while the board loads.
Every column offers **Add card here**, and the first surviving column keeps the
visible **Add Card** button. Rendered web and email links open on click.

Both layouts use keyboard-accessible Qt menus and a single toolbar reset for
search and filters. Appearance shows percentages and the resolved heading font.
The Advanced settings editor preserves drafts and asks which value to keep
when the same setting has changed in two places.

## 2026-12-01 — Backup rotation and card Undo

Backup rotation and the latest-backup status use generated KanbanPMS archive
names. Card deletion Undo restores the card to its original column after a
rename and retains the entry if the workspace is read-only or the destination
is unavailable.

## 2026-12-01 — Four color themes

Terracotta is the warm off-white default. Cool Gray carries forward the
former Classic GTK palette. Black uses a pure-black workspace with near-black
cards, and Blueprint uses dark navy cards in both layouts. Saved preferences
using retired themes migrate on load.

Changing themes preserves the height of expanded boards.

## 2026-12-01 — Drag cards from rendered text

Viewer cards show a hand cursor and begin moving after the system drag
threshold. Shift-drag selects rendered text.

## 2026-12-01 — Desktop UI cleanup

View and Board Actions share the expand and collapse commands. Removed hidden
button relays and unused styling options. The column color picker opens from
the visible column menu.

## 2026-12-01 — Two layout presets

Retired the Default, Compact, Comfortable, and Lined layout presets. Saved
profiles using those presets move to Classic GTK. Bento and the independent
color palettes remain available.

## 2026-12-01 — Formatted card editing

Classic GTK and Bento now let users edit formatted text in place. The toolbar
offers **Format** and **Source**, and cards continue to save as Markdown.

## 2026-12-01 — Card editing while boards load

Preserved edit requests for loading cards in Classic GTK and Bento. Compact
cards offer **Edit task** from their menu while the board loads.

## 2026-12-01 — Quieter Bento surfaces

Used rounded card shadows and surface tints to separate the workspace.
Scoped column frames to keep their outlines off nested title controls.

## 2026-12-01 — GTK layout follows through to Bento

Bento uses Classic GTK’s type scale, card padding and compact workspace
layout with its rounded surfaces.

## 2026-12-01 — Stable Compact cards across presets

Gave Compact cards a padded summary, a fixed card menu, and shared
Markdown typography. Compact editing controls sit in the card layout.

## 2026-12-01 — Card proportions

Reduced Classic GTK viewer type and added internal padding in Detailed
and Compact views. Urgent dates share the same warm accents in both views.

## 2026-12-01 — Rendered card typography

Unified Classic GTK Markdown and plain card titles at the same type size.
Refined the body, link, and metadata colors and the spacing around lists.

## 2026-12-01 — Inline editor appearance

Refined Classic GTK editor typography, writing surfaces, and the action
row. Compact cards and narrow columns share the same styling.

## 2026-12-01 — Inline Markdown formatting

Added card formatting commands, source highlighting, and a rendered preview
inside the editor. Rich clipboard text is converted to Markdown.

## 2026-12-01 — Board navigation and filtered editing

Restored horizontal board scrollbars and added a Columns menu for overflow.
Search shows matching card counts and applies priority and due date within
matching boards or columns. Add Card opens its editor, which stays visible
while filters are active.

## 2026-12-01 — Classic GTK sidebar and menu

Flattened category navigation, joined the menu and toolbar surfaces, and
increased the space between stacked boards.

## 2026-12-01 — Card spacing and quieter columns

Increased Detailed card padding and column gutters. Simplified column counts,
idle action chrome, and column edges while retaining Compact row density.

## 2026-12-01 — Classic GTK typography

Unified the default font family, softened menu, category, and column weights,
and made due dates consistent across Detailed and Compact cards.

## 2026-12-01 — Approved Plain metadata mockup

Matched Classic GTK to the approved stacked workspace. The menu, toolbar, and
footer span the window. Cards show stronger titles and plain metadata, and board
counts sit beside their titles. The preview uses the reference tasks.

## 2026-12-01 — Desktop workspace redesign

Reorganized the Classic GTK command bar, category navigation, and status footer.
Added actionable empty and no-result states and clarified inline editing. Fixed
covered Settings and Column Types content, task teardown after category changes,
and the owning-category lookup for card Undo.

## 2026-12-01 — Shadow separation

Used subtle shadows and surface contrast for passive separators in Classic GTK.
Keyboard focus, drag destinations, and editing retain visible outlines.

## 2026-11-29 — Full-width board proportions

Reduced Classic GTK toolbar and Detailed card height. Detailed card actions
use a fixed menu slot, so hovering leaves Markdown and card positions stable.
The populated preview fits two Detailed boards above its collapsed summary at
both tested 1080p app scales.

## 2026-11-29 — Classic GTK spacing refinement

Reduced stacked-board outlines and tightened header and card spacing. Compact
rows now reserve a stable action slot. The populated 1080p preview shows all
three board headers at both effective app scales.

## 2026-11-29 — Detail + Compact Stack

Added saved per-board density and inline Compact disclosure for one card at a
time. Collapsed board headers now show progress counts when loaded. Added the
Classic GTK appearance for new profiles and a synthetic mixed-density preview.
The existing workspace and export formats are preserved. Verified 153 tests
and five/four full columns at 100%/125% effective app scaling on physical 1080p.
See the [layout review](docs/ui-review/detail-compact/REPORT.md) for evidence and
remaining desktop qualification.

## 2026-11-29 — 1080p UI work in progress

Recovered baseline ffdaf87 (2026-09-02) and preserved the uncommitted attention
prototype separately. Added viewport-based column fitting, compact column actions,
board-display menu, scrollable category navigation, column-owned card widths,
screen-bounded initial/dialog geometry, scrollable forms, image fitting, and
window-owned onboarding timers, and isolated populated preview tooling.
Baseline: 132 tests passed; revised: 138 tests passed. Physical desktop acceptance
and release qualification remain open. Earlier release quality is not reconstructed.
