# Task Coach TODO

General to-dos: work that concerns several features or the whole code
base.

## How To-dos Are Recorded

**Ruled by designer 2026-11-10:**

- A feature's to-dos are in its own doc, in its TODO section; this
  list holds only the general ones. A refactor keeps its own To Do
  list in its record ([DEVELOPMENT.md](DEVELOPMENT.md#documentation)).
- A doc that has a TODO section keeps it, near the top (after its
  index or table of contents), so the to-dos stay grouped by feature.
  When its last item goes, the section stays, with "Nothing to do." A
  doc without one gets one with its first to-do.
- A done item is crossed out and cut to a stub that links where its
  outcome is recorded. Once it has shipped in several releases, the
  stub goes: git keeps the history.

## Table of Contents

Start here: [What Is Open](#what-is-open), every open item by group.

1. [Monkeypatches and Workarounds](#1-monkeypatches-and-workarounds)
2. [Dead and Stale Code](#2-dead-and-stale-code)
3. [Hygiene Pass](#3-hygiene-pass)
4. [Unfinished Refactors](#4-unfinished-refactors)
5. [Other Cleanup Candidates](#5-other-cleanup-candidates)

---

## What Is Open

Every open item of the documents, grouped by what it touches; the
detail stays where each is recorded: P181 and up in
[REFINEMENT_REFACTOR.md](REFINEMENT_REFACTOR.md#pre-existing-issues),
the P numbers below in
[MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#pre-existing-issues),
"5.27" is item 27 of [section 5](#5-other-cleanup-candidates).

**Ruled by designer 2026-12-30:** the work goes to the code and
features people use every day (groups A and B). The graphical views
(group E) are not worked on, but for purely technical fixes: "very few
people use them".

Reviewed 2026-12-30, each against the code of that day. *Run*: seen
happening that day. *Read*: the code still does it. *Not checked*: it
needs a system or a measurement not at hand. Size: S, M or L.

### A. Features Used Every Day

| Item | What happens | Size | Checked |
|---|---|---|---|
| **Files, saving, backups** | | | |
| P187 | Backups can be read by other users of the computer, even of a task file that cannot | S | Run |
| P250 | Logging out while "Save changes?" is open loses the changes | S | Read |
| P197 | Every save compresses a whole backup while the window waits | M | Read |
| P282 | Duration presets set in a release before 2.0.1.46 are replaced by the default ones; their units differ, for a ruling | S | Run |
| **Tasks and efforts** | | | |
| P203 | A task repeating from its completion moves its due date, not its planned start. Postponed 2026-10-05 | M | Run |
| P204 | A subtask can wait for its own parent, so neither can be done. Postponed 2026-10-05 | M | Run |
| P170 | A template date understood in part ("tomorrow at 15:00") gives another time. Deferred 2026-10-06 | S | Run |
| P109 | New effort's shortcut in an editor differs from the menu's in some languages; the due date's quick offsets of 1.x are gone | S, M | Read |
| **Categories** | | | |
| P238 | Check all in the task editor also ticks choices that exclude each other. Parked 2026-10-05 | S | Run |
| P239 | Exclusive subcategories inside exclusive subcategories filter too much. Parked 2026-10-05 | M | Read |
| **Windows, editors, menus** | | | |
| P283 | Some starts log a wxWidgets error as the window opens; the app goes on | S | Run |
| P278 | The first start ever can put the main window half off the screen (3 of 8 starts) | M | Run |
| P281 | Escape with a date's drop-down open closes the whole editor | S | Run |
| 5.27 | The grey headings of View > Mode never show | S | Read |
| P251 | Tab into a Subject or Description box does not select its text | S | Read |
| P101 | Links in text fields are always blue, hard to read on dark themes ([SPELLCHECKING.md](SPELLCHECKING.md)) | S | Read |
| [MARKDOWN.md](MARKDOWN.md#to-do) 1 | The preview loses the scroll position | S | Read |
| **Lists and speed** | | | |
| P274 | A click in a long list keeps the app busy for about 2 s | M | Not checked |
| P207 | Effort rows and "selected only" exports search the whole list for each row | M | Read |
| P208, P209 | Undo was never measured with many efforts, and no test file has any | S | Read |
| P100 | An outline around the selected rows ([LIST_MANAGEMENT.md](LIST_MANAGEMENT.md#todo)) | S | Read |
| P236 | The categories pane stays blank at some starts | ? | Not seen in 8 starts |
| **Export, mail, help, tray** | | | |
| P193 | The iCalendar export joins the lines of a description and does not escape its commas | S | Run |
| P190 | A subject starting with `=` runs as a formula when a CSV export is opened in a spreadsheet | S | Read |
| P228 | Help > Frequently asked questions opens the old project's page; needs an address | S | Read |
| To Do 14 | Mail attachments: open the mail program's search ([REFINEMENT_REFACTOR.md](REFINEMENT_REFACTOR.md#to-do)). Later | M | Not checked |
| To Do 9, 24 | Black tray icons on LXDE; a tray of our own. Parked ([SYSTEM_TRAY.md](SYSTEM_TRAY.md#todo)) | L | Not checked |

### B. Security

| Item | What happens | Size | Checked |
|---|---|---|---|
| P181 | An attachment in a task file received from someone else opens without a question, programs too | M | Read |
| P182 | Windows: showing such an attachment can send the user's password hash to a server the file names | S | Read |
| P185 | The templates list is a pickle: whoever can write the data folder can run code | S | Read |
| P192 | A crafted template in the oldest format can use up the memory; no code runs | S | Run |
| P191 | The builds take actions and downloads without fixing their version or checking them | S | Read |

P187 and P190 in group A belong here too.

### C. Builds and Packages

| Item | What happens | Size | Checked |
|---|---|---|---|
| P212 | The Fedora and Debian packages are built in a way both are giving up | S | Read |
| P210, P211 | A release is public before its packages are built; no checksums | S, M | Read |
| P85, P219 | No test runs on GitHub, and the test run refuses any other platform | M | Read |
| P84, 5.8 | The local build scripts and the packages' files differ from the workflows | S | Read |
| P280, 5.14 | The packages' software-centre entry has an old format | S | Read |
| P159 | The AppImage has no tray icon where AppIndicator is needed | M | Read |
| P215 | GitHub's last Intel Mac ends in August 2027 | S | Read |
| P217, P218, P226 | `setup.py`'s requirements, no update proposals for actions, a developer tool shipped | S | Read |
| 5.2, 5.4, 5.11 to 5.13, 5.17, 5.20, 5.21 | Versions, setup scripts, licence and copyright texts that differ | S | Read |

### D. Windows and macOS Only

Not testable here; read in the code 2026-12-30 unless marked.

| System | Items |
|---|---|
| Windows | P255 (search box loses keys), P262 (date editor closes), P263 (Outlook drop), P264 (line ends), P265 (wx's errors as dialogs), P266 (dates before 1753), P267 (saving while a file is held), P268 (taskbar pin), P271 (no focus highlight), P125 (scale not logged), P138 (scrollbars; not checked), [DPI](WINDOW_GEOMETRY.md#planned-refactoring) |
| macOS | P256 (a file opened from the Finder), P258 (black text in Dark Mode), P259 (pop-ups take the keyboard), P260 (Cmd+W closes the file), P261 (minor drawing; not checked), P176 (no spelling check), P270 (no log for a user without a terminal) |
| Both | P269 (no start-up check in the builds), [MARKDOWN.md](MARKDOWN.md#to-do) 2 |
| Norwegian | P57 (British or C dates). Deferred 2026-10-06 |

### E. Graphical Views: Not Worked On

Calendar, Hierarchical calendar, Timeline, Square map and Task
statistics, **ruled by designer 2026-12-30** (above). Kept for the
record:

- P227: these views have few tests; keep or retire.
- P257: on macOS the Timeline and Square map show a change only after
  a resize.
- P146 and D10, To Do 1, [TASK_STATISTICS.md](TASK_STATISTICS.md#to-do):
  the statistics pie redraws all the time.
- P207, in part: the Timeline and Square map search the whole list.
- 5.31: the Timeline places some tasks differently at each start.
- D13, D14: the `squaremap` library; a log line of the Calendar.

### F. Upkeep: No Effect on Users

| Item | What | Size |
|---|---|---|
| [PERSISTENCE_XML.md](PERSISTENCE_XML.md#to-do-retire-the-old-forms) | Retire what is written for older releases; review January to April 2027 | M |
| P98 | Date and time controls and presets ([DATETIME_CONTROLS.md](DATETIME_CONTROLS.md#todo), [DATETIME_PRESETS.md](DATETIME_PRESETS.md#todo)) | L |
| P220, P221, P224, P225 | Thin tests, black in the checks, very long functions, broad `except` | S to L |
| P63, 2.11 | The translation test's template; about 385 unused messages. Translations deferred 2026-10-06 | M |
| P253, 5.7 | Generated icon tables differ from their sources; regenerating changes labels users see | S |
| P229 | Old `[syncml]` and `[iphone]` settings are kept, an iPhone password among them; for a ruling | S |
| P104, P106, P279, 5.25, 2.2, 2.6, 2.9 | Reviews and checks of single functions | S |
| 5.5, 5.19 | `taskcoach.pyw`, used by nothing; issue numbers in the documents | S |

### G. Deferred by a Ruling

The D list of
[REFINEMENT_REFACTOR.md](REFINEMENT_REFACTOR.md#low-priority-deferred)
(P47, P50 and P135 are D5, D6 and D12),
[styles for attachments](APPEARANCE_STYLES.md#todo),
[monochrome icons](ICON_LIBRARY.md#todo) and
["Attachments (All)"](EXPORTS.md#open-problems).

---

## 1. Monkeypatches and Workarounds

**Status:** Review periodically to determine if still needed

The list of bundled, copied and runtime-patched third-party code is
[THIRD_PARTY_CODE.md](THIRD_PARTY_CODE.md); review it every 6 to 12
months and whenever a dependency's version changes.

## 2. Dead and Stale Code

**Asked by designer 2026-12-19:** no technical debt is carried
forward. Code nothing can reach is removed; what needs a decision is
listed here for review.

**How it is found:** vulture 2.16 (run with `uvx`, nothing installed)
on the app, its tests and tools, bundled and patched libraries left
out:

```
uvx vulture --min-confidence 60 \
    --exclude "taskcoachlib/thirdparty,taskcoachlib/patches,*/icons_parsed.py" \
    taskcoachlib tests tools taskcoach.py setup.py
```

Of its 314 candidates most are reached by name, not by reference:
wx's and the libraries' virtual methods (`OnInit`, `OnDrop`,
`OnGetItemImage`, `CalcMin`, `OnPrintPage`, ...), the sort keys'
`<key>SortFunction` and `<key>SortEventTypes` and the viewers'
`render<Column>()`, built from strings, the options' `*Option()`
methods found by their suffix, the editors' `_<field>Sync` and other
references kept to keep an object alive (`__auto_saver`, the Wayland
`_protocol`), and unittest's test classes. A candidate is dead only
when no other line names it, strings and libraries included, and it
overrides nothing.

Removed 2026-12-19, in 2.0.3.13: ~~the viewer commands' `__eq__`~~,
left unreachable inside `_item_key()` (`gui/uicommand/uicommand.py`)
since 2.0.3.0 and the same as the base's identity test;
~~`Viewer.hasOrderingColumn()`~~, uncalled since 2.0.3.1;
~~`FontPickerCtrl.GetSelectedBgColour()`~~; ~~the search filter's
unread `__regularExpression`~~; ~~the search box's four option
setters~~ ([REFINEMENT_REFACTOR.md](REFINEMENT_REFACTOR.md#found-2026-12-19)
P276).

Removed 2026-12-24: ~~`persistence/sessiontempfile.py`~~, whose last
caller went on 2026-10-07; ~~the editors' `plural_title`~~, unread;
~~`_MSURL`~~ (`help/__init__.py`); ~~`depends_on_effort_feature`~~, a
list only an always-true condition read, in the task viewers' columns
and sort commands; ~~the `force_update` parameter~~ of two
`curselection()`, passed by no caller; ~~`CalendarPrintout`'s unread
`_settings`~~; ~~`PowerStateMixinBase.OnQuit()`~~, empty since its
overrides went, with its two calls; ~~three names imported twice~~
(`command/__init__.py`) and ~~an unused `import wx`~~
(`synthetic_icon_generator.py`). In the tests and tools: ~~fixture
attributes no test read~~ (`effort2period1b`, `due_tomorrow`,
`due_yesterday`, `one_hour_effort`, `twodaysago`, `domain_objects`,
`session_monitor`), ~~a keyword nothing reads~~ (`raiseDialog`) and
~~22 unused imports~~. Found while renaming: ~~the calendar viewers'
`get_printout()`~~, as printing asks the viewer's widget for its
printout (`gui/printer.py`), never the viewer.

To review:

1. ~~`CalendarPrintout`'s `_settings`~~: removed 2026-12-24.
2. `tools/icon_theme_processor.py`: `usage_error()`, `get_file_info()`,
   `add_file_hash()`, `validate_icon_data()`, `scan_directory()`,
   `find_all_on_disk()`, `find_icon_files_in_context()`,
   `convert_svg_to_png()` and `print_available()` are called by no
   tool (`icon_import_theme.py` and `generate_icons_parsed_py.py`
   import the module), nor are the `ThemeCatalog` class and `Theme`'s
   `context_map()`, `strip_dir_base()`, `match_dir()` and
   `generate_id()`. The file is kept as an unmodified copy from
   icon-distillery ([ICON_LIBRARY.md](ICON_LIBRARY.md)): pruning it
   makes it a modified one.
3. ~~Tests: fixture attributes no test reads~~: removed 2026-12-24.
   Kept: `effort_per_week` in `test_effort_aggregator.py`, the only
   reference to a second aggregator (observers are held weakly).
   ~~`XMLWriterTest.test_do_not_write_unknown_modification_date_time()`
   passes whatever the writer does~~: fixed 2026-12-30.
4. ~~The FIXME, XXX and TODO notes of the original code~~: done
   2026-12-30, comments only. The obsolete ones are gone, the
   answered ones say the answer, and three are still open: P279
   ([REFINEMENT_REFACTOR.md](REFINEMENT_REFACTOR.md#found-2026-12-30))
   and P109's two
   ([MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#pre-existing-issues)).
   The macOS ones (the mail body, the notifications' focus) were
   listed already (D8, P259).
5. ~~`TcSquareMap.FontForLabels()`'s placeholder link~~: removed
   2026-12-30.
6. `WxApp.OnExceptionInMainLoop()` (`application/application.py`),
   the third guard of [CRASH_GUARD.md](CRASH_GUARD.md): wxPython
   4.2.3 does not offer the hook (`dir(wx.App)` has no such name) and
   no Python line calls it, so it never runs there; the builds on
   wxPython 4.3 are not checked. To remove with its doc text, or to
   replace with something that runs.
7. ~~`AppIndicatorTaskBarIcon.__popupmenu` (`gui/taskbaricon.py`)~~:
   nothing to do, written and never read as the only reference that
   keeps the tray's menu alive.
8. ~~Code only the tests use~~: ruled 2026-12-30 (P65 in
   [MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#pre-existing-issues)).
   `CompositeList` and `Viewer.update_selection()` are gone. Kept, as
   test helpers and plain lookups: `Settings.has_option()`,
   `Collection.get_object_by_id()`, `Task.due_soon()`,
   `Task.set_efforts()`, `LastDayOfCurrentMonth()`, `TWO_HOURS`,
   `ONE_YEAR`, `Menu.invoke_menu_item()` and `open_menu()`,
   `ReminderController.shutdown()`, the scheduler's `shutdown()` and
   `_process_task()`, the refresher's `is_clock_started()` and
   `currently_tracked_items()`, `disable_notifications()`, the command
   history's `get_history()` and `get_future()`,
   `Singleton.delete_instance()`, `TaskFile.is_locked()`,
   `_get_column_header()`, `edit_cell_in_place()`.
9. Guards Python 3 cannot trigger (inferred, not shown by a test):
   `ViewerContainer.__del__()`, `render.exception()`'s
   `except UnicodeEncodeError`, `launcher.pyw`'s check for Python 3.8.
   ~~`max(0, column)` in `widgets/listctrl.py`, whose own
   `HitTest()` starts at 0, and the absolute paths in `Icon.path()`,
   which no theme has~~: removed 2026-12-30.
10. ~~Handlers that do nothing: `CSVImportWizard.on_page_changed()`,
    `BalloonTipManager.on_balloon_tip_closed()`,
    `_CalendarComboPopup.OnDismiss()`~~: removed 2026-12-30.
11. Translations no source line uses any more: about 385 messages in
    each catalog (SyncML, iPhone, iPad, ...), an upper bound.

Not listed: the unused names of tuple unpacking (`dummy_flags`,
`unused_key`), which say what they skip.

## 3. Hygiene Pass

**Asked by designer 2026-12-24:** one branch of mechanical work that
changes no behaviour: finish the PEP 8 migration, remove dead code,
and list what else needs cleaning and where the unfinished refactors
stand. The most mechanical work comes first.

Each step is a commit, followed by the static checks, the full suite
and an app check ([DEVELOPMENT.md](DEVELOPMENT.md#code-style)). The
suite before the work, on 2.0.3.13: 156 files, 302,860 tests, all
passed; after it, on the pass's last commit: 157 files, 302,866 tests
(the six new ones test `snake_case()`), all passed, and a scripted
tour of the app gave the same exports and undo steps as 2.0.3.13.

1. ~~Names held by nothing but their spelling~~: done 2026-12-24,
   1,248 names
   ([PEP8_MIGRATION.md](PEP8_MIGRATION.md#renaming-by-spelling)).
2. ~~Names whose snake_case spelling is already in use elsewhere~~:
   done 2026-12-24, 162 names no scope holds with their twin and 45
   resolved by hand.
3. ~~Names built from strings, each family with its builder, and
   names held by strings~~: done 2026-12-24, 346 names: the 101 that
   only strings inside the code hold, then the event type getters and
   the owner methods, the sort functions, the render methods, the task
   fields the settings and files name, and what the code's own tables
   and formats build. The stored names stay as written; the code
   converts them (`snake_case()`,
   [PEP8_MIGRATION.md](PEP8_MIGRATION.md#finishing-the-migration)).
   With them 49 names a library only shares a spelling with, 31 of
   the code's own written in wx's style, and the last 16 the checker
   reported (`__owned_type__`, `filename_sha()`, three constructor
   keywords).
4. ~~The names kept~~: wx's, the libraries' and the date module's are
   the keep-list pep8-naming runs with on each pull request,
   2026-12-24 ([PEP8_MIGRATION.md](PEP8_MIGRATION.md#the-keep-list)).
5. ~~Classes, exceptions and modules~~ (PEP 8 step 4): the classes,
   the two exceptions, the command package's six modules, and the
   test modules (158 files, nine folders), 2026-12-24.
6. ~~Formatting and the other flake8 findings~~
   ([PEP8_MIGRATION.md](PEP8_MIGRATION.md#other-findings)): black
   leaves every own file unchanged but the one kept as an unmodified
   copy, and the small findings are fixed, 2026-12-24. Lines over 79,
   and comments and docstrings over 72: wrapped 2026-12-30, in the app,
   the tools and the tests. Left whole: web addresses, a name longer
   than the line, the licence's text, and texts whose own line breaks
   the translations hold (`help/__init__.py`, `preferences.py`).
7. ~~Dead code~~: what no line reaches is removed, 2026-12-24; what
   needs a decision is the review list of
   [section 2](#2-dead-and-stale-code).
8. ~~Docs citing renamed names~~ (PEP 8 step 5): 28 documents,
   about 300 citations, 2026-12-24. The records of earlier work keep
   the names of their time.
9. ~~Where the unfinished refactors stand, and what else needs
   cleaning~~: sections [4](#4-unfinished-refactors) and
   [5](#5-other-cleanup-candidates), 2026-12-24, lists for the
   designer with no change made.
10. ~~Python 2 leftovers that mean the same in Python 3~~ (P69),
    **ruled by designer 2026-12-24**: the encoding lines, `object` as
    a base, `super(Class, self)` and the `list()` wrappers that do
    nothing ([section 4](#4-unfinished-refactors), item 8).
11. ~~Lint and coverage markers of tools nothing runs~~ (P71),
    **ruled by designer 2026-12-24** ([section
    4](#4-unfinished-refactors), item 9).

The pass makes version 2.0.4.0
([DEVELOPMENT.md](DEVELOPMENT.md#versions)).

## 4. Unfinished Refactors

**Asked by designer 2026-12-24:** where each stands. Read from the
records and the code of 2.0.3.13, not from running anything.

Begun and not finished:

1. ~~PEP 8 names~~
   ([PEP8_MIGRATION.md](PEP8_MIGRATION.md#finishing-the-migration)):
   done 2026-12-24. The date module's constructors and the methods
   saved templates name, and the own names in wx's style that share
   their spelling with a library call in the same code, are kept for
   now, **ruled by designer 2026-12-30**. The last four of the code's
   own were renamed the same day.
2. ~~UI commands in place of the old menu and toolbar values~~ (P103
   in
   [MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#pre-existing-issues)):
   done 2026-12-24, 68 values and their converter
   ([TOOLBAR.md](TOOLBAR.md#architecture)).
3. **Task file format, expand then contract**
   ([PERSISTENCE_XML.md](PERSISTENCE_XML.md) TODO 4, D9): what is
   written for older releases (`persistence/xml/legacy.py`) is in
   place since 2.0.3.0; retiring it, five steps, is not begun, its
   review set for January to April 2027.
4. **The refinement refactor's own list**
   ([REFINEMENT_REFACTOR.md](REFINEMENT_REFACTOR.md#to-do)): 26 of 33
   To Do items are crossed out. With work left: 1 (the statistics view
   in own code, postponed), 6 (19 P items of the scheduler refactor to
   rule), 9 (black tray icon backgrounds on LXDE), 13 (base and
   effective fields, postponed), 14 (mail attachments, later), 20
   (P203 and P204, postponed), 24 (a tray of our own on Linux,
   parked).
5. ~~A signal library for the Publisher~~: struck, **ruled by designer
   2026-12-30**; the messaging is complete, the Publisher stays
   ([PUBLISHER_OBSERVER.md](PUBLISHER_OBSERVER.md#todo)).
6. **Date and time controls**
   ([DATETIME_CONTROLS.md](DATETIME_CONTROLS.md) TODO 8 and 9,
   [DATETIME_PRESETS.md](DATETIME_PRESETS.md) TODO 1 and 4, P98): the
   popup out of `MaskedFieldsCtrl`, one "N/A" paint layer, the presets
   through one interface: not begun.
7. **Window geometry**
   ([WINDOW_GEOMETRY.md](WINDOW_GEOMETRY.md), "Planned Refactoring",
   P106): part of the trials are in the code; left are Windows DPI,
   two points "Not Yet Examined" and five rows of a "Testing in
   Progress" table dated 2026-09-27.
8. ~~Python 2 style in bulk~~ (P69,
   [MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#pre-existing-issues)):
   done 2026-12-24 for what means the same in Python 3, the last two
   docstrings 2026-12-30.
9. ~~Lint markers of tools nothing runs~~ (P71): removed 2026-12-24,
   `.pylintrc`, 764 pylint comments and 79 coverage comments in 174
   files.
10. **The Python 3 migration's documents**
    ([PYTHON3_MIGRATION_INDEX.md](PYTHON3_MIGRATION_INDEX.md), P104):
    the code is migrated; the documents, now marked as records, keep
    three open "Areas for Investigation", one a translation plan of
    six steps not begun. Keep or strike.

Finished, though their records are long: the one settings object
([SETTINGS.md](SETTINGS.md)), the task status as one source of truth
([TASK_STATUS.md](TASK_STATUS.md)), the attribute pattern's fields,
the legacy icons, the deferred calls through `patterns.later`, the
end of update-UI polling, the master scheduler. Postponed by a
ruling, with nothing in the code: base and effective fields, the
statistics view's redraw, a tray of our own, the Flatpak portal and
Flathub, the Wayland dock and float menu, the translations.

Records that contradicted each other or the code: corrected
2026-12-24, with the other statements found untrue in 16 documents
read against the code (P112).

## 5. Other Cleanup Candidates

**Asked by designer 2026-12-24:** what else needs cleaning. Found by
reading the tracked files of 2.0.3.13. What is not crossed out here
and in sections 2 and 4 is parked, **ruled by designer 2026-12-30**:
for now only what is sure to have no bad effect on users or the code.

Stale or broken:

1. ~~The run-from-source guide
   ([DEBIAN_BOOKWORM_SETUP.md](DEBIAN_BOOKWORM_SETUP.md))~~: corrected
   2026-12-24.
2. Versions no build rewrites: the Flatpak metainfo's latest release
   (2.0.2.18), the Flathub manifest's tag and its placeholder commit,
   the RPM spec's changelog (2.0.1.22). `debian/changelog` (2.0.0.80)
   is rewritten by CI only, so a local `dpkg-buildpackage` builds
   2.0.0.80.
3. ~~Comments naming what is gone~~, in the build files, the icon
   modules and `debian/patches/series`: corrected 2026-12-30. Kept:
   the disabled 32-bit entry of `build-windows.yml`, which says what
   it needs to be used again.
4. ~~`setup.sh` stops below Python 3.11 though it covers Ubuntu 22.04
   (3.10)~~ (takes 3.10 since 2026-12-30), and runs only the Arch and Fedora scripts, not "the
   distribution's" as the docs say. `setup_arch.sh`'s AUR branch
   cannot run. One check of `test_taskcoach.sh` cannot fail
   (`|| true`).
5. `taskcoach.pyw`: used by no build; only the check for errors names
   it (22).
6. ~~`.gitignore` keeps rules for what nothing writes any more and
   lacks some folders~~: corrected 2026-12-30; `*.delta` stays for the
   files 1.x left.
7. The generated icon tables differ from their sources: 301 of 741
   labels in nuvola, two labels and six hint lists in taskcoach
   (P253). Regenerating changes labels the icon picker shows.
8. The local build scripts (`scripts/build-deb.sh`,
   `scripts/build-appimage.sh`) have drifted from the workflows
   (P84); `PKGBUILD` and the spec keep lines of 1.6.1 and of a `main`
   branch.
9. ~~`docs/scripts/datetime_controls_demo.py` passed keywords the
   controls no longer take~~ (`hourChoices=`): renamed 2026-12-24; the
   script starts again, as does `font_picker_demo.py`.
10. ~~`ViewerContainerTest` prints 39 lines of wx assertion errors
    when its process ends~~: fixed 2026-12-30, it closes its window as
    the main window does.

Inconsistent between files:

11. Where a release's version is set: `meta/data.py`, `VERSION` and
    [DEVELOPMENT.md](DEVELOPMENT.md#versions) each give another list,
    none with the Flatpak metainfo.
12. Copyright years (2004-2016 in 189 module headers, 2004-2026 in
    `COPYRIGHT.txt`), the authors (`setup.py` against `meta/data.py`,
    `debian/copyright`), six spellings of the licence.
13. The setup scripts, `debian/control` and the docs on the packages
    to install; none installs PyGObject, four no AppIndicator library.
14. Dependency floors by build (chardet, dateutil, wxPython), the
    desktop entries and four AppStream texts (P77, P280).
15. ~~Files with Windows line ends, and files marked executable that
    are not scripts~~: six and 58, corrected 2026-12-30.
    28 scripts are not marked; they are run through `python3`.

Worth a look:

16. ~~Images nothing references~~: `test-screenshots/` and 25 of
    `website.in/screenshots/` deleted 2026-12-30, **ruled by
    designer**; `icon-ideas/` stays, the originals of icons the app
    ships and the rejected drafts, which show what was tried (P76).
17. Shipped data only the tools read: each theme's `icons.json`,
    `contexts.json` and `index.theme` (738 KB).
18. ~~Characters outside ASCII in comments and docstrings~~
    ([DEVELOPMENT.md](DEVELOPMENT.md#code-style)): replaced 2026-12-30,
    but for people's names and an example of a Japanese date.
19. Issue numbers in text against the ruling of 2026-10-25: ~~14 in
    the code, 21 in the tests~~ (gone 2026-12-30), about 150 lines of
    the docs.
20. The Windows installer: a publisher name with an accent saved as
    ASCII, and a minimum of Windows 7 with a Python that needs 10.
21. No file with the GPL's text is tracked; `COPYRIGHT.txt` stands
    in for it in three packages.
22. ~~Python files CI's checks do not name: `launcher.pyw`,
    `taskcoach.pyw`, `templates.in/make.py`, `docs/scripts/`~~: in the
    check for errors since 2026-12-30.

Seen while checking the hygiene pass in the app, 2026-12-24; each is
in 2.0.3.13 too (the same lines, read there); fixed since: 23, 24 and
28 to 30.

23. ~~Closing a viewer while one of its balloon tips shows logs a
    `TypeError`, and the tip stays on screen~~: fixed 2026-12-30,
    `Viewer.detach()` closes the tips on the viewer.
24. ~~The hierarchical calendar's header and effort per week join the
    date's year to the ISO week (`render.week_number()`): the first
    days of January 2027 read `2027-53`~~: the ISO year since
    2026-12-30, `2026-53`.
25. `Application._stop_all_timers()` looks for the bundled libraries'
    private timers by `"_" + class name + "_timer"`; a mangled name
    has two underscores there, so only the plain names (`_timer`,
    `_sizeTimer`, ...) can match.
26. ~~`tools/generate_icons_parsed_py.py --help` regenerates every
    theme's table, and `tools/check_editors.py --help` opens its
    editors~~: both print their help since 2026-12-30.
27. The greyed headings at the top of View > Mode ("Show tasks as",
    "Effort aggregation", "Lay out tasks by") never show:
    `DisabledLabel.add_to_menu()` (`gui/uicommand/uicommand.py`) makes
    its `wx.MenuItem` without an id, and the default, `ID_SEPARATOR`,
    makes it a separator. An id shows them; users then see a new line
    in the menu.
28. ~~With the Task statistics view active, a menu entry that needs a
    selection cannot tell whether it is enabled: the pie (`PieCtrl`) has
    no `curselection()`~~: fixed 2026-12-30, the view answers that
    nothing is selected.
29. ~~A task's own date is lost when its check box is cleared and
    ticked again in the editor~~: fixed 2026-12-30, **ruled by
    designer** ("please fix"). A regression of 2.0.1.59 (2026-02-01),
    which gave the control its suggested date and wrote it over the
    task's own too; 2.0.1.58 and 2.0.1.37, the last with the control
    of 1.x, give the task's date back (run side by side). No report of
    it on GitHub or SourceForge.
30. ~~The old icon name `remote_icon` is converted to
    `nuvola_devices_remote`, which no theme has, and the next save
    writes the wrong name~~: both names are converted to
    `nuvola_apps_remote` since 2026-12-30.
31. The timeline draws some tasks at another height from one start to
    the next, with the same task file and settings. Cause not looked
    for.
