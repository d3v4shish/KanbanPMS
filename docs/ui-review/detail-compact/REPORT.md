# Detail + Compact Stack review — 2026-11-29

Integrated on top of `adc1554`. Three Luna agents worked in independent lanes
on compact cards, board preferences and summaries, and Classic GTK styling with
a synthetic preview. Sol integrated the changes and ran the combined checks.
Validation ran serially to keep Qt and benchmark workloads separate.

The preview uses three synthetic boards. Release shows full Markdown,
Maintenance shows compact cards with inline disclosure, and Ideas displays a
collapsed summary. Personal workspace files and desktop settings stayed intact.

| Run | Logical client | Full columns per expanded board | Captures |
| --- | --- | --- | --- |
| Physical 1920×1080, 100% effective app scale | 1920×1052 | 5 | [Window](live-100.png) · [Geometry](live-100.json) |
| Physical 1920×1080, 125% effective app scale | 1536×842 | 4 with horizontal overflow | [Window](live-125.png) · [Geometry](live-125.json) |
| Offscreen 100% | 1888×960 | 5 | [Geometry](client-100.json) |
| Offscreen 125% | 1510×768 | 4 with horizontal overflow | [Geometry](client-125.json) |
| Offscreen resized | 1280×720 | 3 with horizontal overflow | [Geometry](client-1280.json) |

The physical monitor used XWayland. Qt scale factors 1.3 and 1.625 compensated
for the session's 1.3× XWayland coordinate basis to achieve 100% and 125%
effective app scale on HDMI-A-1. The monitor compositor stayed at 100%. Native
Wayland placement landed on a different monitor. Physical 125% compositor
qualification, the full manual workflow walkthrough, and release qualification
remain open.

From the project root:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -B -m pytest -q -p no:cacheprovider
.venv/bin/python scripts/preview_ui.py --capture --scale 1.25
.venv/bin/python scripts/preview_ui.py --capture --client-width 1280 --client-height 720
QT_QPA_PLATFORM=xcb QT_SCALE_FACTOR=1.3 .venv/bin/python scripts/preview_ui.py --capture --screen HDMI-A-1
QT_QPA_PLATFORM=xcb QT_SCALE_FACTOR=1.625 .venv/bin/python scripts/preview_ui.py --capture --screen HDMI-A-1
```

All 153 tests passed. Coverage includes saved density and collapsed state,
keyboard disclosure, complete Markdown and metadata through card drops and
save, filtering, and opening a card while a board is still loading. See
[startup measurements](../../../BENCHMARKS.md) for the serial baseline comparison.

## Board stack height regression

The expanded viewport kept its previous height after switching to Compact.
The old calculation treated the current host height and its fixed minimum as
lower bounds, so compact cards shrank while the board retained empty space.
The revised calculation uses current content height and the board's true
minimum on each layout pass. Reproduce with synthetic data from the project
root:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_ui_layout.py -k switching_to_compact_shrinks_the_board_body
```

The test switches one board from Detailed to Compact and back, checking that
its body reclaims space and then grows for full content. Blog inbox capture is
deferred because the configured Blog workflow and inbox were unavailable.

## Classic GTK spacing pass — 2026-11-29

With the same ten Release cards, nine Maintenance cards and one open Compact
card, the collapsed Ideas header moved into the first 125% view. Compare the
[previous layout](spacing-before-125.png) and [revised layout](spacing-after-125.png)
at an identical 1510×768 logical client size.

Observed on physical HDMI-A-1 at 1920×1080 using the XWayland commands above
with `--open-compact-card`. All three headers fit at both scales. Expanded
boards fit five columns at 1920×1052 logical and four at 1536×842 logical, with a
339 px horizontal scroll range at the latter size. The compositor stayed at
100%. The 1280×720 offscreen capture with 120% UI and card text showed three
full columns and used stack scrolling for the lower header.

All 154 Qt tests passed. The new regression checks Compact row height,
metadata and action alignment, hover stability, keyboard disclosure and
editing without overlapping the summary. The existing drop-and-save test
exercises both densities. Native 125% desktop qualification remains open.

