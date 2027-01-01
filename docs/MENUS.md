# Menu Enable/Disable Architecture

## Table of Contents

1. [TODO](#todo)
2. [Design Principles](#design-principles)
3. [Architecture](#architecture)
4. [MenuItem Subclass](#menuitem-subclass)
5. [Menu State Update Flow](#menu-state-update-flow)
6. [The Same Window Once a Second](#the-same-window-once-a-second)
7. [Toolbar vs Menu Strategy](#toolbar-vs-menu-strategy)
8. [Migrated Commands](#migrated-commands)
9. [Keyboard Shortcuts](#keyboard-shortcuts)
10. [Key Files](#key-files)

---

## TODO

Nothing to do.

---

## Design Principles

> The menu item knows if it should be enabled, it relies on menu class
> level methods to modularize. The menu iterates through all items,
> telling them to set_enabled.

- **Separation of concern**: Each menu item's command owns its enabled
  state, check mark and label.
- **No polling**: Toolbar buttons follow signals. Menu items answer wx's
  `EVT_UPDATE_UI`, which wx sends only when a menu opens, before a popup
  menu shows and before an item's shortcut acts. Update events in idle
  time are off (`wx.UpdateUIEvent.SetUpdateInterval(-1)`), and the
  toolbar skips AGW's own idle loop over its tools
  (`_Toolbar.DoIdleUpdate()`).
- **Dependency injection**: Each `MenuItem` receives its `UICommand` at
  creation. The item only depends on the `enabled()` interface.
- **Menu as orchestrator**: The menu (`wx.Menu.UpdateUI()`) iterates its
  items and submenus and asks each command. It does not compute enabled
  state itself.
- **Command owns its check**: Each command's `enabled()` is the SSOT for
  that command's enabled state. It queries its own references (`self.viewer`,
  `self.iocontroller`, `self.task_list`, etc.) directly. No intermediary.

---

## Architecture

```
A menu opens, a popup menu shows, or an item's shortcut is pressed
    └── wx: menu.UpdateUI()
        └── EVT_UPDATE_UI for each item, submenus included
            └── UICommand.on_menu_update_ui(event)
                └── event.Enable(enabled()), Check(checked())
```

Every platform asks for an item's state just before its shortcut acts,
and wx turns that into the same update events: GTK's can-activate-accel
signal, Windows' `WM_INITMENUPOPUP` (sent for an accelerator as for a
menu opening), macOS's item validation. All three skip a disabled
item's shortcut, so without these answers an item disabled when its
menu last opened blocked its shortcut until the menu opened again
(P130 in [MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md)).

Commands get their ids from `IdProvider`, reused as menus are rebuilt;
the stock id a command is given is dropped, except on macOS for Quit,
About and Preferences (`wx.ID_EXIT`, `wx.ID_ABOUT`,
`wx.ID_PREFERENCES`): macOS finds them by these ids for its
application menu (`src/osx/menu_osx.cpp`). With a handed-out id its
own Quit takes Cmd+Q and ends the app without the quit sequence (no
"Save changes?", no settings saved), and About and Preferences are not
in that menu (#403). Cut, Copy and Paste keep handed-out ids: several
menus hold them, one command each.

---

## MenuItem Subclass

`MenuItem(wx.MenuItem)` in `base_uicommand.py` keeps the `UICommand` it
was created with (`UICommand.add_to_menu()`). `add_to_menu()` binds the
command's `on_menu_update_ui()` for the item's id, for menu items only,
never toolbar buttons; `remove_from_menu()` and `Menu.DestroyItem()`
unbind it.

---

## Menu State Update Flow

- **Main menus**: wx's frame sends the update events when a menu opens,
  and before an item's shortcut acts.
- **Popup menus**: `PopupMenu()` sends them before showing the menu.
  A command with a `visible()` method (Edit in place) is placed only
  then, by `Menu.show_visible_items()`, and left out while it says no;
  it is not asked while the menu is built, when what it reads (a view's
  list) may not exist yet.
- **Labels** change only while the menu is closed, when what they show
  changes (Publisher): Undo/Redo the history, recent files the list,
  Paste as subitem and New subitem the active viewer (the container's
  `viewer.status` event; a popup menu's are its viewer's from the
  start). Enabled and checked states, set as the menu opens, change no
  menu geometry ([PUBLISHER_OBSERVER.md](PUBLISHER_OBSERVER.md#gtk3-dynamic-menu-item-sizing)).
- **A global menu bar** (Unity-style) gets no menu-open events; with idle
  updates off its displayed states are not refreshed, as before, but
  shortcuts are still checked.

---

## The Same Window Once a Second

**Ruled by designer 2026-10-02:** a command opens the same window at
most once a second. The same window: the same kind of command, on the
same items, made with the same parameters (Edit on one task, New task
for one calendar slot, Preferences). Why: a held key, or presses
queued while the system is busy, opened one window per press,
hundreds under heavy load, which loads the system further; once a
second leaves the user time to see what happens and react. Checked in
the app: Enter held 2 s while the application was busy opened 14
editors of one task, now one or two (one a second while the queued
presses are handled); three double-clicks within a second on a task,
in the list or the calendar, open one editor.

Not held back, as ruled:
- another item's window: five tasks opened quickly open five editors,
  two calendar slots two new tasks;
- commands that open no window: a held key repeats them (a + button);
- the keys themselves: a held key's characters still reach the window
  that opened;
- the same task's editor asked for again a second or more later: a
  second editor opens, as before.

Every command passes `UICommand.on_command_activate()`: menus,
shortcuts, toolbar buttons, a list's Enter, Space or double-click, and
the calendar and timeline views' edits. A command whose run left a new
top-level window is held back for a second after it, keyed by
`same_window_key()`: the command's class, a viewer command's selected
items (their ids) and a command's own parameters (`TaskNew`'s dates,
`TaskNewFromTemplate`'s file). Not the command object: the calendar
and timeline views make a new `Edit` for each edit. A modal dialog is
closed by the time its command returns, so it is not counted; while
open it takes the keys. Windows opened outside a command open once per
action that cannot repeat: a reminder's "open the task", the effort
editor's task button, a dropped attachment. The first press held back
is logged (`[COMMAND]`, [LOGGING_GUIDE.md](LOGGING_GUIDE.md)). To Do
72 in [MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#to-do).

---

## Toolbar vs Menu Strategy

| Concern     | Toolbar buttons              | Menu items                    |
|-------------|------------------------------|-------------------------------|
| **Trigger** | Publisher signals (per-instance) | wx's `EVT_UPDATE_UI`: menu open, popup, shortcut |
| **Pattern** | `_ViewSettingsSync`, `_SelectionSync`, `_StatusSync`, `_TrackingSync` | `UICommand.on_menu_update_ui()` |
| **Polling** | None: signal-driven          | None: asked on demand         |
| **Update**  | `toolbar.EnableTool(id, bool)` | `event.Enable()`, `Check()`, `SetText()` |

Toolbar buttons use Publisher/Observer signals because they're always
visible and must update immediately on state change. Menu items need to
be correct when visible and when their shortcut acts, which is when wx
asks.

Toolbar **dropdowns** (`ToolbarChoiceCommandMixin`) also use
`view_settings_changed_event_type()`. On signal, they read current
state from the viewer (`viewer.aggregation`, `viewer.order_by`, etc.)
and call `set_choice()`. Their `do_choice()` calls the viewer entry
point (e.g., `viewer.set_aggregation()`).

See [LIST_MANAGEMENT.md](LIST_MANAGEMENT.md) for toolbar signal details
(Selection-Driven Button Enable/Disable, Tree Mode Button Enable/Disable).

---

## Migrated Commands

### ViewExpandAll / ViewCollapseAll

- No `EVT_UPDATE_UI` polling
- `enabled()`: command determines its own state (tree mode required)
- Toolbar: signal-driven via `_ViewSettingsSync`
- Menu: `EVT_UPDATE_UI` (menu open, before its shortcut)

### EditCut / EditCopy / ClearSelection / Edit / Delete / Mail

- No `EVT_UPDATE_UI` polling
- `enabled()`: command determines its own state (selection required)
- Toolbar: signal-driven via `_SelectionSync`
- Menu: `EVT_UPDATE_UI` (menu open, before its shortcut)

### TaskMarkActive / TaskMarkInactive / TaskMarkCompleted

- No `EVT_UPDATE_UI` polling
- `enabled()`: command determines its own state (selection + task state)
- Toolbar: signal-driven via `_StatusSync`: `_SelectionSync` plus each task's computed status, so the buttons match the selected task as its status changes, the selection unchanged. Many changes at once ask once, after the event (`patterns.later.soon()`)
- Menu: `EVT_UPDATE_UI` (menu open, before its shortcut)

### EffortStart / EffortStartForEffort / EffortStop (Stop selected)

- No `EVT_UPDATE_UI` polling
- `enabled()`: command determines its own state (selection + type + trackability; Stop selected: a tracked effort among the selected rows)
- Toolbar: signal-driven via `_TrackingSync`: `_SelectionSync` plus each effort's tracking change, so the buttons match the selected task as its tracking starts and stops, the selection unchanged (**ruled by designer 2026-11-27**, "yes, do B"). With the selection alone, 2.0.3.11's Start stayed lit after a start and greyed after a stop until another row was selected.
- Menu: `EVT_UPDATE_UI` (menu open, before its shortcut)

### EffortStopAll (Stop all, or Resume)

- No `EVT_UPDATE_UI` polling for its label
- `enabled()`: an effort tracked, or tasks to resume
- Toolbar and label: signal-driven via its `EffortListTracker`: `update_ui()` sets the button's state and icon and the menu lines' labels
- Menu: `EVT_UPDATE_UI` (menu open, before its shortcut) for enabled

### EffortNew

- No `EVT_UPDATE_UI` polling
- `enabled()`: task list non-empty; in task viewer also requires selection
- Toolbar: signal-driven via `_SelectionSync` (guarded — no viewer in tray menu)
- Menu: `EVT_UPDATE_UI` (menu open, before its shortcut)

### EditPasteAsSubItem

- No `EVT_UPDATE_UI` polling
- `enabled()`: selection + clipboard non-empty + type compatibility
- Menu-only (no toolbar): `EVT_UPDATE_UI` (menu open, before its shortcut)
- Label: "Paste as subtask/subnote/subcategory" by the active viewer, set when it becomes active (`_KindLabelMixin`)

### ResetFilter

- No `EVT_UPDATE_UI` polling
- `enabled()`: command determines its own state (`viewer.has_filter()`)
- Toolbar: signal-driven via `Filter.filter_change_event_type()` (fires on any filter change)
- Menu: `EVT_UPDATE_UI` (menu open, before its shortcut)

### SelectAll

- No `EVT_UPDATE_UI` polling
- `enabled()`: always True
- Menu-only (no toolbar): `EVT_UPDATE_UI` (menu open, before its shortcut)

### ToggleCategory

- No `EVT_UPDATE_UI` polling
- `enabled()`: selection + categorizable type + mutual exclusive ancestor check
- `checked()`: whether all selected items have this category
- Menu-only (no toolbar): `EVT_UPDATE_UI` (menu open, before its shortcut)

### FileSave

- No `EVT_UPDATE_UI` polling
- `enabled()`: `iocontroller.need_save()`
- Toolbar: signal-driven via the `taskfile.dirty` / `taskfile.clean` events
- Menu: `EVT_UPDATE_UI` (menu open, before its shortcut)

### ViewerHideTasks (task status filter buttons)

- No `EVT_UPDATE_UI` polling
- `enabled()`: always True (filter buttons are always enabled)
- `checked()`: via `BooleanSettingsCommand.checked()` → `viewer.is_hiding_task_status()`
- Toolbar: signal-driven via `Filter.filter_change_event_type()` → `ToggleTool(checked())`
- Menu: `EVT_UPDATE_UI` (menu open, before its shortcut)

### ViewerHideCompositeTasks

- No `EVT_UPDATE_UI` polling
- `enabled()`: `not viewer.is_tree_viewer()` (list mode only)
- `checked()`: via `BooleanSettingsCommand.checked()`
- Menu-only (no toolbar): `EVT_UPDATE_UI` (menu open, before its shortcut)

### ToggleAutoScroll (auto-scroll to selection)

- No `EVT_UPDATE_UI` polling
- Global boolean setting `view.autoscrollselection` via `UICheckCommand`
- Toolbar: stay-pressed check button on the main toolbar and the task
  viewer toolbar; all instances sync via Publisher dispatch
  (`register_observer`, event type `view.autoscrollselection`) ->
  `ToggleTool(checked())`
- Menu: View menu check item, `EVT_UPDATE_UI` on open
- See LIST_MANAGEMENT.md "Auto-Scroll Toggle" for what the setting gates

### EditTrackedTasks

- No `EVT_UPDATE_UI` polling
- `enabled()`: `any(task_list.tasks_being_tracked())`
- Menu-only (no toolbar): `EVT_UPDATE_UI` (menu open, before its shortcut)

### EditUndo / EditRedo

- No `EVT_UPDATE_UI` polling
- `enabled()`: true in a text field (it takes the key for its own undo), else the CommandHistory; the toolbar button follows the CommandHistory alone
- Label: "Undo *add task*", "Redo *delete*", set at the `commandhistory.changed` event
- Toolbar: signal-driven via the `commandhistory.changed` Publisher event
- Menu: `EVT_UPDATE_UI` (menu open, before its shortcut)

### TaskPriorityParentMenu (parent menu item with submenu)

- `enabled()`: `viewer.has_selection and viewer.is_task`
- `do_command()`: no-op (clicking opens the submenu, not a command action)
- `add_to_menu()` called with `sub_menu=TaskPriorityMenu(...)` — creates a
  `MenuItem` that is both a submenu header and a command-backed item
- Its `EVT_UPDATE_UI` answer serves it like any other menu item; no
  special submenu handling needed
- This is the pattern for parent menu items that need enable/disable:
  create a UICommand with `enabled()` and pass the submenu via
  `add_to_menu(menu, window, sub_menu=...)`. The command owns the text,
  icon, and enabled logic. The menu just calls `add_to_menu()`.

### EffortViewerAggregationChoice / EffortViewerAggregationOption

- Toolbar dropdown (`EffortViewerAggregationChoice`): signal-driven via
  `view_settings_changed_event_type()`, reads `viewer.aggregation`
- Menu radio (`EffortViewerAggregationOption`): `is_setting_checked()` reads
  `viewer.aggregation`, `do_command()` calls `viewer.set_aggregation()`
- Entry point: `EffortViewer.set_aggregation()` — writes settings, refreshes,
  fires signal

### SquareTaskViewerOrderChoice / SquareTaskViewerOrderByOption

- Toolbar dropdown (`SquareTaskViewerOrderChoice`): signal-driven via
  `view_settings_changed_event_type()`, reads `viewer.order_by`
- Menu radio (`SquareTaskViewerOrderByOption`): `is_setting_checked()` reads
  `viewer.order_by`, `do_command()` calls `viewer.set_order_by()`
- Entry point: `SquareTaskViewer.set_order_by()` — writes settings, applies
  change, fires signal

---

## Keyboard Shortcuts

Two kinds, reaching keys in opposite order on GTK:

- **Menu shortcuts** (after `\t` in a command's menu text): the
  focused control gets the key first, the menu only what it leaves.
- **Accelerator tables** (`SetAcceleratorTable()`): wxGTK checks the
  tables of the focused window and its parents before the window
  gets the key, so a table takes its keys from every child.

A viewer's plain keys (Return, numpad Enter, Ctrl+X/C/V, Ctrl+Del)
are therefore on its list widget, not the viewer, whose toolbar holds
the search box (`Viewer.create_toolbar_ui_commands()`). The main
window's table only adds numpad Enter to the menu's Enter shortcuts
that have a modifier (`UICommand.accelerators()`).

macOS gives the menu every key typed in a field wx draws itself (the
editors' Subject and Description, Scintilla) before the field (wxOSX
`src/osx/cocoa/window.mm`, `keyEvent()`): Return there would run
Edit... while a list has a selection, instead of starting a line. So
on macOS a menu item carries no shortcut without a modifier
(`platform_menu_text()`): Edit... shows no Return, Edit in place no
F2; the lists take both themselves (Return above, F2 in the tree's key
handler), and New task is Cmd+N there. Windows tries the menu bar's
shortcuts before a single-line field too: P255 in
[REFINEMENT_REFACTOR.md](REFINEMENT_REFACTOR.md#found-2026-10-19).

In a text field (`wx.TextCtrl`, `wx.SearchCtrl` or the editors'
Scintilla fields, `_TEXT_FIELDS` in `uicommand.py`) Undo, Redo, Cut,
Copy, Paste, Delete and Select All act on its text, from the keyboard,
the menu or an editor's Ctrl+Z and Ctrl+Y. Undo takes back the typing
only, never text the program set:

| Field | Undo from | Note |
|-------|-----------|-------|
| Scintilla (editor fields) | Scintilla, every platform | history emptied when the program sets the text |
| `wx.TextCtrl`, `wx.SearchCtrl` on Windows | the native control | `EM_UNDO`, one level |
| the same on GTK; single-line ones on macOS | Task Coach (`workarounds/textundo.py`) | wxWidgets 3.2.8 leaves `Undo()` unimplemented there; GTK 3's entries have none |

`textundo` records each field's text before every key
(`EVT_CHAR_HOOK` on the app, which comes before accelerator tables
and the field), takes Ctrl+Z, Ctrl+Y and Ctrl+Shift+Z, and starts a
field's history over when the program sets its text (`SetValue`,
`ChangeValue`, `Clear`). Typing on, and deleting on, join one step;
password and read-only fields are left alone. It reads and sets the
text through the wx class's own `GetValue()` and `SetValue()`: an
amount field's (`NumericCtrl`) give the amount.

Undo and Redo are enabled whenever a text field has focus (it takes the
key for its own history) or the task history has a step.

Copy also takes the text selected in an HTML page
(`widgets.HtmlWindow`: About, Help, License, the Markdown preview) and
is enabled while one has the focus. macOS gives Cmd+C to the main menu
with those windows in front too, and Copy took the selected tasks, not
the text. The pages copy at the key's press themselves, and all but
the preview have Copy on a right-click.

### Pages: Ctrl+PgDn and Ctrl+PgUp

**Ruled by designer 2026-10-02** (P122 in
[MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#pre-existing-issues)):
the keys go to the next and previous page of the window the focus is
in, whatever control has it, so a list no longer takes them as Page
Down and Page Up and a text field no longer swallows them:

- the main window and its floating views: the next or previous view,
  in the order the views were opened, docked, tabbed and floating; a
  floating one is brought to the front with the focus.
- a dialog with tabs (the editors, Preferences): the next or previous
  tab, wrapping round, as Ctrl+Tab does.

`gui/pagekeys.py` takes them with `EVT_CHAR_HOOK` on the app, before
the focused control; the View menu's "Activate next/previous viewer"
items still show the keys. F6
and Shift+F6 (the Windows and GTK pane keys) were not added: not asked
for.

A click with either button anywhere in a view makes it the active
view (`Viewer._bind_activation_events()`): a list takes the focus on
a click, the calendars, timeline, square map and statistics take none
and are made active by the click itself.

---

## Key Files

| File | Role |
|------|------|
| `taskcoachlib/gui/uicommand/base_uicommand.py` | `MenuItem` subclass, `UICommand` base with `add_to_menu()` |
| `taskcoachlib/gui/uicommand/uicommand.py` | Concrete commands with `enabled()` overrides |
| `taskcoachlib/gui/uicommand/mixin_uicommand.py` | `PopupButtonMixin` (toolbar popup menu behavior) |
| `taskcoachlib/gui/menu.py` | `Menu.DestroyItem()` unbinds an item's handlers |
| `taskcoachlib/gui/pagekeys.py` | Ctrl+PgDn and Ctrl+PgUp turn the page of the window in use |
| `taskcoachlib/gui/viewer/base.py` | `has_selection` property, `is_tree_viewer()`, selection signals |
| `taskcoachlib/gui/toolbar.py` | `_Toolbar.DoIdleUpdate()` skips AGW's idle loop |
| `taskcoachlib/application/application.py` | `SetUpdateInterval(-1)`: no update events in idle time |
