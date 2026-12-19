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

1. [Monkeypatches and Workarounds](#1-monkeypatches-and-workarounds)
2. [Dead and Stale Code](#2-dead-and-stale-code)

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

To review:

1. `CalendarPrintout` (`widgets/wxevents.py`) keeps its `settings` as
   `_settings` and never reads it; the parameter matches the other
   printouts'.
2. `tools/icon_theme_processor.py`: `usage_error()`, `get_file_info()`,
   `add_file_hash()`, `validate_icon_data()`, `scan_directory()`,
   `find_all_on_disk()`, `find_icon_files_in_context()`,
   `convert_svg_to_png()` and `print_available()` are called by no
   tool (`icon_import_theme.py` and `generate_icons_parsed_py.py`
   import the module).
3. Tests: fixture attributes no test reads (`effort2period1b` and
   `effortPerWeek` in `EffortAggregatorTest`, `dueYesterday` in
   `TaskFilterTest`, `oneHourEffort` in `TaskTest`, `twodaysago` in
   `TaskEditorTest`, `domainObjects` in `UICommandTest`) and the local
   `task_with_unknown_modification_datetime` in `XMLWriterTest`.
4. 18 FIXME and XXX notes from the original code
   (`grep -rn "#.*\(FIXME\|XXX\)" taskcoachlib`): each still true
   becomes a P item, each obsolete one goes.
5. `TcSquareMap.FontForLabels()` (`widgets/tcsquaremap.py`): its
   docstring links `squaremap/issues/X`, a placeholder.

Not listed: the unused names of tuple unpacking (`dummy_flags`,
`unused_key`), which say what they skip.