Reproduce the revised client render from the project root with
`.venv/bin/python scripts/preview_ui.py --capture --scale 1.25 --open-compact-card`.
The Compact action toolbar previously overlapped the summary because the
overlay was positioned at the top of the card while its spacer was below the
summary. Compact viewing now uses a fixed action slot, and the edit toolbar
reserves space below the summary. Blog capture remains deferred because the
configured inbox was unavailable.

## Full-width proportions — 2026-11-29

Compared the same fixtures before and after on HDMI-A-1, using the Blueprint
palette with Classic GTK layout. Both effective app scales were produced with
the XWayland overrides documented above. The compositor stayed at 100%.

| Effective app scale | Detailed + Detailed | Detailed + Compact |
| --- | --- | --- |
| 100% | [Before](proportions/before-100-detailed.png) · [After](proportions/after-100-detailed.png) | [Before](proportions/before-100-mixed.png) · [After](proportions/after-100-mixed.png) |
| 125% | [Before](proportions/before-125-detailed.png) · [After](proportions/after-125-detailed.png) | [Before](proportions/before-125-mixed.png) · [After](proportions/after-125-mixed.png) |

The first board started at logical y=88, down from y=116. A one-line Detailed
card with priority measured 58 px, down from 82 px. In the two-Detailed-board
view, Ideas moved from y=880 to y=699. All three headers fit in both density
combinations at both scales, with five full columns at 100% and four at 125%.
Adjacent JSON files record the logical client sizes and scroll ranges.

The light palette also fit all three headers at 1510×768. The 1280×720 Blueprint
capture with 120% UI and card fonts showed three columns and used vertical
scrolling for Ideas. The 156 passing Qt tests include a hover and keyboard
focus geometry regression, a full Markdown and fitted image check, editor
layout and spacing checks, and the existing drop-and-save coverage.

From the project root:

```bash
.venv/bin/python scripts/preview_ui.py --capture --scale 1.25 --both-detailed
.venv/bin/python scripts/preview_ui.py --capture --client-width 1280 --client-height 720 --large-text --both-detailed --theme blueprint
QT_QPA_PLATFORM=xcb QT_SCALE_FACTOR=1.625 .venv/bin/python scripts/preview_ui.py --capture --screen HDMI-A-1 --theme blueprint --both-detailed
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_compact_cards.py -k classic_detailed
```

The old Detailed edit/delete overlay reserved space on hover. The new action
menu uses a stable trailing slot, and the editor places its toolbar directly in
the layout. The height reductions are from stack chrome, viewer chrome, and
Markdown block spacing. Blog capture is deferred because the configured inbox
is unavailable. Native 125% compositor qualification remains open.

## Shadow separation — 2026-12-01

The Classic GTK layout now uses short cast shadows for cards, column and board
headers, the toolbar and the sidebar divider. Drag targets, keyboard focus
and editing retain clear outlines. Shadows are painted inside the existing
gutters, with no geometry or preference changes. Both palettes use opaque
stops blended with the backdrop to avoid a light stripe in the dark splitter.

On HDMI-A-1, the first view still showed all three board headers and retained
five full columns at 100% and four at 125% effective app scaling. The sample
Detailed card remained 58 logical px tall. The captures match the layout and
scaling settings above. Use the neighboring JSON for client geometry.

- [Blueprint at 100% with two Detailed boards](shadows/blueprint-100.png)
- [Classic GTK at 125% with a Compact card expanded](shadows/classic-125.png)

158 Qt tests passed, including checks for the painted gradient and visible
drop boundaries. Reproduce from the project root with
`QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_ui_styles.py -k 'fading_shadow or drag_boundaries'`.
Blog capture is deferred because the configured inbox is unavailable.

## Classic GTK sidebar and menu — 2026-12-01

Category rows use a tinted selection and a keyboard focus outline. The two
command rows share a surface with one shadow along the workspace edge.
The board gutter measures 14 logical pixels at default app scale, including
the board's existing bottom padding.

On HDMI-A-1 at physical 1920×1080, both expanded boards show five full columns
at 100% effective app scale and four at 125%, including with one Compact card
expanded. All three board headers are in the first view. At 1280×720 with
120% text, the sidebar and toolbar fit and the Ideas summary is reachable by
vertical scrolling. Native 125% compositor scaling is still pending.

All 164 Qt tests passed. The workspace test exercises category creation,
keyboard selection, Ctrl+F, resizing the sidebar, and the narrow Filters
menu.

