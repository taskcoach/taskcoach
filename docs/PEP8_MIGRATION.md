# PEP 8 Migration Guidance

Key guidance for the PEP 8 migration, and its record. Read this before
"fixing" style warnings, especially CamelCase names.

Standing development standards (style, verification, docs, commits) live in
[DEVELOPMENT.md](DEVELOPMENT.md); this document keeps the migration-specific
details.

## Formatter and line length

- Formatter: **black, line-length 79** (configured in `pyproject.toml`,
  `[tool.black]`). black output is always PEP 8 compliant; it is a stricter,
  opinionated subset (double quotes, a fixed wrapping style, trailing commas).
  Running black is the standard way to fix whitespace and wrapping.
- PEP 8 line length: **79 for code, 72 for comments and docstrings**. black
  wraps code; wrap comments and docstrings by hand.
- Run black on the touched files, whole, in place. Check with
  `black --check <files>` without `-q`, which hides the files it would
  change; never on standard input, which ignores `pyproject.toml` and
  checks at 88.
- A file keeps its line endings: an edit made with Python reads and
  writes it with `newline=""`, or its CRLF endings become LF.

## Changed lines

What a change writes or rewrites follows PEP 8, whatever the code
around it does ([DEVELOPMENT.md](DEVELOPMENT.md#code-style)):

- flake8 on the changed files (`--select=E,W,F,N --max-line-length=79
  --max-doc-length=72`); every finding on an added line is fixed.
- flake8 sees a method's `def` line only: a camelCase method whose
  body was rewritten is found by walking the diff's added lines with
  `ast` to their enclosing functions. It is renamed, with its
  camelCase siblings in the same module or class, when the rename is
  by reference and contained; string-built families and names many
  classes share wait for step 3 of
  [Finishing the Migration](#finishing-the-migration).
- Then `tools/check_renames.py`, the full suite and an app check.

## Naming: snake_case, with a wx exception

Default: `snake_case` for functions, methods, variables, and arguments;
CapWords for classes, with an `Error` suffix on exceptions; snake_case for
modules.

**Keep CamelCase (do not rename) when the name comes from wx:**

- Methods that **override** wx methods (`Destroy`, `Bind`, `Unbind`,
  `ProcessEvent`, `UpdateWindowUI`, `RemoveIcon`, any `wx.adv.TaskBarIcon`
  override). Renaming an override breaks it: wx then calls the parent version.
  This is correctness, not style.
- Methods or attributes that **duck-type a wx interface** so callers can treat
  the object as a wx widget (e.g. `AppIndicatorTaskBarIcon` mirroring
  `wx.adv.TaskBarIcon`). Renaming breaks those callers.

PEP 8 explicitly allows this: "mixedCase is allowed only in contexts where
that's already the prevailing style ... to retain backwards compatibility."
So flake8 `N802/N803/N812/N813` on wx names are **expected; do not fix them**:
they are listed in `.flake8` ([The Keep-List](#the-keep-list)), so the check
reports only a new name.

**A name being widely used across the codebase is NOT a keep-reason.** The only
keep-reasons are wx coupling and name-coupling (below). "Used in many files"
only means the rename has more call sites: rename it everywhere, or, if the
blast radius is very large (e.g. a domain-wide parameter name), defer it to its
own dedicated, comprehensive change. Do not leave it CamelCase because it is a
convention.

## Do not blindly rename name-coupled callbacks

Some names are coupled by string, not by reference, so renaming silently breaks
dispatch: event type strings and their handlers, and `getattr`-based dispatch
(see `ATTRIBUTE_PATTERN.md` and `PUBLISHER_OBSERVER.md`). The sort functions,
the render methods, the columns' values and the appearance tables are found
from a name the settings or the task file store (`dueDateTime`, a column or a
sort key): the stored name keeps its spelling, and the lookup converts it with
`snake_case()` (`taskcoachlib/tools/names.py`) to `due_date_time`,
`due_date_time_sort_function`, `render_due_date_time`.

Before renaming any non-wx CamelCase name:

1. Confirm it is internal (not a wx override or wx-interface method).
2. Find every reference: `register_observer`, `Bind`, `getattr`, the strings
   that name it or build it, and cross-module callers.
3. Rename in lockstep, then run `tools/check_renames.py` and the tests.

## flake8 codes: fix vs expected

- **Fix:** `E501` (except unbreakable URLs/strings), `W505` (comments
  and docstrings over 72), `E1xx`/`E3xx`, `F401`/`F402`, blank-line rules.
- **Expected / ignore:** `N802/N803/N812/N813` on wx names (the
  keep-list exempts them); `W503/W504`
  (black's preferred operator-wrapping style); `W291` inside a
  translatable string (the text is the translation key); `F401` on a
  package `__init__.py` re-export. Bundled library code (`thirdparty/`)
  keeps its own style: no black, its names as they are.

## Finishing the Migration

To Do 26 in [REFINEMENT_REFACTOR.md](REFINEMENT_REFACTOR.md#to-do):
steps 1 and 2 are in 2.0.3.1; steps 3 to 5 come after that release
(**ruled by designer 2026-10-07**), and were done 2026-12-24 in the
hygiene pass ([TODO.md](TODO.md#3-hygiene-pass), **asked by designer**)
but for what [the status](#status-2026-12-24) lists. The names below
are spelled as they were when each step was written.
Inventory 2026-10-05 (pep8-naming on `taskcoachlib` without
`thirdparty/` and `patches/`, and `tests`): 7,896 findings in 247 of
389 files.

| Code | Names | Code | Tests |
|---|---|---|---|
| N802 | functions and methods | 1,948 | 3,321 |
| N806 | local variables | 921 | 593 |
| N803 | parameters | 501 | 111 |
| N815 | class attributes | 184 | 124 |
| N804 | `class_` for `cls` | 102 | 0 |
| N816 | module globals | 66 | 3 |
| N801, N818 | classes, exceptions | 5 | 10 |

Of the code's 1,334 method names, 163 are wx's (keep); 1,171 are Task
Coach's own, with 10,964 occurrences. 105 of those are in wx style
(`RefreshAllItems`, `OnBeforeShowToolTip`): each checked, as wx may
call it. The tests have 2,370 `testXxx` names (2,816 definitions).

Built from strings, renamed with their builder; the strings stored in
settings and files stay, the builder converts:

- `<key>SortFunction`, `<key>SortEventTypes`: sort keys and column
  names from the settings (`sorter.py`).
- `<field>ChangedEventType`, `effective<Field>ChangedEventType`
  (`scheduler.py`, the task viewer's choices).
- The owner methods made per owned kind (`addNote`,
  `notesChangedEventType`, `setAttachments`: `owner.py`, `merge.py`).
- `%sColor` (`editor.py`), `endOf%s` from the effort aggregation
  (`reducer.py`), `<getter>Source` (`appearance.py`), template fields
  (`templates.py`, the writer's `<name>tmpl`), the export's
  `renderXxx`, the editor tests' `_%sCombo` and `_%sSync`.

Kept, as other code calls them by these names: wx's (overrides,
duck-typed interfaces), unittest's (`setUp`, `tearDown`), squaremap's
and other libraries' callbacks; the list is taken from the libraries'
classes.

Steps, one commit each, each followed by the full suite,
`tools/check_renames.py` and an app check:

1. Locals, `cls`, test method names. Test method names done
   2026-10-05: 2,814 definitions (`testFooBar` to `test_foo_bar`,
   digits as words: `test_round_to_10_seconds`); the same tests
   run, file by file; 142 of them, too long for a line once snake
   case, shortened by hand 2026-10-07 (the same 4,062 tests).
   `testoutputOptionGroup` and
   `testselectionOptionGroup` stay for step 3: `config/options.py`
   finds them by the suffix `OptionGroup`. `cls` done 2026-10-06:
   106 class methods (`@classmethod`, `classmethod()` in
   `owner.py`, `__new__`, the `Singleton` metaclass), each one's
   first parameter only. Test locals done 2026-10-06: 571 names
   in 426 functions; left for step 2: parameters reassigned in
   their function; skipped: functions reading `locals()` or
   `vars()`, and a name whose snake_case is already a module
   (`Attachment`). Code locals done 2026-10-06: 801 names in 384
   functions, 84 files; left for step 2: 13 parameters reassigned
   in their function, `Attribute` (the module `attribute` is
   imported) and `eventType` in `TaskFile.__init__` (an
   `event_type` loop follows).
2. Parameters, with keyword callers and dict keys. Parameters no
   caller sees done 2026-10-06: 324 names in 235 functions, 95
   files; none is a keyword in a call (the repository's or an
   imported library's) or in a string other than a docstring.
   `BaseCommand.getItems()`, called nowhere, removed. Keyword
   parameters done the same day: 26 names renamed with every
   keyword use (176 places, 28 files), each in no string, no
   `dict()` key, no library's parameters and outside
   `thirdparty/` and `patches/`. Left: 60 names, each with what
   holds it: a string or `dict()` key naming it (task file and
   settings fields, kept for step 3 with their builders), a wx
   parameter of that name (`agwStyle`, `newValue`, `subMenu`),
   `thirdparty/` or `patches/` (`dateTime`,
   `includeMinutes`), and 11 locals (N806).
3. Methods and attributes, package by package, each string family
   with its builder; To Do 2 and D1 within. Begun 2026-11-10 with
   `widgets/textctrl.py` and `widgets/notebook.py`: 31 names, with
   their callers in `gui/dialog/editor.py`, `gui/dialog/preferences.py`
   and the tests (the pages' `add_entry()`, `add_line()` and
   `_border_width`, which an editor page overrides). Left there: wx's
   names (`GetValue`, `OnLinkClicked`, `AddPage`, ...),
   `wxEVT_PREVIEW_TOGGLED` in wx's style, and `_textCtrl`, which the
   spin control and the tests share. Effort tracking 2026-11-27: 23
   names, with their callers and tests: `EffortListTracker`'s
   (`tracked_efforts()`), `Task.stop_tracking()` and
   `active_efforts()`, the effort commands' `stop_tracking()` and
   `tasks_to_stop_tracking()` (seven classes), `EffortStop`'s own
   methods and texts, and the popup buttons' `create_popup_menu()`.
   Left there: `isBeingTracked`, named by strings (`appearance.py`,
   the task viewer's status names); `updateUI` and `removeInstance`,
   which every UI command and observer shares; the `help` texts; the
   `effortList=` keyword of the UI commands. With it the reminder
   window's own 17 names, with its controller's and the tests' uses
   (`is_open_for()`, `snooze_options`, `open_task_after_close`, ...);
   left there: the controller's `showReminderMessage` and
   `requestUserAttention`, which its tests override. Tooltips
   2026-12-19: `widgets/tooltip.py`'s 19 names, with the six widgets
   overriding its hook (`on_before_show_tooltip()`) and their own
   names it reached: the search box's 18 methods (its four setters,
   called nowhere, then removed) and 14 attributes, and its own
   `PopupMenu()` as `show_options_menu()` (P277); the Search
   command's 5 and `search_control`, the calendar's 9, the
   hierarchical calendar's 4 handlers, the square map's and the
   timeline's private helpers. Left there: wx's names (`Show`,
   `PopupMenu`, `GetMainWindow`, the search box's `GetValue`, ...);
   the search options' keywords (`matchCase=`, ...), held by strings
   from the domain filter to the viewers; what every viewer calls on
   its widget (`RefreshAllItems`, `RefreshItems`, `GetItemCount`,
   `GetPrintout`, `Select`); what the calendar viewers call
   (`SetShowNoStartDate`, `SetCalendarFormat`, `SetWeekStartMonday`,
   `Prev`, ...); the libraries' callbacks (the calendar canvas's,
   squaremap's) and `getItemTooltipData`; and
   `includeMinutes`, which wxScheduler passes by name. By spelling
   2026-12-24 ([Renaming by Spelling](#renaming-by-spelling)): 1,248
   names no library, string or data file spells (the tests' own, the
   widgets', the gui package's, then the others'); 162 whose
   snake_case spelling was in use elsewhere, no scope holding both;
   45 by hand: the aliases earlier renames had left
   (`appendUICommands`, `getToolIdByCommand`, `loadPerspective`, the
   toolbar dialog's two), pairs with one new name (`onCheck` and
   `OnCheck`), names meeting another in one class (`AutoBackup`'s
   `move_old_backups()` and `back_up_before_save()`), and `toolbar`
   and `tooltip` as one word where the conversion gives `tool_bar`;
   101 held only by strings inside the code, renamed with them:
   attribute probes (`hasattr(x, "task_file")`), keywords read from
   `**kwargs` (`kwargs.pop("settings_section")`), test patches
   (`patch.object(operating_system, "is_mac")`). With their builders,
   the same day: the event type getters and the owner methods (64:
   `due_date_time_changed_event_type()`, `add_note()`,
   `set_attachments()`, `notes_changed_event_type()`; the formats of
   `owner.py`, `merge.py`, `scheduler.py`), the sort functions and
   their event types (58), the render methods (24), the task fields
   the settings and files name (29, with 79 strings inside the code:
   `planned_start_date_time()`, `time_spent()`, `hourly_fee()`), and
   70 more the code's own tables and formats build (the tables of
   `appearance.py`, the options' `_option` and `_option_group`, the
   editor's `_%s_color_entry`, the editor tests' `_%s_combo` and
   `_%s_sync`). The stored names stay as written: `Column.value()`,
   the sorter, the CSV export and the task viewer's render and square
   map lookups convert them with `snake_case()`
   (`taskcoachlib/tools/names.py`); 31 mappings keyed by stored names
   became dict literals; `check_renames.py` knows the stored names
   (`STORED`). Then 49 names a library only shares a spelling with,
   each use shown to be Task Coach's own, its keyword uses included
   (`event_type`, `event_source`, `new_value`, `tree_ctrl`,
   `date_time`, `remove_child()`, `is_empty()`); 31 of the code's own
   written in wx's style, where a class was half converted: the
   calendar canvas's callbacks (`get_start()`, `get_end()`,
   `get_text()`, `get_font()`, `get_icons()`), the hierarchical
   calendar's `next()`, `prev()` and `today()`, the calendar viewer's
   `set_view_type()`, the calendars' `get_printout()`, the CSV import
   pages' and the templates dialog's, the font entry's `get_color()`,
   the masked fields' `get_choices()`, `fill()` and `on_char()`, the
   column mixin's `on_resize()`; and the last the checker reported:
   `__owned_type__`, the `CallAfter` guard's two names, the tray
   module's `_appindicator_module`, the `ulc` alias,
   `wx_date_time()`, `filename_sha()` (was `SHA()`),
   `task_status_attributes`, three parameters, the two parameters
   2to3 had left as `xxx_todo_changeme`, two classes held in a local
   variable, and the constructor keywords `fg_color`, `bg_color` and
   `preview_shown`.
4. Class, exception and module names. Done 2026-12-24: `AddViewers`
   and `AddOneViewer`, `ICalendarWriter`, the tests' `WxTestCase` and
   `WxTestCaseWithFrameAsTopLevelWindow`, eight test classes named
   with an underscore; `LockInUseError` and `XMLReaderTooNewError`;
   the command package's six modules (`task_commands.py`,
   `effort_commands.py`, ...), which only the package's `__init__`
   imports. The test modules the same day, **ruled by designer**:
   157 test files to the pattern Python's own discovery looks for
   (`TaskViewerTest.py` to `test_task_viewer.py`), their one helper
   (`command_test_case.py`) and nine folders in lower case
   (`domainTests` to `domaintests`, as `unittests` is). The loader
   takes `test_*.py` (`tests/test.py`); the classes in them keep
   their names, so a document citing `UICommandTest` is right.
5. Docs citing old names (P230, P112); pep8-naming in CI with the
   keep-list, so no new camelCase. Done 2026-12-24: the names this
   pass renamed are spelled as the code does in 28 documents, about
   300 citations inside code spans and Python excerpts; names the
   settings, the task files and the event names keep, log samples,
   excerpts of old code and the records of earlier work (this
   section, the refactor and audit lists, the Python 3 migration)
   stay as written. pep8-naming runs on each pull request with
   [the keep-list](#the-keep-list). The stale
   text of P112 was corrected the same day. Left: the rule P230
   proposes for `check_renames.py` (a name in a document whose
   snake_case twin is defined).

### Status 2026-12-24

Counted as the inventory above: 376 findings left of 7,896 (code 299,
tests 77), each a kept name, so the check with the keep-list reports
none. Code: N802 288 (1,948), N816 6 (66), N813 and N817 4, N803 1
(501), N806 0 (921), N815 0 (184), N804 0 (102), N801 and N818 0 (5).
Tests: N802 76 (3,321), N815 1 (124), N801 0 (10), N803 0 (111), N806
0 (593). pep8-naming does not see instance attributes (`self.fooBar`);
with them, 275 names are left of the 2,109 that 2.0.3.13 had; about
1,900 were renamed in the pass.

What is left, by what holds the names:

- **A library's name, 214,** kept: 196 in wx's CapWords and 18 in
  mixedCase. Overrides of wx's and the bundled libraries' methods,
  directly or through a mixin (`OnInit`, `OnDrop`, `DoGetBestSize`,
  `InsertColumn`, `StopEditing`); callbacks a library calls by name
  (squaremap's `FontForLabels`; `IsAutoResizing` and `ResizeColumn`,
  which the patched hypertreelist reads); the methods of objects used
  where wx's are, in the code (`Display`, `AppIndicatorTaskBarIcon`,
  `TipProvider`, `FontPickerCtrl`, `SpinCtrl`, the entries' and the
  controls' `GetValue` and `SetValue`) and in the tests' doubles;
  what every viewer calls on its widget, a wx control or one of Task
  Coach's (`RefreshItems`, `GetItemCount`, `GetMainWindow`, `Select`);
  wx's keyword `agwStyle`, attributes read or set on library objects
  (`_bgColour`, `_dragImage`, `bmpLabel`, `optionActive`), and
  unittest's (`setUp`, `startTest`).
- **Own names in wx's style among them,** kept for now, **ruled by
  designer 2026-12-30**. Each shares its spelling with a library
  call in the same code, so none is renamed by spelling:
  `CalendarCanvas.Select()` and `Selection()` (the hierarchical
  calendar has a `select()` of its own, with another meaning); the
  date and time controls' accessors in the style of wx's pickers
  (`GetDate`, `SetDate`, `GetTime`, `SetTime`, `GetDateTime`,
  `SetReadOnly`, `IsReadOnly`); `NumericField.GetValue()` and
  `SetValue()`; `_PopupWindow.Popup()` and `Dismiss()`;
  `_Toolbar.MakeDisabledBitmap()`, `Sizer.SetDirection()`,
  `_IconListCtrl.SetItems()`, the text control's `SetData()` and
  `GetData()`, `EscapeKeyMixin.OnKeyDown()`. Renaming them
  would take a pass class by class, each receiver read.
- **The date module's constructors and what old templates call, 17,**
  kept for now, **ruled by designer 2026-12-30**: `Now()`, `Today()`,
  `Tomorrow()`, `Yesterday()`, `Date()`, `LastDayOfCurrentMonth()`,
  and `DateTime`'s `startOfDay()`, `endOfWorkWeek()`, ... A template
  saved before tskversion 32 holds a date expression naming them
  (`persistence/xml/reader.py`,
  `OLD_TEMPLATE_NAMES`): to rename them the reader maps the old
  names. `Date()` cannot become `date`, the module's name: these
  constructors read as the classes beside them (`DateTime`,
  `TimeDelta`).
- **Mirrors of other interfaces, 19,** kept: the Windows and X11
  functions kept as attributes (`GetTickCount`, `XOpenDisplay`), a COM
  property (`TargetPath`), macOS constants (`_kCFNumberSInt64Type`),
  event types in wx's style (`wxEVT_VALUE_CHANGED`).
- **Names imported from wxScheduler, 17,** kept
  (`wxSCHEDULER_DAILY`, `wxFancyDrawer`).
- **The code's own, none left.** The last four, **ruled by designer
  2026-12-30** ("If it's purely our code, then we can change it"), in
  no library, settings or task file, nor reached by a string:
  `DateComboRouterCtrl()` is `create_date_ctrl()`, a function, and the
  three class attributes that hold a class are `sorter_class`,
  `domain_object_class` and `edit_book_class`.

Risks: a name reached only through a string or a library fails only
when its line runs; `check_renames.py`, a search of every old name in
string literals, the suite and the app checks cover it. A private
name written mangled (`self._ScrolledBookPage__addControl`) escapes a
whole-word search and `check_renames.py` alike: search `_<Class>__`
too (found 2026-11-10, when Preferences failed to open). Two test
methods with the same snake_case name would hide one: checked per
class. A wx hook the installed wxPython does not list is not found by
asking wx's classes: `WxApp.OnExceptionInMainLoop()` is wxWidgets'
method, absent from `dir(wx.App)` in wxPython 4.2.3, and no Python
line calls it (found 2026-12-24, renamed and restored the same day):
the names of the wxWidgets libraries' own methods are checked too,
and a renamed function nothing references is looked at. Found the
same day:

- A subclass of a library class inherits the library's methods:
  `TaskSchedule.GetStart()` is wxSchedule's, though the calendar
  canvas has a `GetStart()` of its own. A name spelled in both is
  renamed line by line, each receiver read.
- A CapWords name that is also a word (`Next`, `Fill`, `Today`) would
  be rewritten in every comment: line by line too.
- A rename made line by line skips the collision check of
  [Renaming by Spelling](#renaming-by-spelling): `SHA()` as `sha()`
  met two local variables named `sha` (flake8 F823 found it; the
  static checks' output is read whole, never cut).
- A script run from outside the repository imports the installed
  release, not the checkout: the scripts of `docs/scripts/` are run
  with `PYTHONPATH=.`, as their headers say.
- A document cites a stored name and a method by one spelling
  (`dueDateTime`): in the documents only a call (`dueDateTime()`) is
  changed, and the records of earlier work are left.

## Renaming by Spelling

A rename by tool changes every identifier spelled as the old name, in
every tracked `.py` and `.pyw` file outside `thirdparty/` and
`patches/`, with the comments and docstrings citing it. That is right
only for a name nothing but its spelling holds. Checked for each name
before it is renamed:

- **No library spells it:** not an identifier or a word of a string in
  the source of wx, the bundled libraries or the other libraries the
  code imports; not an attribute or a word of a docstring (the
  signatures) of wx's extension modules; not a method of the
  wxWidgets libraries (`nm -D -C`) or a word in the wxPython
  binaries. A name that is one is an override, a duck-typed
  interface, a keyword of a library call, or a coincidence to check
  use by use.
- **No string or data file spells it:** not a word of any string
  other than a docstring, nor part of one (`_Class__name`), nor of a
  tracked file that is not Python. A name a string holds is renamed
  with the string where the string is the code's own (`hasattr()`,
  `kwargs.pop()`, `patch.object()`), and left with its builder where
  the string is stored (a column name, a task file attribute, a
  translatable text's `%(name)s`).
- **No string builds it:** every `getattr()`, `setattr()` and
  `hasattr()` with a computed name, every `__getattr__`, `vars()` and
  `locals()` is read, and every text joined to a format (`"render%s"`,
  `"%sSortFunction"`, `"set" + kind`); the names they can build wait
  for their builder.
- **The new name meets no other:** where the snake_case spelling is
  in use already, no function may hold both as variables, no module
  define both, no class carry both through its ancestors, and the new
  name may not be an attribute of a library class the defining class
  derives from (`TimeDelta.totalSeconds()` would replace
  `timedelta.total_seconds()`).

After a batch: black on the files changed, the static checks, a look
at every renamed function nothing references, the full suite and an
app check.

## Other Findings

flake8 `E`, `W` and `F` on 2.0.3.13, own code without the five
generated `icons_parsed.py` (which hold 2,715 lines over 79): E501
491, W505 1,242, F401 228 (225 are re-exports of a package's
`__init__.py`), W291 65, E241 41, F405 39 and F403 16 (the star
imports of `help/`, `command/`, `patterns/` and `meta/`), F402 16,
E401 13, E402 11, W293 5, E741 5, F811 3, E711 3, E302 2, E731 1,
E721 1. Tests: W505 62, E501 30, E266 20, F401 19, W291 16, E401 16,
E402 5, F841 2, E712 2. Tools: E501 40, W505 31, E402 8. black would
reformat 18 files, the five generated ones among them.

After the pass of 2026-12-24, on the 422 own files (the generated
tables and `icon-ideas/` left out): black leaves every one unchanged
but `tools/icon_theme_processor.py`, kept as an unmodified copy of
icon-distillery's ([ICON_LIBRARY.md](ICON_LIBRARY.md)); the sounds'
hand-aligned table is under `# fmt: off`. Fixed: the one-line imports,
the comparisons with `None`, `True` and a type, the loop variables
shadowing a module, the names imported twice, 22 unused imports, two
f-strings without a placeholder. Left, not changed:

- ~~W505 1,355 and E501 571: comment and docstring lines over 72, and
  code lines over 79~~: wrapped 2026-12-30, the words and the code
  unchanged (each file's syntax tree compared). Left whole: web
  addresses, a name longer than the line, the licence's text, and
  texts whose own line breaks the translations hold.
- F401 227, F405 39, F403 16: the packages' re-exports and star
  imports (`help/`, `command/`, `patterns/`, `meta/`), and two
  imports kept for their effect (`taskcoach.py`, the square map's in
  `gui/viewer/factory.py`).
- W291 79 and W293 5: spaces inside translatable texts and test
  data, where the text is the key.
- E402 28: imports placed after what must run first.
- E266 20: the tests' `##` in front of code commented out.
- E241 41: the sounds' table (`sounds/__init__.py`), aligned by
  hand.
- E741 5 (`l` in `i18n/po2dict.py`), E731 2 (a lambda held in a class
  attribute), F841 2 (two tests' unread variables,
  [TODO.md](TODO.md#2-dead-and-stale-code)), and the six findings of
  the copied `icon_theme_processor.py`.

## The Keep-List

pep8-naming runs on each pull request (`.github/workflows/checks.yml`,
`flake8 --select=N` on `taskcoachlib tests tools taskcoach.py
setup.py`) and reports nothing, as every name kept in another style is
listed in `.flake8`:

- `ignore-names`, by what holds the names: unittest's (the plugin's
  own defaults, then `startTest`, `stopTest`, `_makeResult`); wx's and
  the bundled libraries' (179: overrides, callbacks, the methods of
  objects used where theirs are); wx's keyword `agwStyle`, the AUI
  pane attribute `optionActive` and the event types in wx's style
  (`wxEVT_*`); the date module's 17, kept for now by the ruling of
  2026-12-30 ([the status](#status-2026-12-24)).
- `per-file-ignores`: the aliases the libraries' own documentation
  uses (`ElementTree as ET`, the two AppIndicator namespaces as
  `appindicator`), and the bundled code (`thirdparty/`, `patches/`).

A name is exempt wherever it is written: a new method called
`GetValue` passes, a new `fooBar` or a wx-style name not in the list
(`RefreshAllItems`) fails. A new override of a wx method is added to
the list, in its place by the alphabet; a name of Task Coach's own
never is. The plugin does not see instance attributes
(`self.fooBar`), nor the names of files: those are still found by
reading.

