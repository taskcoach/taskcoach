# List Management Architecture

## Table of Contents

1. [TODO](#todo)
2. [Overview](#overview)
3. [Selection SSOT Principle](#selection-ssot-principle)
4. [Multi-Window Architecture](#multi-window-architecture)
5. [Select Next After Deletion](#select-next-after-deletion)
6. [Restoring the Selection After a Rebuild](#restoring-the-selection-after-a-rebuild)
7. [Status Bar Updates](#status-bar-updates)
8. [Selection-Driven Button Enable/Disable](#selection-driven-button-enabledisable)
9. [Tree Mode Button Enable/Disable](#tree-mode-button-enabledisable)
10. [Scroll After Rebuild (Tree Views)](#scroll-after-rebuild-tree-views)
11. [Stale Item Positions After Rebuild](#stale-item-positions-after-rebuild)
    - [Reordering Rows in Place](#reordering-rows-in-place)
12. [Windows: Scrollbar Adjustment on Content Changes](#windows-scrollbar-adjustment-on-content-changes)
13. [Row Hover Outline](#row-hover-outline)
14. [Mouse-Move Handler Inventory (Tree Views)](#mouse-move-handler-inventory-tree-views)
15. [Vampire CPU Usage](#vampire-cpu-usage)
16. [Divider Drags](#divider-drags)
17. [AUI Repaint Cascade on GTK3](#aui-repaint-cascade-on-gtk3)
18. [Moving Columns](#moving-columns)
19. [In-Place Editing](#in-place-editing)
20. [Between Sessions](#between-sessions)
21. [Text Too Wide for Its Column](#text-too-wide-for-its-column)
22. [Key Files](#key-files)

---

## TODO

1. **Selection highlight outline:** Add the same two-tone border outline
   (currently used for hover) around the currently selected row(s) as well.
   This would provide a stronger, more accessible visual indicator for
   selection — especially on low-contrast themes or when custom row colors
   make the default selection highlight hard to see. The hover outline
   infrastructure (`_hoverItem`, `PaintLevel`, `_refresh_hover_row`) could be
   reused or extended to also draw around selected items using a different
   color pair (e.g. `SYS_COLOUR_HIGHLIGHT` / `SYS_COLOUR_HIGHLIGHTTEXT`).

---

## Overview

Task Coach uses multiple viewer windows that can display the same underlying data. This document describes how list selection, refresh, and coordination between windows works.

---

## Selection SSOT Principle

**Single Source of Truth:** The widget is the source of truth for selection state.

**Reference:** `base.py:curselection()` - always returns `widget.curselection()` fresh.

**Key points:**
- No selection cache for reads
- Always query widget when selection is needed
- Commands get fresh selection when user triggers action
- Status bar queries fresh after its 500ms debounce

---

## Multi-Window Architecture

Multiple viewers can show the same data (e.g., two task list windows). When data changes:

```
Domain layer changes (e.g., task deleted)
    │
    ▼
onPresentationChanged() fires to ALL viewers
    │
    ├── Window A receives event
    │   └── Handles based on its own widget state
    │
    └── Window B receives event
        └── Handles based on its own widget state
```

Each window independently:
1. Refreshes its display
2. Checks its own selection state
3. Takes action if needed (e.g., select next item)

---

## Select Next After Deletion

When items are deleted and the selection becomes empty, select the "next" item for better UX (accessibility best practice).

### The Timing Problem

```
on_presentation_changed(event):
    │
    ├── BEFORE refresh(): Widget has old state (deleted items still visible)
    │   └── Can query: selected items, the rows around them
    │
    ├── refresh(): Widget updates
    │
    └── AFTER refresh(): Deleted items gone, positions shifted
        └── Cannot determine where deleted items were
```

### Which Row Gets Selected

**Ruled by designer 2026-10-05**, the same in every view (tasks,
categories, notes, efforts, attachments): "we should be doing the
modern best practices, which means that the row stays on its current
index". The selection stays on the same line: the row that moves up
into the deleted row's place. When the deleted row was the last one,
the new last row, above it. Repeated deletes walk down the list.

Rows, not siblings: the row moving into a deleted child's place may
be the next top-level task, when the child was the last open one; a
deleted parent's place goes to the row after its children. Several
rows deleted: the row after the bottommost one. With auto scroll off
the view does not scroll to it, the lists as the trees
(`stable_viewport()`).

Platform conventions behind the ruling: GTK 3's tree view ("If the
cursor row got deleted, move the cursor to the next row",
`gtk_tree_view_row_deleted()`, the previous one only when there is
none), Qt's item views, the W3C listbox example ("focus lands on the
first of the subsequent options that is still present"), Outlook,
Thunderbird, Gmail and Apple Mail by default
([REFINEMENT_REFACTOR.md](REFINEMENT_REFACTOR.md#to-do) 18).

History: Task Coach kept the sibling at the same place, else the last
sibling, else the parent, until 2026-08-24 (f776d544d), when a fix of
the focus and scroll after a delete also made the trees take the row
above, with no ruling; the lists kept the same line. Changing this
rule takes a new ruling ([DEVELOPMENT.md](DEVELOPMENT.md#design));
`ViewerTest.py` and `EffortViewerTest.py` test it on rows where the
two rules differ.

### Solution: Capture Neighbouring Rows Before Refresh

**Reference:** `base.py:on_presentation_changed()`, `_capture_selection_info()`, `select_next_items_after_removal()`, `treectrl.py:selection_neighbours()`

The index of the deleted row cannot be recovered from the presentation:
by the time `on_presentation_changed` fires, the domain layer has
already removed the item, so `children(parent)` no longer contains it.
Only the widget still holds the old order. `selection_neighbours()`
therefore walks the widget's tree and returns the two chains of objects
around the selection, nearest row first.

Flow:
1. BEFORE refresh: `_capture_selection_info()` calls
   `widget.selection_neighbours()` -> `{"above": [...], "below": [...]}`
2. Call `refresh()` - widget updates, deleted items gone
3. AFTER refresh: if selection empty, `select_next_items_after_removal()`
   selects the first entry of `below` that is still in the presentation,
   falling back to the first surviving entry of `above`

Walking chains rather than picking a single neighbour handles
multi-select deletes: the rows between the survivors are skipped because
they are no longer in the presentation.

`selection_neighbours()` does its own tree walk instead of calling
upstream `GetPrevVisible`/`GetNextVisible`, because those also test
whether the row is scrolled on screen and would skip off-screen rows.

### Edge Cases

**Deleted the last row:**
- Nothing below, so the first surviving row above is selected

**Deleted the only row / whole list emptied:**
- Both chains are empty, nothing is selected

**Parent also deleted:**
- The parent is not in the presentation, so it is skipped like any other
  removed row and the walk continues outward

**Moved by drag and drop:**
- A move reaches the viewer as a removal, then an addition, so the
  removal selects a neighbour. The tree control then selects the
  dragged items where they landed (`TreeListCtrl.__select_dropped()`),
  the view following them when auto-scroll is on. However a drag ends,
  dropped, refused or cancelled with Escape, the dragged items stay
  selected (`select_dragged_items()` in `widgets/draganddrop.py`).
  The end of a drag does not select the drop target: as the tree's
  current row it would take the button's release for a second click on
  it and start the in-place editor, on whatever row is current when its
  timer fires (P124 in
  [MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#pre-existing-issues)).

**Widgets without a row order** (timeline, calendar, square map):
- These have no `selection_neighbours()`; they keep the older
  parent-plus-index capture, where "next" means `min(len(siblings) - 1,
  index)`

**Benefits:**
- No cache maintained on every selection change
- State captured only when needed (before refresh on removal)
- Each window captures its own state independently

### Scrolling

The new selection is adjacent to the deleted row, so
`on_presentation_changed` then runs the usual
`scroll_to_selection_centered()` for the "Delete selected item" row of
the [scroll behavior table](#scroll-behavior-by-user-action), gated by
`view.autoscrollselection` like every other path.

Restoring the viewport needs one extra step, though. See
[Stale Item Positions After Rebuild](#stale-item-positions-after-rebuild).

### List Viewers

The effort and attachment views use the same rule and code. Their
native list keeps row *numbers* selected, and the presentation has
changed before the list refills, so `VirtualListCtrl` keeps the
objects of its rows at each refill (a list, and a dict for their
rows): `curselection()` and `selection_neighbours()` read them, and
after the refill the same objects are selected again, the keyboard's
current row with them, without scrolling. A row added above, a sort or
a filter no longer moves the selection to another item (P100). Painting
reads the presentation, as before.

---

## Restoring the Selection After a Rebuild

**Reference:** `treectrl.py:_do_full_rebuild()`, `_refresh_selection()`, `select()`

A tree view rebuilds its rows when their order or set changes (a sort,
a filter or search, the tree/list switch, an item added, removed or
moved); otherwise it refreshes them in place and the selection stays.

The rebuild saves the selected objects, deletes and re-adds every row,
highlighting the saved ones as it adds them (`_refresh_selection()`),
and after `Thaw()` (`SelectItem()` does nothing on a frozen tree)
selects them with `select()`: `UnselectAll()`, then `SelectItem()` per
row. In a multi-selection tree `SelectItem()` toggles, so
`UnselectAll()` must first clear the rows the rebuild highlighted. It
clears only the rows in the tree's selection set, so the rebuild
highlights through `SetItemHilight()`, which keeps that set. When it
highlighted rows on their own, every restored row toggled off on the
builds running wxPython 4.2.4 or later (P118, GitHub #385;
[BUNDLED_TREE_WIDGET.md](BUNDLED_TREE_WIDGET.md#one-widget-two-files)).

A selection that does not come back looks like a deletion to
`on_presentation_changed()`, and [Select Next After
Deletion](#select-next-after-deletion) selects a neighbour: a lost
selection after a filter or search shows as another task selected.

---

## Status Bar Updates

Status bar displays info about current selection. Uses debouncing to avoid excessive updates.

### Event Flow

```
Selection changes in widget
    │
    ▼
onSelect() fires
    │
    ▼
send_viewer_status_event() - sends a Publisher event
    │
    ▼
StatusBar receives event, restarts 500ms timer
    │
    ▼
After 500ms of no changes:
    │
    ▼
StatusBar queries curselection() - gets fresh data
    │
    ▼
StatusBar displays status
```

**Key point:** Selection is queried ONCE, only when actually displaying (after debounce).

---

## Selection-Driven Button Enable/Disable

See [MENUS.md](MENUS.md) for the menu-side architecture (menu items answer
wx's `EVT_UPDATE_UI` when a menu opens and before a shortcut).

Toolbar and menu commands that depend on selection state (Edit, Delete, Cut,
Copy, etc.) update their enabled state via Publisher signal — not polling.
The viewer computes selection state once on selection change and fires a
per-instance event. Each command subscribes directly.

This replaces the former `EVT_UPDATE_UI` polling pattern where ~15 buttons
called `curselection()` (walking `GetSelections()` + `GetItemPyData()`)
every 200ms. See [Vampire CPU Usage](#vampire-cpu-usage) for the full
problem description.

### Signal Flow

```
EVT_TREE_SEL_CHANGED / EVT_LIST_ITEM_SELECTED / DESELECTED
    └── widget.onSelect()
        └── selectCommand() → viewer.onSelect()
            ├── patterns.Event(selection_changed_event_type, self, has_selection).send()
            │   └── _SelectionSync._on_selection_changed(event)
            │       └── toolbar.EnableTool(id, command.enabled(None))
            └── patterns.later.soon(sendViewerStatusEvent)  [existing]

EVT_TREE_ITEM_EXPANDED / COLLAPSED, the selection changed since
EXPANDING / COLLAPSING (tree views)
    └── viewer.onSelect()   (as above)
```

Collapsing a parent drops its hidden children from the selection
(`GetSelections()` skips collapsed branches) and expanding brings back
those still marked, but the widget sends no selection event, so
`TreeViewer` compares the selection before and after.

### Design

**Viewer** (`base.py`): Fires a Publisher event on selection change using
a per-instance event type (`selection_changed_event_type()`). Same pattern as
the tree mode toggle — see
[PUBLISHER_OBSERVER.md — Case Study: Tree Mode Toggle](PUBLISHER_OBSERVER.md#case-study-tree-mode-toggle).

**Helper** (`_SelectionSync` in `uicommand.py`): A small wiring object
that subscribes to the viewer's selection signal via `registerObserver`
and calls `command.enabled()` → `toolbar.EnableTool()` on change. Each
command creates one in its `append_to_toolbar`.

**Commands**: Each selection-dependent command creates a `_SelectionSync`
in `append_to_toolbar` and owns its `enabled()` check. Toolbar signals and
the menus' update events both call `command.enabled()`: one source of
truth.

### Between Sessions

What a list shows again when the file is reopened (checked 2026-10-05
on the virtual display, two sessions with a 2,000-task file: expand a
task, sort by subject, scroll down, select a row, quit, reopen):

| Kept | Where |
|---|---|
| Expanded rows | The file: each task's `expandedContexts` |
| Sort, tree or list mode, the columns shown, their widths and order, the search text, the status filters | The settings, each view's section |
| The panes and the window's size and place | The settings (`[view] perspective`, `[window]`) |

| Not kept | At the start |
|---|---|
| The selection | Nothing selected |
| The scroll position | The top of the list |

The same in the release (master saves neither). Kept so, **ruled by
designer 2026-10-05** ("Restore the selection and scroll position on
reopen? No!").

## Key Files

| File | Role |
|------|------|
| `taskcoachlib/gui/viewer/base.py` | Cache, properties, Publisher event |
| `taskcoachlib/gui/uicommand/uicommand.py` | `_SelectionSync`, command wiring |
| `taskcoachlib/gui/uicommand/base_uicommand.py` | `MenuItem` subclass, `UICommand` base |

---

## Tree Mode Button Enable/Disable

See [MENUS.md](MENUS.md) for the menu-side architecture.

The Expand All and Collapse All toolbar buttons are only meaningful in tree
mode. Their enabled state is driven by a Publisher signal from the viewer —
the same per-instance pattern used for
[selection-driven buttons](#selection-driven-button-enabledisable).

### Signal Flow

```
Toolbar Dropdown / Menu Radio
    └── viewer.set_tree_mode(value)  (task.py)
        ├── self.options.treemode = value     ← persistence
        ├── presentation().set_tree_mode(value) ← data layer
        └── patterns.Event(view_settings_changed_event_type, self).send()
            ├── _ViewSettingsSync._on_view_settings_changed(event)
            │   └── toolbar.EnableTool(id, command.enabled(None))
            └── TaskViewerTreeOrListChoice._on_view_settings_changed(event)
                └── set_choice(<the view's section>.treemode)
```

### Design

**Viewer** (`task.py`): `set_tree_mode(value)` writes the setting, updates
the presentation, and fires a per-instance Publisher event via
`view_settings_changed_event_type()` (defined in `base.py`). The event
carries no data — receivers read current state from the viewer/settings.

**Helper** (`_ViewSettingsSync` in `uicommand.py`): Sets the
initial enabled state via `command.enabled()`, then subscribes to
the viewer's settings event via `registerObserver`. On change, calls
`command.enabled()` → `toolbar.EnableTool()`.

**Commands**: `ViewExpandAll` and `ViewCollapseAll` each create a
`_ViewSettingsSync` in `append_to_toolbar` (these buttons are fully
signal-driven).

**Dropdown**: `TaskViewerTreeOrListChoice` subscribes to the same signal
and reads the current treemode value from settings on change.

### Key Files

| File | Role |
|------|------|
| `taskcoachlib/gui/viewer/task.py` | `set_tree_mode()`, fires Publisher event |
| `taskcoachlib/gui/viewer/base.py` | `view_settings_changed_event_type()` |
| `taskcoachlib/gui/uicommand/uicommand.py` | `_ViewSettingsSync`, `ViewExpandAll`, `ViewCollapseAll`, `TaskViewerTreeOrListChoice` |

---

## Scroll After Rebuild (Tree Views)

### Problem

After filter changes, search clears, or category toggles, the selected item scrolls off-screen in tree views. The user must press arrow keys to find it.

### Root Cause

HyperTreeList's `ScrollTo()` (upstream, in `hypertreelist.py`) calls `CalculatePositions()` when `_dirty` but never calls `AdjustMyScrollbars()`. During normal use (click, keyboard), scrollbars are already current. But after a freeze/thaw rebuild cycle (`RefreshAllItems` in `treectrl.py`), the scrollbar range is stale. `Scroll()` gets clamped to the old range and silently does nothing.

This is an upstream design limitation (same in wxPython 4.2.0 and current master), not a bug in our code. The bundled widget since To Do 67 (wxPython 4.3.1's) adjusts the scrollbars at the end of `CalculatePositions()`, so `ScrollTo()` on a dirty tree now gets the range right; the explicit adjustment below stays until checked on Windows (P138).

**Does NOT affect list views** — `VirtualListCtrl` uses native wx scrollbar management.

### Fix: Two Scroll Methods

Both methods live on the tree control subclass in `treectrl.py`. Both call `AdjustMyScrollbars()` before scrolling to fix the stale range.

**`scroll_to_selection()`** - Minimal scroll to make first selected item visible.
- Called from: `treectrl.py:RefreshAllItems()` - fires for ALL callers (init, file load, expand/collapse, sort, etc.)
- Reference: `treectrl.py:TreeListCtrl.scroll_to_selection`

**`scroll_to_selection_centered()`** - Centers viewport on first selected item.
- Called from: `base.py:on_presentation_changed()` - fires only on add/remove events (filter toggle, search, category filter)
- Overrides the position set by `scroll_to_selection()` in the same flow
- Reference: `treectrl.py:TreeListCtrl.scroll_to_selection_centered`

### Flow

**Filter toggle / search / category filter / add / delete** — fires add/remove events:
```
on_presentation_changed (base.py)
  -> refresh()
    -> widget.RefreshAllItems() (treectrl.py)
      -> Freeze -> DeleteAll -> Add -> Thaw -> restore selection
      -> scroll_to_selection()                 (ensure-visible)
  -> scroll_to_selection_centered()            (center on selected)
```

**Mode switch (list <-> tree)** - fires sort event, NOT add/remove:
```
viewer.set_tree_mode(value) (task.py)
  -> self.options.treemode = value          (persistence)
  -> presentation().set_tree_mode(value)
    -> Sorter.reset() -> fires sort_event_type (NOT add/remove)
      -> on_sort_order_changed (mixin.py) -> refresh()
        -> widget.RefreshAllItems()
          -> scroll_to_selection()           (ensure-visible, selection-gated)
  -> widget._schedule_scrollbar_adjustment() (recompute range, deferred on Windows)
  -> scroll_to_selection_centered()          (center on selected, selection-gated)
  -> patterns.Event(...).send()              (Publisher event)
    -> dropdown: set_choice(value)
    -> buttons: EnableTool(id, value)
```
Note: `Sorter.reset()` fires the Publisher event `sort_event_type()`, not add/remove
events, so `on_presentation_changed` does NOT fire. Because the rebuild's own recompute
(`scroll_to_selection`) is synchronous and gated on a non-empty selection, `set_tree_mode`
also calls `_schedule_scrollbar_adjustment()` to recompute the scrollbar range
unconditionally (deferred on Windows). The Publisher event syncs the toolbar dropdown and
expand/collapse buttons, see [PUBLISHER_OBSERVER.md - Case Study: Tree Mode Toggle](PUBLISHER_OBSERVER.md#case-study-tree-mode-toggle)
for the full signal flow.

### Scroll Behavior by User Action

All tree-based viewers (task tree, category tree, note tree) follow this table.
List-only viewers (effort, attachments) always use `ensureSelectionVisible` (native wx).

| User Action                     | Scroll Behavior | Path                                     |
|---------------------------------|-----------------|------------------------------------------|
| Toggle status filter            | Center          | `on_presentation_changed` -> centered    |
| Toggle category filter          | Center          | `on_presentation_changed` -> centered    |
| Clear/change search text        | Center          | `on_presentation_changed` -> centered    |
| Switch list <-> tree mode       | Center          | `set_tree_mode` -> `_schedule_scrollbar_adjustment` (range) + centered |
| Delete selected item            | Center          | `on_presentation_changed` -> centered    |
| Add new item                    | Center          | `on_presentation_changed` -> centered    |
| Window resize                   | Center          | `EVT_SIZE` -> `patterns.later.soon` -> centered |
| Sort change                     | Ensure-visible  | `refresh()` only, no `on_presentation_changed` |
| Expand all / Collapse all       | Ensure-visible  | `refresh()` only, no `on_presentation_changed` |
| Item edit (attribute change)    | No scroll       | `RefreshItems()`, not `RefreshAllItems`  |
| File load                       | Ensure-visible  | `onEndIO` → `refresh()` only             |
| Initial startup                 | Ensure-visible  | `__init__` → `refresh()` only            |

**Center** = `scroll_to_selection_centered()` - viewport centers on first selected item
**Ensure-visible** = `scroll_to_selection()` - minimal scroll, just makes item visible
**No scroll** = individual rows refreshed in place, no scroll change

### Auto-Scroll Toggle

Every behavior in the table above is gated by the global boolean setting
`view.autoscrollselection` (default `True`), toggled by the
`ToggleAutoScroll` UI command: a stay-pressed check button on the main
toolbar and the task viewer toolbar (icon
`oxygen_actions_align-vertical-center`) plus a check item in the View
menu.

When the setting is `False` ("stable" mode, the view never scrolls by
itself):

- `scroll_to_selection_centered()` returns early. This covers the
  presentation-change, tree/list mode switch, and window resize paths.
- `_do_full_rebuild()` saves `GetViewStart()` before the rebuild and
  restores it afterwards instead of calling `scroll_to_selection()`.
  The restore also cancels the implicit `EnsureVisible` that restoring
  the selection triggers in upstream `customtreectrl`.
- `VirtualListCtrl.ensureSelectionVisible()` returns early (list views).

User-initiated scrolling (mouse click, keyboard navigation) is not
affected. When the setting is turned back on, each viewer re-centers
its widget on the selection immediately
(`Viewer.on_auto_scroll_changed` in `viewer/base.py`). The toolbar
buttons stay in sync with each other and with the menu the same way
(`ToggleAutoScroll._on_setting_change`). Both use legacy Publisher
dispatch (`registerObserver` on event type `view.autoscrollselection`
with the settings object as source); see PUBLISHER_OBSERVER.md.

---

## Stale Item Positions After Rebuild

### Problem

With auto-scroll off, deleting a task sent the view back to the top even
though `_do_full_rebuild()` saves `GetViewStart()` and restores it.

### Root Cause

`AdjustMyScrollbars()` (upstream, in `hypertreelist.py`) derives the
scrollbar range from `self._anchor.GetSize(...)`, that is from the item
positions, but it never recalculates them. `ScrollTo()` does guard on
`self._dirty` and call `CalculatePositions()`; `AdjustMyScrollbars()`
has no such guard.

Both `CalculatePositions()` and `AdjustMyScrollbars()` also return early
while the window is frozen, only setting `_dirty`. A rebuild runs inside
Freeze/Thaw, so when the restore executes the positions are still dirty,
the computed range is stale, and the following `Scroll()` is clamped -
usually to 0, which reads as "the list jumped to the top".

### Fix

`HyperTreeList._recalculated_main_window()` calls `CalculatePositions()`
when `_dirty` and returns the main window. Used by the viewport restore
in `_do_full_rebuild()` and by `stable_viewport()`, both of which call
`AdjustMyScrollbars()` + `Scroll()` on a freshly rebuilt tree, and by
`selection_neighbours()`, which orders the selected rows by `GetY()`.

`CalculatePositions()` clears `_dirty` and adjusts the scrollbars
itself (the bundled wxPython 4.3.1 widget).

### Known Implicit Dependency

`scroll_to_selection_centered()` reads `item.GetY()` and
`GetLineHeight(item)` without recalculating first. It is correct today
only because something upstream in the same flow already recalculated:
selecting an item triggers `EnsureVisible()` -> `ScrollTo()` ->
`CalculatePositions()` in upstream `customtreectrl`. If that chain ever
stops firing before the centering call, centering will compute from
stale positions. Route it through `_recalculated_main_window()` if that
happens.

## Reordering Rows in Place

A new sort order moves rows and changes nothing they show: an edit
that moves its row (Mark completed with "sort by status first", a due
date while the list sorts by due date, a subject while it sorts by
subject), a click on a column header, the clock turning a task late.
The viewer's `refresh_order()` (from `on_sort_order_changed()`) asks
the tree to `reorder_items()`: when every row holding child rows holds
its object's children, the rows are sorted in place into the
presentation's order, kept as they are, so the selection stays; the
scroll is handled as after a rebuild (auto scroll on: to the
selection; off: the view stays), and the row under the pointer is
followed. Anything else (a row added or removed, moved to another
parent, a branch opened, a row without child rows whose expander no
longer fits its object, such as the undo of a move between two
parents shown collapsed or empty) falls back to `RefreshAllItems()`.
The rows
themselves are refreshed by the attribute changes that moved them
(`refresh_changed_items()`).

With 2,050 tasks, Mark completed rebuilt the whole list in 730 ms, the
window unresponsive; reordered in place, 53 ms (2026-10-06, P100). The
in-place refresh of every row, for a refresh that changes no order,
takes 364 to 406 ms.

## Windows: Scrollbar Adjustment on Content Changes

### Problem

On Windows, tree/list viewer scrollbars do not update when expanding/collapsing/adding/deleting tasks, or switching between tree and list views. Scrollbars only update on window resize. This does not occur on Linux/GTK or macOS.

### Root Cause

The scrollbar range is only ever recomputed by `AdjustMyScrollbars()`, and that recompute is gated. On the expand path it runs only through the upstream `RefreshSubtree()`, which returns early when the tree is marked dirty or frozen. `AdjustMyScrollbars()` itself becomes a no-op (it just sets the dirty flag) while frozen, and the dirty flag is cleared only by the upstream `OnInternalIdle()`. On a settled GTK tree the recompute fires synchronously, which is why Linux is unaffected. On Windows the recompute is missed when content changes while the tree is dirty or frozen, or before idle runs, and a synchronous `AdjustMyScrollbars()` does not reliably take effect until after the layout cycle. Deferring the call (see below) lets it run after that dirty/frozen state has cleared. This describes the tree widget before To Do 67: wxPython 4.3.1's, bundled since, adjusts the scrollbars in every `CalculatePositions()` (on expand, paint, `ScrollTo()` and idle), so the deferred call may no longer be needed; it stays until checked on Windows (P138).

### Fix: Deferred Scrollbar Adjustment

A new method `_schedule_scrollbar_adjustment()` on `TreeListCtrl` (`treectrl.py`) handles the platform difference:

- **Windows**: Uses `patterns.later.soon()` to defer scrollbar adjustment until after the event queue empties and the layout/idle cycle has cleared the dirty/frozen state
- **Other platforms**: Adjusts immediately (the deferral is harmless and ensures consistency)

Called from:
- `_expand_drop_target()`: after explicit expand on drag-drop
- `on_item_expanding()` — after lazy-loading children when item expands
- `TreeViewer.on_item_expanded()` / `on_item_collapsed()` — after individual expand/collapse events
- `TreeViewer.expand_all()` / `collapse_all()` — after bulk expand/collapse operations
- `_refresh_all_items_in_place()` — after in-place content refresh without tree rebuild
- `TaskViewer.set_tree_mode()` — after a tree<->list switch (see note below)

#### Why the tree<->list switch needs its own call

Switching mode rebuilds the widget through `_do_full_rebuild()`, whose only scrollbar recompute is `scroll_to_selection()` / `scroll_to_selection_centered()`. Both are **synchronous** and **gated on `if selections:`** (`treectrl.py`), so on Windows the range is not recomputed reliably (synchronous adjustment misses the post-layout cycle, and an empty selection skips it entirely). Unlike add/delete, the switch fires a sort event rather than an add/remove event, so `on_presentation_changed()` never runs and never supplies its own adjustment. `set_tree_mode()` therefore calls `_schedule_scrollbar_adjustment()` explicitly — the deferred, unconditional adjustment that already fixes the other cases. This was the one path that remained broken on Windows after the initial fix; confirmed fixed by Windows testing.

### Scroll Behavior (Updated Table)

All tree-based viewers now adjust scrollbars consistently on all platforms:

| User Action                     | Scroll Behavior | Windows | Other Platforms |
|---------------------------------|-----------------|---------|-----------------|
| Expand single item              | Ensure-visible  | Deferred via `patterns.later.soon` | Immediate |
| Collapse single item            | Ensure-visible  | Deferred via `patterns.later.soon` | Immediate |
| Expand all                      | Ensure-visible  | Deferred via `patterns.later.soon` | Immediate |
| Collapse all                    | Ensure-visible  | Deferred via `patterns.later.soon` | Immediate |
| Switch tree <-> list            | Center          | Deferred via `patterns.later.soon` | Immediate |

(Other scroll behaviors unchanged — see previous table above)

### Related Issues

See [Scroll After Rebuild (Tree Views)](#scroll-after-rebuild-tree-views) for scrollbar stale-range issues after freeze/thaw rebuild cycles.

---

## Row Hover Outline

A two-tone (fg/bg) hover outline on all list and tree view rows, following the
W3C WCAG C40 technique used by Chrome/Edge focus indicators. An inner line uses
`SYS_COLOUR_WINDOWTEXT` and an outer line uses `SYS_COLOUR_WINDOW`, guaranteeing
visibility on any background including selected, custom-colored, and unfocused
rows. Line thickness is configurable via **Preferences > Theme > Hoverover
Highlight** (default 1, 0 to disable). Read directly via
`settings.window.hoverlinewidth` at every use site — no cached attribute,
changes take effect immediately without restart.

Tooltips are controlled by `settings.view.descriptionpopups` (bool), read
directly on every mouse-move in `ToolTipMixin.__on_motion`. The expensive
`on_before_show_tooltip()` call (HitTest + full tooltip data extraction traversing
notes, categories, attachments, descriptions) runs 200ms after the last move
(a debounced call, [DEFERRED_CALLS.md](DEFERRED_CALLS.md)). Only the mouse position is stored on motion; data extraction runs
once after the cursor is still. On macOS the popup is a borderless
frame shown without activation and hidden while not in use, never
parked off-screen ([MACOS.md](MACOS.md#tooltip-windows)).

### Two-Tone Strategy (W3C WCAG C40)

The outline uses two contrasting 1px lines — inner `SYS_COLOUR_WINDOWTEXT` (fg)
and outer `SYS_COLOUR_WINDOW` (bg) — so at least one line is always visible
regardless of the row's background color (normal, selected, custom, focused or
unfocused). This is the same technique Chrome/Edge use for keyboard focus
indicators.

Reference: [W3C WCAG Technique C40 — Creating a two-color focus indicator to
ensure sufficient contrast](https://www.w3.org/WAI/WCAG21/Techniques/css/C40)

### Tree Views (HyperTreeList)

```
EVT_MOUSE_EVENTS on TreeListMainWindow
    │
    ├── OnMouse() fast-path (hypertreelist.py)
    │   └── event.Moving() and not dragging?
    │       ├── Same row (Y-bounds cache hit) → return (zero work)
    │       └── New row → HitTest → SetHoverItem(item)
    │           ├── _refresh_hover_row(prevItem)      ← padded invalidation
    │           │   └── settings.window.hoverlinewidth  ← direct read
    │           └── _refresh_hover_row(newItem)       ← padded invalidation
    │               └── settings.window.hoverlinewidth  ← direct read
    │
    └── event.Skip() → tooltip __on_motion fires (tooltip.py)
        └── settings.view.descriptionpopups        ← direct read
            └── start 200ms timer → on_before_show_tooltip
```

**State:** `TreeListMainWindow._hoverItem` — the currently hovered item, or `None`.

**Drawing:** In `PaintLevel()` in `hypertreelist.py`, after row lines and before
DC restore. Draws outer 1px bg rect (inflated by 1), then inner 1px fg rect.
Skipped for drag items.

**Cleanup:** `EVT_LEAVE_WINDOW` → `SetHoverItem(None)`.

**Rows moving under a pointer at rest** (a rebuild such as Expand all
or a sort, a parent expanded or collapsed, a scroll by the wheel or
the scrollbar, a key that scrolls such as End): no mouse event comes,
so `TreeListCtrl.follow_pointer()` (`treectrl.py`) hides the tooltip,
about the row that was there, and gives the outline to the row now
under the pointer, once after the change settles; not during a drag.
A rebuild deletes the rows, the hovered one included, so without it
the outline stayed on a gone row until the pointer left that row's
old place (P141 in
[MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#pre-existing-issues)).

**Ghosting prevention:** `_refresh_hover_row()` inflates the invalidation rect by
3px (1px inner + 1px outer + safety) so the full two-tone outline is erased on
repaint.

### List Views (VirtualListCtrl)

```
EVT_MOTION on VirtualListCtrl
    │
    ├── _on_hover_motion()
    │   └── HitTest → row != _hover_row?
    │       ├── settings.window.hoverlinewidth?   ← direct read
    │       │   ├── _refresh_hover_row(old)   ← padded invalidation
    │       │   └── _refresh_hover_row(new)   ← padded invalidation
    │       │   └── patterns.later.soon(_draw_hover_outline)
    │       │       └── settings.window.hoverlinewidth  ← direct read
    │
    └── event.Skip() → tooltip __on_motion fires (tooltip.py)
        └── settings.view.descriptionpopups        ← direct read
            └── start 200ms timer → on_before_show_tooltip
```

Rows moving under a pointer at rest follow the tree views' rule:
after a paint, when the row under the pointer is not the hovered one
(the wheel, the scrollbar, a key such as End), and after the list is
refilled (a sort, a filter), `VirtualListCtrl.follow_pointer()` hides
the tooltip and moves the outline to the row under the pointer. Before,
a scroll left the outline drawn by its old row number, on the column
header (P148 in
[MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#pre-existing-issues)).

Native `wx.ListCtrl` has no PaintItem hook, so the outline is drawn post-paint
via `wx.ClientDC` + `patterns.later.soon`. `EVT_PAINT` also triggers a deferred redraw
to survive native repaints.

**Cleanup:** `EVT_LEAVE_WINDOW` → reset `_hover_row`, padded refresh.

### Settings

Both hover and tooltip settings are read directly from the one settings
object ([SETTINGS.md](SETTINGS.md#usage)): no cached attributes, no getter
lambdas, no change subscriptions.

- `settings.window.hoverlinewidth` — integer, default 1. 0 disables hover,
  >0 enables the two-tone outline. User-facing: **Preferences > Theme >
  Hoverover Highlight**.
- `settings.view.descriptionpopups` — boolean, default True. Enables/disables
  tooltip popups. User-facing: **Preferences > Features > Hoverover popups**.

---

## Mouse-Move Handler Inventory (Tree Views)

Only two handlers fire on mouse motion. Both call `event.Skip()` so the chain is not broken.

| Handler | File | Purpose |
|---------|------|---------|
| `OnMouse` fast-path | `hypertreelist.py` | Row-bounds cache → HitTest only on row change → update `_hoverItem`, read `settings.window.hoverlinewidth` |
| `__on_motion` (ToolTipMixin) | `tooltip.py` | Read `settings.view.descriptionpopups`, store position, restart the 200ms debounced call |
| `__show_pending_tip` (ToolTipMixin) | `tooltip.py` | Call `on_before_show_tooltip()` → build tooltip |

**Hover fast-path:** `OnMouse` short-circuits for `event.Moving()` before the
full HitTest + button/drag/tooltip processing (~200 lines skipped). A Y-bounds
cache skips HitTest entirely when the mouse stays on the same row.

**Drag fast-path:** During drag, a row+column bounds cache skips HitTest when
the mouse stays on the same cell. Only `dragImage.Move()` runs per pixel.

**Tooltip:** `on_before_show_tooltip()` (which does HitTest + `getItemTooltipData()`
traversing notes, categories, attachments, descriptions) is deferred to the timer
callback. On every mouse move, only the position is stored and the timer restarted.
The expensive data extraction runs once after 200ms of stillness.

**Removed:** `_on_hover_motion` (was in `treectrl.py`) — performed a duplicate
HitTest on every pixel. Hover tracking is now integrated into `OnMouse` fast-path.

---

## Vampire CPU Usage

wx's default `EVT_UPDATE_UI` mechanism is a polling loop that silently
consumes CPU even when the application is minimized and the user is doing
nothing.

### The Problem

One always-running repeating timer keeps the wx event loop alive:

| Timer | File | Interval | Purpose |
|-------|------|----------|---------|
| Global scheduler | `scheduler.py` (`GlobalTimer`) | 1000ms | Fires `timer.second` for reminders, effort tracking; its Python tick also lets SIGINT/SIGTERM handlers run (Linux/Mac) |

Every timer tick generates an event. After each event, wx fires `EVT_IDLE`.
During idle, wx fires `EVT_UPDATE_UI` for **every visible toolbar button**
(~30 items across all viewer toolbars). Each one calls `enabled()` to check
whether the button should be greyed out.

```
GlobalTimer fires (every second)
  -> event queue briefly empty -> EVT_IDLE fires
  -> wx checks: interval elapsed since last UpdateUI? yes
  -> EVT_UPDATE_UI x ~30 visible toolbar buttons
  -> each calls enabled() to poll state
  -> repeat forever, even when minimized
```

This happens even when no state has changed, because UpdateUI is a **polling**
mechanism — it re-checks every button on every idle cycle regardless.

### What `enabled()` actually does

Each `onUpdateUI` call runs `event.Enable(bool(self.enabled(event)))`. For
simple commands like `FileOpen` this is a trivial `return True`. But ~15 of the
~30 toolbar buttons inherit `NeedsSelectionMixin`, which does real work:

```python
# mixin_uicommand.py — NeedsSelectionMixin
def enabled(self, event):
    return super().enabled(event) and self.viewer.curselection()

# base.py — Viewer.curselection()
def curselection(self):
    return self.widget.curselection()  # walks GetSelections() on the tree
```

So for NewSubItem and others still using mixin-based polling, every 200ms wx:

1. Calls `widget.curselection()` → iterates all selected tree items → maps
   each to a domain object via `GetItemPyData()`
2. Some also checked viewer type via `is_task`, `is_note`, etc. properties
   (previously `curselectionIsInstanceOf()` — now removed)

All to answer "should this button be greyed out?" — when nothing has changed.
This is pure waste. The correct approach would be event-driven: update button
states only when selection or data actually changes, not by continuous polling.

### Eliminating UpdateUI Polling (Done)

**Q1: Can we piggyback on the 1-second scheduler tick?** The global scheduler
timer already fires every second (`scheduler.py`, `GlobalTimer`). Instead of wx polling
`enabled()` via UpdateUI, we could update toolbar button states once per second
in the scheduler callback. This would consolidate the work into one place and
eliminate the UpdateUI overhead entirely.

**Q2: Can we make it event-driven instead?** Selection changes already fire
`EVT_TREE_SEL_CHANGED` → `onSelect()`. Data changes fire
`on_presentation_changed()`. Undo/redo state changes when commands execute. We
could call `UpdateWindowUI()` explicitly at these points and disable the
polling entirely via `wx.UpdateUIEvent.SetMode(wx.UPDATE_UI_PROCESS_SPECIFIED)`.
This way button states update immediately on real changes and never poll.

**Q3: Why are static buttons being polled?** Buttons like `FileOpen`, `Print`,
`TaskNew`, `ViewExpandAll`, `ViewCollapseAll` are **always enabled** — their
`enabled()` just returns `True`. Yet wx polls them every 200ms anyway. These
should either be excluded from UpdateUI entirely (don't bind `EVT_UPDATE_UI`
for them) or their `onUpdateUI` should be a no-op that skips `event.Enable()`.

**Q4: Why grey out buttons at all?** The simplest fix: keep all buttons always
enabled and make `do_command()` no-op when the action doesn't apply (no
selection, wrong item type, etc.). This eliminates the entire UpdateUI
mechanism — no polling, no `enabled()` calls, no `EVT_UPDATE_UI` bindings,
zero idle CPU. The greyed-out visual is a minor UX hint that doesn't justify
continuous CPU polling. Clicking "Delete" with nothing selected simply does
nothing. This is how many modern apps work (e.g. VS Code toolbar buttons
don't grey out). The `do_command()` methods already guard against invalid state
in many cases via `on_command_activate()` which checks `self.enabled(event)`.

**Recommended approach (Option A — simplest):** Make all buttons always enabled.
Remove all `EVT_UPDATE_UI` bindings from `bind()` in `base_uicommand.py`. Keep
the `enabled()` check inside `on_command_activate()` so commands still no-op
when they don't apply. Remove `SetUpdateInterval` since it's no longer needed.
This is the simplest change with the largest impact — eliminates the entire
UpdateUI polling loop in one stroke.

**Alternative approach (Option B — event-driven):** Combine Q2 and Q3. Remove
`EVT_UPDATE_UI` bindings from always-enabled buttons (Q3). For the rest, switch
to `UPDATE_UI_PROCESS_SPECIFIED` mode and explicitly trigger
`UpdateWindowUI()` on selection change, data change, and undo/redo (Q2). The
`SetUpdateInterval(200)` stays as a safety fallback. This preserves the
greyed-out visual feedback for context-sensitive buttons while eliminating the
continuous polling overhead.

### Button Inventory by Update Mechanism

**Signal-driven** (no `EVT_UPDATE_UI`, no polling):

| Command | Signal | What drives enable/disable |
|---------|--------|---------------------------|
| `EditCut` | selection | `_SelectionSync` → `command.enabled()` |
| `EditCopy` | selection | `_SelectionSync` → `command.enabled()` |
| `ClearSelection` | selection | `_SelectionSync` → `command.enabled()` |
| `Edit` | selection | `_SelectionSync` → `command.enabled()` |
| `Delete` | selection | `_SelectionSync` → `command.enabled()` |
| `Mail` | selection | `_SelectionSync` → `command.enabled()` |
| `ViewExpandAll` | view settings | `_ViewSettingsSync` → `command.enabled()` |
| `ViewCollapseAll` | view settings | `_ViewSettingsSync` → `command.enabled()` |
| `TaskMarkActive` | selection | `_SelectionSync` → `command.enabled()` |
| `TaskMarkInactive` | selection | `_SelectionSync` → `command.enabled()` |
| `TaskMarkCompleted` | selection | `_SelectionSync` → `command.enabled()` |
| `EffortStart` | selection | `_SelectionSync` → `command.enabled()` |
| `EffortStartForEffort` | selection | `_SelectionSync` → `command.enabled()` |
| `EffortNew` | selection | `_SelectionSync` → `command.enabled()` |
| `EditPasteAsSubItem` | selection | menu-open → `command.enabled()` |
| `ResetFilter` | filter change | `Filter.filter_change_event_type()` → `command.enabled()` |
| `ViewerHideTasks` | filter change | `Filter.filter_change_event_type()` → `command.checked()` |
| `SelectAll` | selection | menu-open → `command.enabled()` |
| `ToggleCategory` | selection | menu-open → `command.enabled()` + `checked()` |
| `FileSave` | dirty state | `taskfile.dirty`/`taskfile.clean` events → `command.enabled()` |
| `ViewerHideCompositeTasks` | tree mode | menu-open → `command.enabled()` + `checked()` |
| `EditTrackedTasks` | tracking | menu-open → `command.enabled()` |
| `EditUndo` | history | `commandhistory.changed` Publisher event → `command.enabled()` |
| `EditRedo` | history | `commandhistory.changed` Publisher event → `command.enabled()` |

**Custom `enabled()`**:

| Command | What `enabled()` checks |
|---------|-------------------------|
| `EditPaste` | `TextCtrl.CanPaste()` or clipboard |
| `RenameViewer` | `active_viewer()` |
| `ActivateViewer` | `viewer_count() > 1` |
| `HideCurrentColumn` | `is_hideable_column()` of the column the menu was opened on |
| `EffortStartForTask` | task not completed/tracked |
| `EffortStartButton` | any task not completed |
| `DialogCommand` | dialog is closed |
| `Anonymize` | `iocontroller.filename()` |

### Additional idle handlers that fire on every cycle

| Handler | File | Cost |
|---------|------|------|
| `on_idle` | `taskbaricon.py:155` | Compares tooltip text + icon strings |
| `_on_idle` | `windowdimensionstracker.py:469` | Checks ready flag (cheap early return) |

### The Fix: No Update Events in Idle Time

First `SetUpdateInterval(200)` throttled the polling, then the toolbar
buttons moved to signals. Measured 2026-10-01, idle, with nothing left
to answer them, about 37 update events a second still went out: wx's
idle pass over every window (about 10), and AGW's `AuiToolBar` sending
one per tool in every idle cycle, on its own (about 27).

Now `wx.UpdateUIEvent.SetUpdateInterval(-1)` in `application.py:OnInit`
turns wx's idle updates off (the documented switch), and
`_Toolbar.DoIdleUpdate()` (`gui/toolbar.py`) skips AGW's loop: none in
idle time. Menus are not idle-driven: wx asks their items when a menu
opens, before a popup menu shows and before a shortcut acts
([MENUS.md](MENUS.md)).

### Why only toolbar items, not menu items?

wx only fires `EVT_UPDATE_UI` for **currently visible** UI elements. Toolbar
buttons are always visible, so they get polled continuously. Menu items only
receive UpdateUI **when the menu is opened**. This is why the log shows only
toolbar button names (TaskNew, Edit, Delete, EffortStart, etc.) and not the
full set of 48+ UICommand subclasses.

Duplicate entries (ResetFilter x2, EditToolBarPerspective x3, EffortStop x2)
appear because those buttons exist on **multiple viewer toolbars** — each
viewer panel has its own toolbar with its own bindings.

### Debug logging points (removed — documented for reference)

The following `log_step()` probes were inserted to diagnose the CPU usage and
then removed. Re-add any of them to trace a specific path:

| Probe | File:line | Prefix | What it traces |
|-------|-----------|--------|----------------|
| OnMouse same-row | `hypertreelist.py:OnMouse` fast-path | `OnMouse` | Mouse motion within same row (should be majority) |
| OnMouse new-row | `hypertreelist.py:OnMouse` fast-path | `OnMouse` | Mouse crossing to a new row (triggers HitTest) |
| OnMouse fallthrough | `hypertreelist.py:OnMouse` after fast-path | `OnMouse` | Non-motion events (clicks, drag) entering full handler |
| Tooltip motion | `tooltip.py:__on_motion` | `TOOLTIP` | Debounced call restart on every mouse move |
| Menu item asked | `base_uicommand.py:on_menu_update_ui` | `UpdateUI` | Each menu item's enabled() when wx asks |
| Taskbar idle | `taskbaricon.py:on_idle` | `EVT_IDLE` | Tray icon tooltip/icon string comparison |
| Window dims idle | `windowdimensionstracker.py:_on_idle` | `EVT_IDLE` | Window position/size readiness check |
| Autosaver idle | `autosaver.py:on_idle` | `EVT_IDLE` | Dirty-file save during idle |

### All Repeating Timers

| Timer | File | Interval | Always? | Purpose |
|-------|------|----------|---------|---------|
| Global scheduler | `scheduler.py` (`GlobalTimer`) | 1000ms | Yes | Reminders, styles; its `timer.second` tick drives viewer, editor and tray refreshes |
| Notification center | `notifier_universal.py` (`_NotificationCenter`) | 1000ms | While notifications shown | Timeout-based dismissal |
| Notification anim | `notifier_universal.py` (`AnimatedShow`, `AnimatedMove`) | 100ms | During fade-in only (~1s) | Fade-in/move animation |
| Geometry trace | `meta/geometry_trace.py` | 10ms for a 2s burst, then 1000ms | Only while a call to it is added for a diagnosis | Logs window geometry ([DEVELOPMENT.md](DEVELOPMENT.md#diagnosing)) |

Only the global scheduler runs at all times. All
others are conditional and stop when their context ends.

---

## Divider Drags

AUI's `LIVE_RESIZE` lays the window out again at each mouse move while
a divider between views is dragged: 60 to 75 ms a layout with 2,050
tasks. GTK merges the moves that come while the app is busy, so the
drag keeps up with no throttle. A throttle in `frame.py` meant to
limit the layouts to about 30 a second never ran (bound after AUI's
own handler, and testing action 3, a caption click, where a drag is
1); measured working, it made no difference beyond the runs' own
spread. Removed 2026-10-06 (P245 in
[REFINEMENT_REFACTOR.md](REFINEMENT_REFACTOR.md#found-2026-10-05)).

---

## AUI Repaint Cascade on GTK3

### The Problem

`agw.aui.AuiManager` enters a repaint cascade on GTK3 after tree/list
rebuilds.  Without mitigation, this adds 880–1290ms of UI latency.

### Root Cause

**Mouse movement over the app during/after a rebuild drives the
cascade.**  Each mouse motion event triggers AuiManager processing
(hit testing, pane button hover via `RefreshButton` → `frame.Refresh()`
+ `frame.Update()`).  Each forced frame repaint draws AUI chrome
(borders, captions, sashes) over child widget areas via `OnRender`,
which triggers GTK3 GdkWindow damage propagation on child windows,
which re-invalidates the frame, creating a self-sustaining cycle.

The cascade is NOT non-deterministic — it is **determined by mouse
position and movement** relative to the app window.  Toolbar toggle
is fast (mouse stays on toolbar); menu toggle varies (depends on mouse
position after menu dismiss).

### Current Solution (2 layers)

**1. Synchronous rebuild** (`treectrl.py`):
`_do_full_rebuild()` is synchronous: Freeze, delete, rebuild, Thaw,
`Refresh(eraseBackground=False)`.  The `__refreshing` flag is set
during Freeze/Thaw to suppress selection events, then cleared
immediately after Thaw.  No paint suppression, no idle wait.

**2. EventFilter motion blocking** (`frame.py`):
`_RebuildInputFilter` is a `wx.EventFilter` that silently eats mouse
**motion** events (MOTION, ENTER_WINDOW, LEAVE_WINDOW) at the wx level.
Clicks, keyboard, and scroll events pass through normally so the app
stays responsive.  Only motion events are suppressed because they drive
the AUI cascade (OnMotion -> hover state change -> repaint -> repeat).
Motion while a window holds the mouse (`wx.Window.GetCapture()`) passes:
that is a drag (a column moved or resized), not hovering, and moving a
column rebuilds the tree, so a second drag would stall for a second.
Each `_do_full_rebuild` call increments a refcount via `acquire()` and
decrements via `release()`.  When the last widget completes, a
1-second deferred release timer starts to cover the post-rebuild
settling period.  If a new rebuild starts during the settling, the
timer is cancelled and the filter stays active.

### How the layers work together

```
RefreshAllItems()
    ├── snapshot comparison: tree unchanged? -> refresh in place, return
    ├── _input_filter.acquire()  (refcount++, filter active)
    ├── __refreshing = True  (selection events suppressed)
    ├── Freeze -> delete -> rebuild -> Thaw
    ├── __refreshing = False
    ├── restore selection, scroll
    ├── Refresh(eraseBackground=False)  (immediate paint)
    ├── _input_filter.release()  (refcount--, deferred release if 0)
    └── 1s later: filter deactivates (motion events resume)
```

The rebuild is synchronous - no blank screen, no idle wait.  The
motion filter prevents the AUI cascade that was the original problem.

**History:** v2.0.2.6-v2.0.2.8 used paint suppression (intercepting
OnPaint with empty PaintDC during `__refreshing`) and an idle wait
(2-3 EVT_IDLE cycles to clear `__refreshing`).  This caused the tree
to go blank for 50-200ms per rebuild.  Removed in v2.0.2.10 because
the motion-only input filter is sufficient to prevent the cascade.

### What was tried and abandoned

| # | Approach | Result |
|---|----------|--------|
| 1 | `Freeze` main frame during rebuild | `Thaw()` burst: 3→25 expose events |
| 2 | `wx.CallAfter` deferral | Cascade occurs before command runs |
| 3 | `Unbind`/`Bind` `OnPaint` with DC clipping | No impact — GDK damage is below DC layer |
| 4 | Instance-level `Repaint` override | Not reached (bound method capture) |
| 5 | Class-level `Repaint` debounce (50ms throttle) | Suppressed ~half, but AUI still cascades |
| 6 | `wx.WindowDisabler` | Grays out menu bar on GTK3 (calls `gtk_widget_set_sensitive`) |
| 7 | Always-on paint throttle (1 per 100ms + deferred `Refresh()`) | Ghosting and missing paints everywhere — suppressed paints with empty `PaintDC` leave stale content, deferred `Refresh()` doesn't reliably produce a clean repaint. A guard on repaint does not work because it creates a lot of ghosting/missing-paint problems |
| 8 | `RefreshAllItems` time-based throttle (skip if <100ms, schedule `CallLater(100, RefreshAllItems)`) | Deferred calls triggered full 80ms rebuilds when only a repaint was needed; cascade of deferred calls from multiple widgets |
| 9 | Remove `__refreshing` re-entry guard entirely | Empty lists on startup — legitimate refresh calls during 703ms idle wait were no longer blocked, but without `__refreshing` flag the paint debounce and selection suppression also stopped working |
| 10 | Paint throttle 1-per-100ms during `__refreshing` | Each cascade paint takes ~280ms (291 items), so paints are always >100ms apart — throttle never triggers. Cascade runs unimpeded. Only total suppression (zero paints during refresh) breaks the cycle |
| 11 | Per-widget EventFilter release (each `_on_refresh_idle` sets `active=False`) | First widget to finish clears the filter while other widgets still need it. Global singleton filter requires refcount + deferred release |
| 12 | `__refreshing` as re-entry guard for `RefreshAllItems` | Blocks legitimate refresh calls for 703ms during idle wait, causing empty lists on startup. Removed re-entry guard - `__refreshing` now only drives paint suppression and selection suppression |
| 13 | EventFilter eating ALL input (clicks, keyboard, scroll, motion) | Clicks and keyboard events lost during rebuild + 1s settling period makes the app feel unresponsive. Only motion events drive the AUI cascade; clicks and keyboard do not. Narrowed filter to motion events only |
| 14 | Paint suppression (empty PaintDC during `__refreshing`) + idle wait (2-3 EVT_IDLE cycles) | Tree goes blank for 50-200ms per rebuild because ALL paints are suppressed until idle completes. Multiple rebuilds (filter + sort + presentation) stack the blank time to seconds. The motion-only input filter is sufficient to prevent the AUI cascade without paint suppression |

### Resolved Questions

1. **"Non-deterministic" cascade** — Determined by mouse position.
   Mouse over list area = cascade; mouse on toolbar = fast.

2. **Instance Repaint override not reached** — `self.Bind()` captures
   bound method at bind time.  Class-level `Repaint` IS reached
   (`self.Repaint()` does runtime class lookup), but class-level
   `OnPaint` is NOT.

3. **DC clipping** — Does NOT prevent GTK3 damage.  GdkWindow damage
   propagation operates below the wx DC layer.

4. **wx.WindowDisabler** — Works at native GDK level (blocks all input)
   but calls `gtk_widget_set_sensitive(FALSE)` which grays out the
   menu bar.  Replaced by `wx.EventFilter` which operates at wx level
   without visual effects.

5. **AUI Repaint debounce** — Suppressed some repaints but the cascade
   still ran through paint events.  Replaced by total paint suppression
   on the tree widget's OnPaint which breaks the cascade at its source.

6. **Cascade is self-sustaining without mouse input** — Even with all
   mouse events eaten by the EventFilter, the cascade continues: AUI
   paint → GDK damage → child repaint → AUI repaint → repeat.  Each
   tree paint of 291 items takes ~280ms.  Mouse events make it worse
   but are not required.  Total paint suppression during `__refreshing`
   is the only effective fix.

7. **EventFilter cannot catch events during synchronous processing** —
   During a long paint handler (~280ms), the wx event loop doesn't run,
   so `FilterEvent` never fires.  Motion events queue in GTK and are
   only dispatched between paints.  With total paint suppression, the
   event loop runs freely and the filter catches all motion events.

### Open Questions

1. **Is the cascade specific to `agw.aui`?**  Would the cascade also
   occur with standard `wx.aui.AuiManager` (C++ implementation) or
   is it specific to the pure-Python `agw` version?

2. ~~**Full rebuild on every editor field change**~~: done. An edit
   that moves no row refreshes only its row (`refresh_changed_items()`;
   measured 2026-10-06); `RefreshAllItems()` refreshes the rows in
   place when the structure is unchanged (March 2026, 6f5fae795); a
   sort order change reorders the rows in place (2026-10-06,
   [Reordering Rows in Place](#reordering-rows-in-place)).

### Key Files

| File | Role |
|------|------|
| `taskcoachlib/widgets/treectrl.py` | `RefreshAllItems()`, snapshot comparison, synchronous rebuild |
| `taskcoachlib/widgets/frame.py` | `_RebuildInputFilter` (motion-only EventFilter with refcount + deferred release) |
| `taskcoachlib/gui/viewer/base.py` | `refresh()` - calls `RefreshAllItems` |
| `taskcoachlib/meta/debug.py` | `log_step()` - timestamped debug logging |

---


## Moving Columns

**Asked by designer 2026-10-05** (GitHub #311): "make it possible for
users to slide the columns left and right when one column is clicked
and it's dragged, there should be an indicating vertical line that
shows where the column will be dropped", first, between any two or
last. In every list and tree view, the editors' included; on
Windows the effort and attachment views, Windows' own list control
with no header window of wx's (`column_header()`), keep their order.

**What the user sees:** press a column's header and drag it sideways:
a vertical line across the header and the rows shows where it will
land, on the border nearest the pointer, from before the first column
to after the last. Released, the column moves there, its values,
width and sort indicator with it. Escape, or the mouse taken away,
cancels. A click without moving sorts, as before, but at the release
rather than the press. A press on a column border still resizes. The
order is kept for each view, and a hidden column shown again comes back
at its place in it. The tree's hierarchy (indentation, expand buttons)
is drawn in the subject column wherever it is moved, and the column
that takes the width left (the subject; an effort view's task) stays
that column.

**How:**

- The headers (the bundled tree's `TreeListHeaderWindow`, wx's generic
  list header) sort at the press and resize from a press within 3 px of
  a border. `_CtrlWithMovableColumnsMixin` (`widgets/itemctrl.py`)
  binds the header's left button and motion; Task Coach's handlers run
  before the header's own. A press on a label is held, without the
  header seeing it: moved past the drag threshold it drags; released
  where it was, the mixin sends the header's `EVT_LIST_COL_CLICK`.
  A press on a border goes on to the header. The list header is looked
  up each time, never kept ([DEVELOPMENT.md](DEVELOPMENT.md#design)).
- Positions: the columns' widths from the scrolled start (the tree's
  main window's `CalcUnscrolledPosition()`; for the list, which wx does
  not expose there, `GetScrollPos()` times wx's generic list's 15 px
  scroll step). The drop slot is how many columns' middles lie left of
  the pointer. The line is a 2 px window of the system's selection
  colour, Task Coach's own, destroyed at the drop.
- The move: the widget's `move_column()` reorders its list of all
  columns, which is the view's own list (`ViewerWithColumns._columns`),
  so hidden columns keep their place, and deletes and inserts the
  header (the tree moves each row's values with it,
  [BUNDLED_TREE_WIDGET.md](BUNDLED_TREE_WIDGET.md)). The view's
  `move_column()` then orders its shown columns, places the tree and
  fill columns by name (`fill_column_name()`), saves the order and
  refills the rows. The same placement runs after showing or hiding a
  column, where only the manual ordering column used to be handled.
- Saved: the option `columnorder` of each view's settings section, the
  names of all its columns in their order; `[]` is the view's own.
  `ordered_columns()` applies it when the view makes its columns; a
  column it does not name (new in a later release) follows the one
  before it in the view's order.

**Not done:** dragging past a view's edge does not scroll it: where the
columns are wider than the view, it is scrolled first. A view's own
order cannot be restored from the menus (no ruling asked).

**Tests:** `MovingColumnsInTreeTest` (`ViewerTest.py`),
`MovingColumnsInListTest` (`EffortViewerTest.py`), mouse events sent
to the header (`tests/unittests/headermouse.py`).

---

## In-Place Editing

**Ruled by designer 2026-10-02**: editing a cell in place is an
explicit, recent action on that cell; nothing from a disconnected
sequence of clicks or keys may open an edit box. The tree views (Tasks,
in tree and list mode, Categories, Notes) edit a cell in place; the
list views (Effort, Attachments) do not. Editable: the subject and
description, and in the Tasks view the dates, the reminder, progress,
budget, priority and fees.

Two options on Preferences > Features, both off by default
([SETTINGS.md](SETTINGS.md#in-place-editing-options)): "Edit cells in
place" turns it on; "Edit in place with a slow double click" adds the
slow double click. With the first off no edit box opens and Edit in
place is not on the right-click menu. An edit box then opens:

- **Right-click menu, Edit in place**: on the cell right-clicked,
  beside the subject's text too (the tree gives no column there). The
  item is greyed on a cell that cannot be edited.
- **F2**: on the cell just clicked or right-clicked, while the list
  keeps the focus. Any other key, a click elsewhere, a modifier click
  or the focus leaving the list (to another view, window or dialog)
  ends it: F2 then does nothing. A row reached with the arrow keys has
  no cell. F2 is the rename and edit-cell key of Windows and the Linux
  desktops; macOS uses Return, which here opens the editor dialog.
- **Slow double click**: a second click on the same cell's text, from
  the double-click time to 2 s after the first (`double_click_ms()`,
  `SLOW_DOUBLE_CLICK_MAX_MS`), with no click, key, wheel turn or focus
  change between them. The edit box opens the double-click time after
  the second click, unless a third click makes a double click, which
  opens the editor dialog (as Windows does: no other click within the
  double-click time before or after). With the system's 400 ms here:
  two clicks within 400 ms are a double click; 400 ms to 2 s apart, a
  slow double click, edited 400 ms later; more than 2 s apart, two
  clicks.

An edit box ends, keeping what was typed, once the focus has left it
and its parts (the date's fields, calendar and time choices included)
for anything else: a click in another view, Ctrl+PgDn, a dialog,
another application. The focus stays where it went; the list takes it
back when it went to another application, as at Escape and Enter.
Escape cancels, Enter keeps; a menu of the menu bar leaves the box
open, so Edit > Paste pastes into it (`KillFocusAcceptsEditsMixin` in
`inplace_editor.py`). Before (master the same), only the date box
ended so, and it took the focus back from the view clicked, leaving
the keyboard nowhere; the others stayed open, the typed text unsaved,
until the next click in their list (P154).

A right-click inside an edit box opens its text field's own menu (on
GTK Cut, Copy, Paste, Delete, Select All, Insert Emoji), and the box
stays open; in the date, time and budget fields, drawn by Task Coach,
it opens nothing. The list never sees it. Before (master the same),
the list's item menu opened, for the row below the one edited (the
list read the pointer in its outer frame's coordinates, the column
header's height lower), so Delete in it deleted that other task
(P157). It now reads the pointer in its rows' window.

The list is given the focus once the box is destroyed. While the box
exists, wx makes the list unfocusable in GTK (a window with a
focusable child passes the focus on to it), so the focus went to the
box and was lost with it: after Enter or Escape the row showed grey
and the keys did nothing until a click (P158, master the same).

Editing a cell leaves its row the only one selected, as a tree view's
cursor does in GTK. Every edit passes `TreeListCtrl.on_begin_edit()`,
which refuses the tree's own timer unless the clicks made a slow double
click; the timer waits the double-click time
([BUNDLED_TREE_WIDGET.md](BUNDLED_TREE_WIDGET.md#task-coachs-changes)).

Before (master the same): a click on the row clicked last, however long
ago, opened an edit box 250 ms later, also the click coming back into
the list from another view and the release of a drag (P124 in
[MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#pre-existing-issues)),
and F2 edited the subject of the first selected row. To Do 68 and 69 in
[MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#to-do).

The Tasks view in list mode shows a task's subject after its parents'
("Shopping and Errands -> Return library books"); the box editing it
holds the task's own subject, from the task (`Column.value()`), and the
row's text stays as it is. Before (master the same, since the original
Task Coach), the view put the task's own subject in the row when an
edit began and the full one back when it ended; an edit the list
refuses never ends, so after a click on a selected row or a double
click opening the editor, the row showed the subject without its
parents until the list was rebuilt.

## Text Too Wide for Its Column

**Ruled by designer 2026-10-06** ("the task list is usually very
dense and many columns, so adding ellipses adds noise and takes up
space ... Same thing for the categories list"). A value keeps its
column's alignment while it fits (dates and amounts right-aligned).
When it does not:

- Task and category lists, the dense views, often side by side in
  the main window: the value is drawn from the column's left edge and
  cut at its right edge, with no "...". The note list, the same
  widget, does the same.
- Effort and attachment lists (wx's own list): the value starts at the
  left and ends with "...", as wx draws it.

Research and the cases checked: To Do 10 in
[REFINEMENT_REFACTOR.md](REFINEMENT_REFACTOR.md#to-do).

## Key Files

| File | Purpose |
|------|---------|
| `taskcoachlib/gui/viewer/base.py` | Base viewer with `curselection()`, `onSelect()`, `onPresentationChanged()` |
| `taskcoachlib/gui/viewer/task.py` | `CalendarViewer.reconfig()` |
| `taskcoachlib/gui/status.py` | Status bar with 500ms debounce |
| `taskcoachlib/widgets/treectrl.py` | Tree widget: selection, scroll, hover, synchronous rebuild |
| `taskcoachlib/widgets/listctrl.py` | List widget with selection handling |
| `taskcoachlib/widgets/itemctrl.py` | Column mixins: hiding, sorting, moving by drag (`_CtrlWithMovableColumnsMixin`, `move_column()`) |
| `taskcoachlib/widgets/iconpicker.py` | Icon picker: virtual ListCtrl (`wx.LC_VIRTUAL`) for fast population |
| `taskcoachlib/widgets/tooltip.py` | Tooltip mixin with deferred data prep |
| `taskcoachlib/widgets/frame.py` | AUI frame, `_RebuildInputFilter` (EventFilter) |
| `taskcoachlib/patches/hypertreelist.py` | Patched upstream widget — hover outline, drag highlight |
| `taskcoachlib/patches/customtreectrl.py` | Its base, bundled with it ([BUNDLED_TREE_WIDGET.md](BUNDLED_TREE_WIDGET.md)) |