Reproduce from the project root:

```bash
QT_QPA_PLATFORM=xcb QT_SCALE_FACTOR=1.3 .venv/bin/python scripts/preview_ui.py --capture --screen HDMI-A-1
QT_QPA_PLATFORM=xcb QT_SCALE_FACTOR=1.625 .venv/bin/python scripts/preview_ui.py --capture --screen HDMI-A-1 --open-compact-card
.venv/bin/python scripts/preview_ui.py --capture --client-width 1280 --client-height 720 --large-text
```

## Workspace redesign — 2026-12-01

Classic GTK separates working commands from save, backup, lock, and undo
feedback. The sidebar puts category creation next to navigation. Board
headers keep density and disclosure visible, and management actions are in
their menus. Matching boards retain their expansion preferences while
filtering. Empty categories and zero results offer the corresponding action.

The shared dialog shell constructs its scrolling body and fixed footer
before showing the window. Previously a scroll host inserted on show covered
the existing children. The inline editor presents a Done button, image
menu, and labeled fields. Visible widgets detach their event filters and
owned timers on disposal, fixing a reproduced abort on edit, search,
category switch, and close. Card deletion now finds the actual owning
category even when the board is in a scroll container, restoring Undo.

| Effective app scale on HDMI-A-1 | Blueprint, two Detailed boards | Classic GTK, mixed with short card open |
| --- | --- | --- |
| 100%, 1920×1052 logical | [Before](shadows/blueprint-100.png) · [After](desktop/blueprint-100.png) | [After](desktop/classic-100.png) |
| 125%, 1536×842 logical | [After](desktop/blueprint-125.png) | [Before](shadows/classic-125.png) · [After](desktop/classic-125.png) |

All three sample headers remained visible. The expanded boards fit five
columns at 100% and four at 125%, with board-level horizontal overflow.
The first header began at y=86 and the sample Detailed card was 58 logical
px. Native 125% compositor scaling remains open. The current monitor
configuration stayed at 100%.

At 1280×720 and 120% text, the toolbar and [Settings](desktop/settings.png)
remained reachable, with vertical stack scrolling. Additional views show
[inline editing](desktop/inline-editor.png), [zero results](desktop/search-empty.png),
[an empty category](desktop/empty-category.png), and [failure feedback](desktop/status-error.png).

All 161 Qt tests passed. Synthetic workflow checks exercised the inline
editor, filters, retry, all three dialogs, category switching, archive and
restore, export and import handlers with controlled file paths, and reopening
saved Markdown and board state. Drag-and-drop and Undo ran through the Qt
suite. The onboarding tour replayed from Help, and the date calendar and image
menu kept the editor open. The shutdown path that previously aborted exited
successfully.

Reproduce the workspace capture from the project root:

```bash
.venv/bin/python scripts/preview_ui.py --capture --scale 1.25 --both-detailed --theme blueprint
.venv/bin/python scripts/preview_ui.py --capture --client-width 1280 --client-height 720 --large-text --both-detailed --theme blueprint
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q -k 'classic_workspace_filter_states or scroll_viewport or shutdown_stops'
```

Blog capture is deferred because the configured inbox is unavailable. The
dialog layering fix and the teardown reproduction and results are recorded
here for later capture.

## Approved Plain metadata mockup — 2026-12-01

| Approved mockup | Actual PyQt window |
| --- | --- |
| [![Approved mockup](mockup-match/approved-reference.png)](mockup-match/approved-reference.png) | [![Classic GTK at 100%](mockup-match/classic-100.png)](mockup-match/classic-100.png) |

The Classic GTK palette uses pale gray panels, muted blue column headers,
near-white cards, subtle shadows, and plain priority and date text. The
compositor still draws the title bar. Commands span the window above the
category sidebar and board stack, and the active category's status bar
spans the bottom. Board titles now have adjacent counts. Card titles use
the existing leading Markdown heading or standalone paragraph. Formatting
marks affect only the display document and leave the saved source intact.

| Run | Logical client | Full columns | Captures |
| --- | --- | --- | --- |
| Physical 1080p, 100% effective app scale | 1920×1052 | 5 | [Window](mockup-match/classic-100.png) · [Geometry](mockup-match/classic-100.json) |
| Physical 1080p, 125% effective app scale | 1536×842 | 4 | [Window](mockup-match/classic-125.png) · [Geometry](mockup-match/classic-125.json) |
| Offscreen Blueprint at 120% text | 1280×720 | 3 | [Window](mockup-match/blueprint-1280.png) · [Geometry](mockup-match/blueprint-1280.json) |

All three headers fit at both physical sizes. At 125% the open Compact
card still fit and expanded boards had a 335 px horizontal scroll range.
Used the same XWayland process overrides documented earlier. The monitor
compositor remained at 100%. Native 125% qualification remains open.

163 Qt tests passed, including category chrome and hint routing, link and
body preservation in the title renderer, and the existing drop/save test
in both densities. The synthetic app walkthrough switched categories,
checked Vim hints on the moved search field, edited and saved Markdown,
confirmed single Compact disclosure, and reopened the exact saved source
and density preferences.

From the project root:

```bash
.venv/bin/python scripts/preview_ui.py --capture --theme 'classic gtk'
.venv/bin/python scripts/preview_ui.py --capture --scale 1.25 --open-compact-card
.venv/bin/python scripts/preview_ui.py --capture --client-width 1280 --client-height 720 --theme blueprint --large-text
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q -k 'chrome_tracks_active or leading_title or density_keeps'
```

Blog capture is deferred because the configured inbox is unavailable. The
category chrome ownership and display-only Markdown design are recorded in
the project architecture notes.

## Typography refinement — 2026-12-01

Qt resolved the sampled Classic GTK menu, search, filters, category, column,
status, and card text to Noto Sans on HDMI-A-1. Menu, column, and category
labels now resolve to Qt DemiBold. The Detailed sample still uses a bold
16 px title, 15 px notes, and 12 px metadata. The board heading font and
Markdown CSS overrides continue to take precedence over the default family.
Detailed and Compact use a common date format, with an unpadded day and a
year when it differs from the current year. Unparsed date text stays intact.

All 164 Qt tests passed, including a regression comparing the date label
in both densities. All three sample headers fit at both 1080p effective app
scales, with five or four full columns respectively. The Blueprint large-text
check fit at 1280×720. Native 125% compositor scaling remains open.

[Updated capture](typography/classic-100.png) ·
[125% geometry](typography/classic-125.json) ·
[1280×720 geometry](typography/blueprint-1280.json)

From the project root, run
`QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_compact_cards.py -k due_date_agrees`
to check both date labels. Blog capture remains deferred because the
configured inbox is unavailable.

## Card spacing and quieter columns — 2026-12-01

Detailed cards have 10 px side padding, 6 px top and bottom padding, and
4 px between content and metadata at default scale. The trailing action
slot remains separate. Detailed card gaps grew from 5 to 8 px and Classic
GTK column gutters grew from 6 to 9 px. Compact rows retain their spacing.
Counts and idle overflow controls sit directly on the column header, and
column bottoms use the panel fill and gutter for separation. Cards retain
shadows, with focus and drop indicators still visible.

| Reference | Rendered window |
| --- | --- |
| [Approved mockup](mockup-match/approved-reference.png) | [Updated at 100%](spacing/classic-100.png) |
| [Previous Qt layout](typography/classic-100.png) | [Updated at 125% with a Compact card open](spacing/classic-125.png) |

The three board headers fit on HDMI-A-1 at both effective app scales, with
five and four full columns respectively. Native 125% desktop scaling
remains unverified. At 1280×720 with 120% text in Blueprint, a long Detailed
title wrapped inside its action slot and a Compact title elided with its
full tooltip. The lower board remained reachable by vertical scrolling.
See the [large-text capture](spacing/blueprint-1280.png).

All 164 Qt tests passed, including the updated card padding and height
checks, Compact row size, and the drop/save regression in both densities.
Reproduce the larger-text layout from the project root with
`.venv/bin/python scripts/preview_ui.py --capture --client-width 1280 --client-height 720 --large-text --theme blueprint`.
Blog capture is deferred because the configured inbox is unavailable.

## Column navigation and filtered editing — 2026-12-01

The horizontal bar requested zero height with the default profile stylesheet
even when its scroll range was positive. The board now sizes the bar explicitly
and offers a Columns menu. Tab focus reveals the focused control in both the
board and the stack. Filtered layouts use the displayed columns for the scroll
extent and retain the regular card width.

All 167 Qt tests passed. The added checks exercise the picker and focus, scoped
search on stored and loaded boards, filtered editing in both densities,
read-only creation, and a shortcut queued during board hydration.
On physical HDMI-A-1, both expanded boards fit five full columns at 100%
and four at 125% effective app scale. All three headers stayed in the first
view, including with one Compact card expanded at 125%. The 1120×720 client
with 120% text fit both selected filter values, Clear and Board Actions.
Native 125% compositor scaling remains open.

From the project root, run
`QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_ui_layout.py -k 'column_picker or filtered_cards_can or add_card_shortcut_completes'`
for the new interaction checks. Use the physical preview commands in the
sidebar and menu review to reproduce the column fit.

## Inline Markdown editor — 2026-12-01

The card stores Markdown source. The editor highlights common emphasis and
headings, inserts Markdown through Format, and reuses the card renderer for
Preview. Preview stays inside the edit session so the source and undo history
survive the switch. The paste path converts rich clipboard content to Markdown
after checking for managed images.

All 168 Qt tests passed. The formatting regression opens the editor by
double-clicking a Detailed or Compact card, applies bold, switches to
Preview and back, undoes the edit, and checks formatted paste. Reproduce
from the project root with
`QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_compact_cards.py -k inline_markdown_formatting`.
The synthetic editor and its preview fit at 1120×720 with 120% text and
on HDMI-A-1 at 100% effective app scale.

## Inline editor typography and color — 2026-12-01

Classic GTK source and preview share the card type scale, an eight-pixel
document inset at default scale, and a lightly tinted writing surface.
The editing actions share one row when the column can fit it. At smaller
widths the formatting controls wrap as a group. Keyboard focus uses the
theme outline, and the preview toggle and Done action use tinted fills.

All 168 Qt tests passed. The Compact editor regression checks the shared row,
the narrow fallback, and matching source and preview insets. Rendered checks
include the 1920×1080 display at 100% and 125% effective app scale and a
1120×720 client with 120% text in Classic GTK light and Blueprint palettes.
Open a sample card from the preview and compare its source and rendered
content with the Preview toggle.

## Rendered card typography — 2026-12-01

Qt imports HTML headings with a relative size that can override the card
stylesheet. Classic GTK now normalizes the rendered heading sizes while
keeping the heading blocks, link targets, and emphasis. At default scale,
card titles use 16 px semibold Noto Sans, body uses 15 px, and Compact titles
and metadata use 13 px and 12 px respectively.

All 168 Qt tests passed. The typography regression checks the actual Qt
font sizes and structure for Markdown and plain titles under the supplied
profile stylesheet. Rendered checks cover the mixed board stack on HDMI-A-1
at 100% and 125% effective app scale, and Blueprint with 120% text at 1120×720.

## Card proportions — 2026-12-01

Classic GTK viewer titles are 15 px and body text is 14 px with 20 px line
spacing. Detailed cards have 14 px side insets, 8 px vertical insets, and
6 px before metadata. Compact rows use 10 px sides and 2 px vertical
insets. Expanded Compact cards use 12 px sides and 6 px vertically.
Terracotta retains the palette's palette-relative body and metadata colors,
including warm emphasis on urgent dates in both views.

All 168 Qt tests passed. On physical HDMI-A-1 the Terracotta stack shows
five full columns at 100% effective app scale and four at 125%, with all
three sample board headers in the first view. At 1120×720 with 120% text,
the long Markdown heading wraps, and the Compact card and its metadata
remain reachable by scrolling.

## Compact cards across presets — 2026-12-01

Before the change, the Terracotta Bento sample row grew from 33 to 78 px
when hovered. Its overlay reserved space below the collapsed summary.
All presets now use padding around the summary and a fixed trailing menu.
The expanded Markdown and rendered editor preview use the shared card type.

All 169 Qt tests passed. The Compact regression exercises visual stability
through hover, focus and hydration, plus inline editing in every preset.
Bento and Terracotta showed five full columns at 100% effective app scale
and four at 125% on HDMI-A-1. Ideas is below the first view at 125%. At
1120×720 with 120% text, scrolling exposes the Maintenance board and its
Compact metadata and controls.

Reproduce the mixed stack from the project root with
`.venv/bin/python scripts/preview_ui.py --style-preset bento --theme terracotta --open-compact-card`.

## GTK proportions in Bento — 2026-12-01

Bento shares the GTK typography, card insets and workspace spacing.
It uses its existing corner radii and palette. The Terracotta sample
shows all three board headers on HDMI-A-1 at both effective app scales,
with five full columns at 100% and four at 125%. At 125%, Ideas starts
at 674 logical px, down from 921 before the shared layout. At 1120×720
with 120% text, the lower board remains reachable by scrolling.

All 170 Qt tests passed, including Bento title sizes, padding, rounded
cards, and switching workspace styles with an active category.

## Bento outlines and shadows — 2026-12-01

Bento uses tinted board and column surfaces and a short card shadow clipped
to its radius. A column frame selector applies only to the column itself.
Hover uses a tint, while focus, active inputs and drop targets use outlines.

All 170 Qt tests passed, including the Bento shadow fade and drop contour.
Terracotta showed all three board headers, with five full columns at 100%
and four at 125% effective app scale on HDMI-A-1. Blueprint rendered at
1120×720 with 120% text, including visible Compact controls and a themed
status strip.

## Two layout presets

Classic GTK and Bento both displayed five complete columns at 100% and
four at 125% effective app scale on HDMI-A-1 with the Terracotta palette.
The comparison used the synthetic Release and Maintenance boards, with a
Compact card expanded. Both boards had horizontal overflow at 125%.

Reproduce from the project root with
`.venv/bin/python scripts/preview_ui.py --capture --screen HDMI-A-1 --theme terracotta --open-compact-card --style-preset bento`.
Use `QT_QPA_PLATFORM=xcb` with `QT_SCALE_FACTOR=1.3` or `1.625` on this
desktop, and repeat with `--style-preset 'classic gtk'`.

The offscreen Qt suite passed 172 tests, including preset migration,
Settings selection, live layout switching, and rich editing in both
densities. The preview CLI lists two choices and rejects retired IDs.

## Desktop UI cleanup

The offscreen Qt suite passed 174 tests. Shared menu actions and keyboard
shortcuts each dispatched once. The menu tests exercised column color selection
and clearing, deletion confirmation and cancellation, and read-only actions.
Existing tests covered the narrow toolbar and rich editing in both densities.

The Terracotta mixed-density preview fit five complete columns at 100% and
four at 125% effective app scale in both layouts on HDMI-A-1. Use the same
preview commands as in the preceding review.

## Viewer card dragging

The Qt regression tests exercised the drag threshold, cursor changes,
Shift selection, double-click editing, and read-only and loading states.
The drop handler retained same-column reordering and rejected cross-board
drops. A populated desktop preview on the primary X11 display moved a
Classic GTK Detailed card from its rendered viewport and a Bento Compact
card from its summary onto occupied columns. Both moves used Qt's native
drag-and-drop path and saved through the existing coordinator.

## Four color themes

Terracotta, Cool Gray, Black, and Blueprint rendered in both Classic GTK
and Bento on the 1920×1080 HDMI-A-1 display at 100% effective app scale.
All five columns, the open Detailed and Compact boards, and the collapsed
Ideas header stayed visible through live theme switches. Black used
black workspace chrome and near-black cards. Blueprint used tonal navy
layers. The same palette controls the card viewer, rich editor, menus,
and drop highlights in both layouts.

All 177 offscreen Qt tests passed, including saved-theme migration,
theme selection, text contrast checks, and expanded board heights
through repeated theme switches.

From the project root, reproduce a single capture with
`QT_QPA_PLATFORM=xcb QT_SCALE_FACTOR=1.3 .venv/bin/python scripts/preview_ui.py --capture --screen HDMI-A-1 --theme black --style-preset bento`.
Repeat with `terracotta`, `cool gray`, and `blueprint` and with the
`classic gtk` preset.

## Workspace interaction fixes

On 2026-12-01 the populated Release and Maintenance boards produced the
same column fit in Classic GTK and Bento. The desktop checks used HDMI-A-1
and the Qt scale overrides documented above. The narrow client used
`--capture --client-width 1120 --client-height 720 --large-text`.

| Client | Full columns per expanded board |
| --- | ---: |
| 1920×1052 logical, effective 100% on the 1080p screen | 5 |
| 1536×842 logical, effective 125% on the same screen | 4 |
| 1120×720 offscreen, 120% UI and card text | 3 |

A synthetic workspace started with ten Release cards and nine Maintenance cards.
Using Ctrl+Shift+N from the Maintenance editor increased only Maintenance
to ten. Removing Backlog promoted To Do to the visible Add Card position.
Clicking a rendered link dispatched once to a local Qt URL handler. Editing
Appearance and then opening Advanced kept the selected theme. A text-only
search with zero matches showed the category and a single Clear search button.

The Qt regressions exercise all three settings conflict choices, delayed
creation in a non-first column, locked workspaces, column deletion with
rendered links, menu mnemonics and arrows after changing category, and
focus after clearing filters. Run them from the project root with
`QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q`.

## Card and column spacing

The 2026-12-02 review used a Terracotta Bento board with one short card,
a Markdown checklist, two empty columns, and a multiline note. The old
card-width calculation omitted the frame insets. With a nominal 5 px
layout margin, the test board had 5 px on the left and 3 px on the right
when measured inside the column frame.

| Measured at default scale | Before | After |
| --- | ---: | ---: |
| Left and right gaps inside the column frame | 5 px and 3 px | 10 px and 10 px |
| Gap below each column header | 5 px | 10 px |
| Gap between Detailed cards | 8 px | 12 px |
| Detailed card padding, horizontal and vertical | 14 px and 8 px | 16 px and 12 px |
| Gap between Compact cards | 5 px | 5 px |

[Before and after with the same sample board](card-spacing-before-after.png)

On HDMI-A-1, both presets fit five full columns at effective 100% scale
and four at 125%, with the Compact card expanded. At 1120×720 with 120%
text, the Detailed inline editor wrapped text in both presets and kept
Format, Source, Image, and Done visible. The offscreen Qt suite passed 198
tests. Its geometry checks cover equally inset cards, new card insertion,
stable hover width, and the transition from Detailed to Compact.

From the project root, run the following capture command on the 1080p
desktop. Repeat with `--style-preset bento` and both Qt scale overrides.
The overrides account for the desktop scaling on this monitor.

```bash
QT_QPA_PLATFORM=xcb QT_SCALE_FACTOR=1.3 .venv/bin/python scripts/preview_ui.py --capture --screen HDMI-A-1 --theme terracotta --style-preset 'classic gtk' --open-compact-card
# Repeat with QT_SCALE_FACTOR=1.625 for effective 125% app scale.
```

For the narrow editor check, launch `scripts/preview_ui.py` with
`--client-width 1120 --client-height 720 --large-text` and open the
first Detailed card. The preview uses an isolated data directory.

## Column menu colors

On 2026-12-02, the rightmost visible column's menu in Terracotta Bento
rendered with a black background on HDMI-A-1. The column header styled
its color picker but left the action menu on the Qt desktop palette.
The action menu now uses the shared popup style.

On the same display, the popup rendered with a warm light background in
Terracotta and a black background with light text in Black, in both
Classic GTK and Bento. To reproduce, open the populated preview and click
the column header's vertical ellipsis. The regression test renders the
popup and checks its colors after switching palettes in both presets.

```bash
.venv/bin/python scripts/preview_ui.py --style-preset bento --theme terracotta
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_ui_layout.py -k column_popup_uses_active_theme
```

## Stack navigation and completion

The 2026-12-02 check used an isolated category with 12 boards, a pinned tall
board, and dates in an open column and a column named Finished. The Overdue
filter matched the open card and retained all five stages. Header counts
reported matches and totals. An empty stage offered Add card beside the stack
top and a populated stage with zero matches showed No matching cards.

Keyboard navigation moved to a collapsed board’s header. Escape closed the
picker and restored focus to search. With the tall board’s header offscreen,
the toolbar showed its name. At 1120×720 with 120% text, the category selector
and board picker remained reachable in Classic GTK and Bento. On HDMI-A-1
the populated preview fit five full columns at 100% and four at 125% effective
app scale in both presets.

Run the targeted acceptance checks from the project root:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_ui_layout.py -k 'completion_dates or tall_stack_jump or scoped_filters'
QT_QPA_PLATFORM=xcb QT_SCALE_FACTOR=1.3 .venv/bin/python scripts/preview_ui.py --capture --screen HDMI-A-1 --style-preset bento --theme terracotta --open-compact-card
```

Use Qt scale override 1.625 for the effective 125% desktop check and repeat in
Classic GTK. The test fixture advances the local calendar across midnight and
checks that a card's deadline moves from Today to Overdue without an edit.

## Consistency and recovery check

On 2026-12-02, separate edits to the source and the copy survived reopen for
both Import and Create Board From Template. A filtered drop placed C between
A and B, and Undo restored the full order including hidden cards. The first
New Board click worked with New Board 1 and New Board 2 already present.

On HDMI-A-1 at effective 125% app scale, Bento Black retained four complete
columns. The Workspace Settings labels were readable on dark surfaces and
the blank date editor opened on the current month. A disposable Qt session
also exercised Move to column, Undo, manual ZIP backup, and remaining in
the app after an injected save failure.

Run the focused regression checks from the project root.

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_ui_layout.py tests/test_compact_cards.py -k 'template_copies or filtered_drop or generated_names or blank_deadline'
```

## Inline writing space

The disposable Release and Maintenance boards exercised the Detailed and
Compact editors. The redesigned toolbar keeps Format, Editor options, and
Done visible on one row. Expanded Card details kept all controls within
the card at 1120×720 with 120% text. The smoke check used Terracotta,
Black, Blueprint, and Cool Gray and exercised source preview, date set and
clear, priority, archive state, image paste, and new-card text selection.

On HDMI-A-1, both layouts fit five complete columns at effective 100% and
four at effective 125%. The checks used `QT_SCALE_FACTOR` overrides to
account for the display setup.

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_compact_cards.py tests/test_ui_layout.py
```

## Quiet accents for rendered Markdown

The same Release Checklist card was rendered in Detailed, expanded Compact,
and Source Preview in both layouts and all four palettes. The Qt test checks
foreground contrast at 4.5:1 or higher against card, archived, preview, and
inline code surfaces. It also covers a wrapped quote, nested lists, both
checklist states, and a blue underlined hyperlink with its original target.
The preview exercised an inline code span too long for one line while
checking that the card stayed within its column.

The 1080p display fit five complete columns at effective 100% and four at
125% in both layouts. The check used HDMI-A-1 with Qt scale overrides.
Native compositor scaling was outside this check.

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_ui_styles.py tests/test_compact_cards.py tests/test_ui_layout.py
```

## Markdown structure colors

The release checklist fixture uses H1–H4, a Note callout, a Python fence, and
a two-column table. It was rendered and opened in rich mode in all four
themes and both layout presets. The editor, Source, and Preview were
exercised without changing the fixture's stored Markdown. Sample heading,
callout, table, and code text colors exceeded 5.8:1 on their tints.

## Markdown heading checkboxes

A mixed Release section included tasks under Installer checks and Smoke test.
The parent toggle checked all seven tasks. Workspace Undo and rich editor
Undo restored the fixture's mixed state. Changing the Installer subsection
saved independently and survived closing and reopening the disposable workspace.

The heading and checklist fixture was rendered in all four themes and both
layouts. The 1080p desktop fit five complete columns at effective 100% and
four at 125%. The offscreen tests also cover keyboard toggles, read-only and
Preview behavior, adjacent sections, and fenced or quoted examples.

## Source-style Markdown markers

The screenshot fixture renders three heading levels, two list items, an empty
list row, and a standalone checklist item. The viewer and Preview retain
formatted content and show heading hashes and list dashes. A heading click
updates the original shorthand marker. Workspace Undo restores the original
text, and selecting the checkbox again survives closing and reopening.

The check covered all four themes in Classic GTK and Bento. The physical
1080p monitor fit five complete columns at effective 100% and four at 125%.

## Markdown editor spacing

A fixture with adjacent headings, ordinary lists, paragraphs, and a wrapped
checklist was rendered in the editor, viewer, and Preview. Heading margins
match in the editable and rendered documents, and Qt resolves checklist text
to a fixed-pitch face. The section toggle and editor Undo preserve the original
Markdown. Both presets were checked in all four themes. The 1080p desktop fit
five complete columns at effective 100% and four at 125%.
