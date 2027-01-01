# DateTime Controls

Simple time and duration input controls with explicit subfields and translatable labels.

## Index

- [TODO](#todo)
- [Location](#location)
- [Behavior](#behavior)
  - [External Update Mechanism (AttributeSync)](#external-update-mechanism-attributesync)
  - [Sync via EVT_VALUE_CHANGED](#sync-via-evt_value_changed)
  - [DateTimeComboCtrl Event Ownership](#datetimecomboctrl-event-ownership)
- [Design](#design)
  - [Element Format](#element-format)
  - [Dropdown Choices](#dropdown-choices)
  - [Built-in Field Types](#built-in-field-types)
  - [No Automatic Spacing](#no-automatic-spacing)
- [Navigation](#navigation)
  - [Keyboard Navigation](#keyboard-navigation)
  - [Dropdown Behavior](#dropdown-behavior)
- [Controls](#controls)
  - [DurationCtrl](#durationctrl)
  - [DurationCtrlVerbose](#durationctrlverbose)
  - [TimeComboCtrl](#timecomboctrl)
  - [The Time Picker](#the-time-picker)
  - [Locale and Date Format Settings](#locale-and-date-format-settings)
- [Events](#events)
- [Creating Custom Controls](#creating-custom-controls)
- [Translation](#translation)
- [Demo](#demo)
- [Technical Notes](#technical-notes)
  - [Module Structure](#module-structure)
  - [Font Customization](#font-customization)
  - [Custom Painting](#custom-painting)
  - [Native Theme Border](#native-theme-border)
  - [System Metrics for Cross-Platform Compatibility](#system-metrics-for-cross-platform-compatibility)
  - [Read-Only Mode](#read-only-mode)
  - [Focus Management](#focus-management)
  - [Popup Toggle Logic](#popup-toggle-logic)
  - [Dropdown Width and Position](#dropdown-width-and-position)
  - [Events from Popup](#events-from-popup)
  - [Sync Pattern: EVT_VALUE_CHANGED (DateTimeComboCtrl)](#sync-pattern-evt_value_changed-datetimecomboctrl)
  - [Sub-Control Stash Model](#sub-control-stash-model)
- [Wayland](#wayland)
  - [Problem](#problem)
  - [Why GDK_BACKEND=x11 Is Not Viable](#why-gdk_backendx11-is-not-viable)
  - [Not Done: wx.PopupWindow on Wayland](#not-done-wxpopupwindow-on-wayland)
- [2026-Jan Refactor: ComboCtrl Integration](#2026-jan-refactor-comboctrl-integration)
  - [Motivation](#motivation)
  - [Approach](#approach)
  - [Key Classes](#key-classes)
  - [Focus Management in DateComboCustomCtrl](#focus-management-in-datecombocustomctrl)
  - [Demo](#demo-1)
- [Platform-Specific Date Control: Native Windows, Custom Elsewhere](#platform-specific-date-control-native-windows-custom-elsewhere)
  - [Windows — Native DatePickerCtrl with DTM_SETFORMAT](#windows--native-datepickerctrl-with-dtm_setformat)
  - [macOS — Custom Control (No Native Format Override)](#macos--custom-control-no-native-format-override)
  - [Architecture — Factory Function](#architecture--factory-function)
  - [Preferences Demo Live Update](#preferences-demo-live-update)

**Demo:** `docs/scripts/datetime_controls_demo.py`

---
Self-contained module with custom-painted single field and navigable subfields.

## TODO

8. **Planned: Extract popup from MaskedFieldsCtrl.** MaskedFieldsCtrl currently
   contains popup infrastructure (`_ChoicesPopup`,
   `_open_popup_for_focused_field`, `dismiss_popup`) that doesn't belong in
   the base masked field control. The base
   should only handle fields + navigation + digit entry. Each higher-level
   control decides what popup to attach:
   - DateComboCustomCtrl already follows this pattern (uses
     _CalendarComboPopup via wx.ComboCtrl, DateCtrl has no popup).
   - TimeComboCtrl too (2026-12-31): one popup for the whole time
     ([The Time Picker](#the-time-picker)).
   - DurationCtrl will get its own wrapper with a single popup for the
     duration block.
   The popup may still live in MaskedFieldsCtrl as infrastructure that
   higher-level controls opt into, but it will be the higher-level control
   that decides — not the base class automatically.

9. **Consolidate "N/A" disabled state into DateTimeComboCtrl.** The "N/A"
   overlay when a date field is unchecked is currently implemented separately
   in each date picker: `DateComboCustomCtrl` paints it in `DateCtrl._on_paint`,
   and `_NativeDateCtrl` paints it in `_on_paint_na` (hiding the native picker).
   This should be consolidated so that `DateTimeComboCtrl` owns a single "N/A"
   paint layer that covers whichever date picker is behind it. The date picker
   itself would then only need Enabled/ReadOnly states — it would never need
   to know about "N/A". This removes duplicate logic and ensures consistent
   appearance across platforms.

## Location

`taskcoachlib/widgets/maskedtimectrl.py`

## Behavior

`DateTimeComboCtrl` keeps the old `smartdatetimectrl` behavior (the
control it replaced in January 2026):

- **Unchecked shows "N/A"**: the date and time fields are disabled and
  paint "N/A" in grey (`DateCtrl._on_paint()`,
  `_NativeDateCtrl._on_paint_na()`); their values stay (the stash, see
  [Sub-Control Stash Model](#sub-control-stash-model)).
- **Checking shows the stash**: `activate_value()` shows the values the
  fields held, or the suggested value when one is given.
- **Suggested value**: without a value, `suggested_value` fills the
  fields behind "N/A" (e.g. the planned start for the actual start);
  without either, now, to the second.
- `SetValue(date.DateTime())` unchecks (`deactivate_value()`); any other
  date checks and shows it (`activate_value()`). `GetValue()` returns
  `date.DateTime()` when unchecked.

### External Update Mechanism (AttributeSync)

Controls must update automatically when the underlying data changes from external sources (background tasks, other windows, other processes). This is handled by `AttributeSync` (see ATTRIBUTE_PATTERN.md §Three-Layer Relationship, Layer 2).

**Code reference:** `taskcoachlib/gui/dialog/attributesync.py`

`AttributeSync` provides bidirectional synchronization between UI controls and domain objects:

1. **User edits control** → `on_attribute_edited()` → executes command → updates domain
2. **External change to domain** → `on_attribute_changed()` → calls `control.SetValue()` → updates display

**Key methods AttributeSync expects on controls:**
- `GetValue()` - returns domain-compatible value (e.g., `date.DateTime`)
- `SetValue(new_value)` - sets value from domain type
- `Bind(event_type, handler)` - binds to control's change event

### Sync via EVT_VALUE_CHANGED

Controls fire `EVT_VALUE_CHANGED` when a value changes. AttributeSync listens
to this event, calls `GetValue()`, and commits immediately.

Controls provide `GetValue()` / `SetValue()` that work with domain types
(`date.DateTime`, `date.TimeDelta`), making them compatible with AttributeSync.

See ATTRIBUTE_PATTERN.md for the full three-layer relationship.

### DateTimeComboCtrl Event Ownership

`DateTimeComboCtrl` is the composite control and **owns** the change event. It
inherits from `wx.EvtHandler` so it can host event handlers directly —
external code binds `EVT_VALUE_CHANGED` on the DTC itself, not on sub-controls.

**DTC fires `EVT_VALUE_CHANGED` in two cases:**

1. **Sub-control blur** — user edits date or time, leaves focus. DTC listens
   to `EVT_KILL_FOCUS` on sub-controls and fires its own `EVT_VALUE_CHANGED`.
2. **State transitions** — `activate_value()`, `deactivate_value()`, checkbox
   click. These call `notify_value_changed()` at the end.

The event is sent once the current event is done, through
`patterns.later.soon()` with the checkbox as owner: DTC is no window,
so it outlives its widgets, and a change still due when its editor
closes is dropped ([DEFERRED_CALLS.md](DEFERRED_CALLS.md)). The
handlers bound on it would keep it, and its editor's page, forever:
it is deleted once its checkbox is destroyed
([CRASH_GUARD.md](CRASH_GUARD.md#event-handlers-that-are-not-windows)).

**Sub-control `EVT_VALUE_CHANGED` is trapped and dropped.** DTC binds a handler
on sub-control `EVT_VALUE_CHANGED` that explicitly consumes the event without
propagating. Sub-control change events are an implementation detail: an
ordinary blur posts one.

## Design

Beyond wxPython the module uses `config.settings`, `domain.date`, `i18n`,
`patterns`, `tools.wxhelper` and `widgets.skipfocus`.

**Completely independent from smartdatetimectrl.py** - no imports or shared code. This is a clean reimplementation with similar visual appearance but simplified architecture.

Uses **custom painting** on a single wx.Panel. All popup and event infrastructure is included in the module.

### Element Format

Controls are built from a list of **tuples**. Each tuple specifies either a field or a literal:

- **Field**: `("fieldtype", value)` or `("fieldtype", value, choices)`
- **Literal**: `("literal", "text")` - use `_()` for translation

### Dropdown Choices

Dropdowns are **only shown if choices are provided**:

- `None` (default): No dropdown - use Up/Down arrows to change value
- `[1, 2, 3, ...]`: Dropdown with these choices

```python
# No dropdown - Up/Down arrows increment by 1
("hour", 14)

# With dropdown - click or Enter shows choices
("hour", 14, [8, 9, 10, 11, 12, 13, 14, 15, 16, 17])
```

### Built-in Field Types

| Type | Width | Range | Display |
|------|-------|-------|---------|
| `"day"` | 3 | 0-999 | Right-aligned, no zeros: `"1"`, `"14"` |
| `"hour"` | 2 | 0-23 | Zero-padded: `"01"`, `"14"` |
| `"minute"` | 2 | 0-59 | Zero-padded: `"05"`, `"30"` |
| `"second"` | 2 | 0-59 | Zero-padded: `"05"`, `"30"` |
| `"year"` | 4 | 1-9999 | Zero-padded: `"2026"` |
| `"month"` | 2 | 1-12 | Zero-padded: `"01"`, `"12"` |
| `"date_day"` | 2 | 1-31 | Zero-padded: `"01"`, `"31"` |

Date fields (`year`, `month`, `date_day`) use calendar popup instead of dropdowns.

### No Automatic Spacing

The control adds **NO automatic margins** between elements. All spacing must be explicit in literal strings:

```python
# Correct: "1d 02:30" - space is part of the "d " literal
elements = [
    ("day", 1),
    ("literal", _("d") + " "),   # "d" immediately after day, then space
    ("hour", 2),
    ("literal", ":"),
    ("minute", 30),
]
```

## Navigation

### Keyboard Navigation

| Key | Action |
|-----|--------|
| **Tab** | Exit control (move to next widget in tab order) |
| **Shift+Tab** | Exit control (move to previous widget) |
| **Left arrow** | Previous subfield (wraps from first to last) |
| **Right arrow** | Next subfield (wraps from last to first) |
| **Up arrow** | Increment value by 1 (wraps at limits) |
| **Down arrow** | Decrement value by 1 (wraps at limits) |
| **Enter** | Toggle dropdown/calendar for current field (if choices provided) |
| **F4** | Toggle dropdown/calendar for current field (alternative to Enter) |
| **Escape** | Close dropdown without changing value |
| **0-9** | Type digits directly into field |
| **Backspace/Delete** | Remove last digit from field |

The date field inside its combo box (`DateCtrl` in
`DateComboCustomCtrl`, Linux and macOS) leaves from the combo box
(`_tab_out`), as wxComboCtrl moves on with Tab: on macOS `Navigate()`
from the field goes to the combo box, which is no tab container there,
and Tab could not leave it. GTK moves the focus itself.

### Dropdown Behavior

The dropdown popup of a duration's fields is self-contained
(`_ChoicesPopup` class). The date and the time have one popup each, on
their button ([The Time Picker](#the-time-picker)).

**Opening the dropdown** (only if choices were provided):
- Click on a subfield to open its dropdown
- Press Enter or F4 when a subfield is focused
- Clicking the same field with dropdown open closes it (toggle behavior)
- F4 is useful in inline editors where Enter confirms the edit

**Navigating within dropdown:**
- Up/Down arrows move selection through choices (wraps at ends)
- The field keeps its value until a choice is confirmed

**Selecting a value:**
- Press Enter to confirm the highlighted choice and close dropdown
- Click on a choice to select it and close dropdown

**Closing without selection:**
- Press Escape to close dropdown (the field keeps its value). Escape
  closes the innermost thing only: the popup first, the editor around it
  at the next press (**ruled by designer 2026-12-31**). A dialog takes
  Escape before the window with the focus does (`EVT_CHAR_HOOK`), so the
  field that owns an open popup takes it there: `DateComboCustomCtrl`,
  and the effort editor's `TaskEntry`
- Click outside the dropdown to close it

## Controls

### DurationCtrl
Compact duration format: `1d 02:30` or with seconds: `1d 02:30:15`

**Constructor:**
```python
DurationCtrl(parent, days=0, hours=0, minutes=0, seconds=0,
             day_choices=None, hour_choices=None, minute_choices=None,
             show_seconds=False, second_choices=None)
```

**Parameters:**
- `days, hours, minutes, seconds`: Initial values
- `day_choices`: Dropdown choices for days:
  - `None` (default): Use defaults `[0, 1, 2, 3, 5, 7, 14, 21, 28, 30, 60, 90]`
  - `list`: Use that specific list
  - `False`: No dropdown
- `hour_choices`: Dropdown choices for hours:
  - `None` (default): Use defaults `[0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20]`
  - `list`: Use that specific list
  - `False`: No dropdown
- `minute_choices`: Dropdown choices for minutes:
  - `None` (default): Use defaults from settings (based on `effortminuteinterval`)
  - `list`: Use that specific list
  - `False`: No dropdown
- `show_seconds`: If True, include seconds field (default False)
- `second_choices`: Dropdown choices for seconds:
  - `None` (default): Use defaults from settings (based on `effortsecondinterval`)
  - `list`: Use that specific list
  - `False`: No dropdown

```python
# With default dropdowns (recommended)
ctrl = DurationCtrl(parent, days=1, hours=8, minutes=30)

# With seconds (for effort tracking)
ctrl = DurationCtrl(parent, days=0, hours=2, minutes=30, seconds=15,
    show_seconds=True)

# Explicitly no dropdowns
ctrl = DurationCtrl(parent, days=1, hours=2, minutes=30,
    day_choices=False, hour_choices=False, minute_choices=False)

duration = ctrl.get_duration()  # date.TimeDelta
ctrl.set_duration(date.TimeDelta(days=1, hours=2))

# AttributeSync compatibility aliases
value = ctrl.GetValue()         # same as get_duration()
ctrl.SetValue(duration)         # same as set_duration()

# Negative durations (display only, e.g. budget left = -1:30:00)
ctrl.set_duration(date.TimeDelta(hours=-1, minutes=-30))
# Day field shows "-" prefix, get_duration() returns negative TimeDelta
```

### DurationCtrlVerbose
Duration with full word suffixes: `1 days 02 hours 30 mins` or with seconds: `1 days 02 hours 30 mins 15 secs`

**A test playground, not used by the application:** it is shown in the
demo (`docs/scripts/datetime_controls_demo.py`, row 1.7). Leave both in
place: they are the starting point if an option for longer, worded
durations is ever wanted or asked for (P66 in
[MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#pre-existing-issues),
ruled 2026-10-02). An audit that finds it unused should not remove it.

**Constructor:**
```python
DurationCtrlVerbose(parent, days=0, hours=0, minutes=0, seconds=0,
                    day_choices=None, hour_choices=None, minute_choices=None,
                    show_seconds=False, second_choices=None)
```

**Parameters:**
- `days, hours, minutes, seconds`: Initial values
- `day_choices`: Dropdown choices for days:
  - `None` (default): Use defaults `[0, 1, 2, 3, 5, 7, 14, 21, 28, 30, 60, 90]`
  - `list`: Use that specific list
  - `False`: No dropdown
- `hour_choices`: Dropdown choices for hours:
  - `None` (default): Use defaults `[0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20]`
  - `list`: Use that specific list
  - `False`: No dropdown
- `minute_choices`: Dropdown choices for minutes:
  - `None` (default): Use defaults from settings (based on `effortminuteinterval`)
  - `list`: Use that specific list
  - `False`: No dropdown
- `show_seconds`: If True, include seconds field (default False)
- `second_choices`: Dropdown choices for seconds:
  - `None` (default): Use defaults from settings (based on `effortsecondinterval`)
  - `list`: Use that specific list
  - `False`: No dropdown

```python
# With default dropdowns (recommended)
ctrl = DurationCtrlVerbose(parent, days=0, hours=0, minutes=0)

# With seconds (for effort tracking)
ctrl = DurationCtrlVerbose(parent, days=0, hours=2, minutes=30, seconds=15,
    show_seconds=True)

# Explicitly no dropdowns
ctrl = DurationCtrlVerbose(parent, days=0, hours=0, minutes=0,
    day_choices=False, hour_choices=False, minute_choices=False)

duration = ctrl.get_duration()  # date.TimeDelta
ctrl.set_duration(date.TimeDelta(hours=1, minutes=30))
```

### TimeComboCtrl
The time, 24-hour (`14:30`) or 12-hour (`2:30 PM`) by the settings, with
or without seconds, and [the time picker](#the-time-picker) on its
button:

```python
ctrl = TimeComboCtrl(parent, hours=14, minutes=30)
ctrl = TimeComboCtrl(parent, hours=14, minutes=30, seconds=0)
ctrl = TimeComboCtrl(parent, hours=14, minutes=30, time_format="12")

time = ctrl.GetTime()  # datetime.time (always 24-hour internally)
ctrl.SetTime(datetime.time(14, 30))
```

The fields inside are `TimeCtrl` or `TimeWithSecondsCtrl`, masked fields
as in the other controls. Home and End enter the start and the end of
the working day (Preferences > Features), the whole time at once.

### The Time Picker

`_TimeComboPopup`, one list for the whole time, asked for by the
designer (2026-12-31) after the picker of Gnome Evolution: the day in
half hours, down the columns, with AM and PM in each time in the
12-hour format. Before, the hour, the minute and AM/PM each had a list
of their own.

- It opens as the calendar does: the button, Enter or F4; a click in
  the fields only moves to another field. `wx.ComboCtrl` places it,
  also on Wayland, where the lists it replaces opened away from their
  field.
- A click or Enter sets the whole time, seconds to 0. It opens on the
  last half hour before the field's time.
- Arrows move; Home and End go to the start and the end of the working
  day; Escape closes it. Any other key closes it and goes to the
  fields, so typing is never lost.
- The working day's start and end are bold, in the calendar's weekday
  header colours (Preferences > Theme), light and dark. A working day
  up to the "end of day" (23:59) has no mark for its end.

**Work in progress**, on a branch of its own. What is described above is
built.

**Ruled by designer 2027-01-01**, not built yet:

- The times follow the setting "Minutes between suggested times" (1 to
  30, 15 by default): "we have selectable time increments, so the time
  picker needs to be dynamic based on this".
- It keeps the pattern of Gnome Evolution, and the times outside the
  working hours have "the inactive box background color".
- About twice as many rows as columns, "since rows are much thinner".

**Proposed, for a ruling:**

1. The smallest grid is 10 minutes. The designer: "less then 10 mins,
   users have to type in the minutes. or less than 5 minutes?" With 5
   minutes it is 24 rows by 12 columns, 882 x 558 pixels with AM and PM,
   nearly the whole task editor (886 x 653). A finer setting gets the
   smallest grid it divides: 10 minutes for 1, 2 and 5; 12 minutes for
   3, 4 and 6.

   | Minutes | Times | Rows x columns | Hours in a column | Pixels, AM/PM |
   |---------|-------|----------------|-------------------|---------------|
   | 30 | 48 | 12 x 4 | 6 | 298 x 282 |
   | 20 | 72 | 12 x 6 | 4 | 444 x 282 |
   | 15 | 96 | 16 x 6 | 4 | 444 x 374 |
   | 12 | 120 | 15 x 8 | 3 | 590 x 351 |
   | 10 | 144 | 18 x 8 | 3 | 590 x 420 |

   A column holds whole hours, so the same minutes are on one row in
   every column. Of the shapes that do, the table has the one nearest to
   twice as many rows as columns; at 30 and 15 minutes two are as near,
   and it has the one with more rows. The other one at 30 minutes is
   Evolution's own, 8 x 6.
2. The lists of 2.0.4.1 stay beside the picker, in the same field. The
   designer: "have an option to keep the old style of hours:minutes and
   the new option?" Proposed without an option: a click, Enter or F4 in
   the hour, the minute, the seconds or AM/PM opens its list as
   released; the button, and Alt+Down, open the picker. Nobody loses the
   lists, the minute list has the minutes the grid does not, and
   "Seconds between suggested times" goes on counting for times. On
   Wayland the lists go on opening away from their field
   ([Wayland](#wayland)).
3. The background is the calendar's for the days of other months
   (`other_month_bg`, Preferences > Theme): light and dark exist, and
   such a time can be chosen, as such a day can. It is faint on the
   light theme, as in the calendar. The text stays as it is.
4. The start and the end of the working day are bold only, without the
   weekday header colours: the background shows the working day. Both
   count as inside it.

Looked at and left: every time in one grid at any setting (1440 at 1
minute); a row for each hour with its minutes along it (891 x 282 at 5
minutes, too wide below); a block of hours and one of minutes, two
clicks, for 1 to 6 minutes. Evolution has no pattern for these: its
picker always has half hours, in up to 6 columns, and no background for
the working day (3.56.2, `src/e-util/e-dateedit.c`,
`rebuild_time_popup`).

To do before it is delivered:

1. The rulings above, then build them. If the lists stay, what this
   branch removed for them comes back: the `hour_choices`,
   `minute_choices` and `second_choices` of the time controls, the
   `get_suggested_*_choices` functions of `gui/dialog/entry.py`, and the
   two notes in Preferences on the hours suggested in the 12-hour
   format.
2. The help text of "Minutes between suggested times" in Preferences.
3. Try it on Windows, where no `wx.ComboCtrl` was used for the date, and
   on macOS; on a Wayland desktop; and when a date is edited in the
   list. Tried so far: the task and effort editors on X11.
4. Translate the new hint in Preferences > Features.
5. Its section in CHANGELOG.md, and the version.

### Locale and Date Format Settings

All date controls detect the system locale's date format using `strftime("%x")` and arrange year/month/day fields accordingly:
- **US locale**: `01/18/2026` (month/day/year with `/`)
- **European locales**: `18/01/2026` (day/month/year with `/`)
- **ISO/Canadian locale**: `2026-01-18` (year-month-day with `-`)

**User Override:** Users can override the automatic locale detection in **Preferences → Regional**:
- **Date format**: Automatic, YYYY-MM-DD (ISO), YYYY/MM/DD (East Asian), MM/DD/YYYY (US), DD/MM/YYYY (European), DD.MM.YYYY (German)
- **Time format**: Automatic, 24-hour, 12-hour with AM/PM

**Note:** The default is 24-hour. "Automatic" follows the system locale, 12-hour or 24-hour.

The settings are stored in `TaskCoach.ini` under `[view]` as `dateformat` and `timeformat`. Helper functions:
- `get_effective_date_format()` - Returns format tuple respecting user settings
- `get_effective_time_format()` - Returns "24" or "12" respecting user settings (the locale's when automatic)
- `get_date_format_from_settings()` - Setting value as at application start

See [LOCALE.md](LOCALE.md) for the common three-layer locale access pattern
used across all regional settings (date, time, decimal separator, currency).

## Events

Bind `EVT_VALUE_CHANGED`. A control sends it when it loses the focus, and
when `set_duration()` or the public API of `DateTimeComboCtrl` sets a value:

```python
ctrl.Bind(EVT_VALUE_CHANGED, self.on_value_changed)
def on_value_changed(self, event):
    value = ctrl.GetValue()  # or GetTime(), GetDate(), get_duration()
    event.Skip()
```

## Creating Custom Controls

Subclass `MaskedFieldsCtrl`:

```python
class MyDurationCtrl(MaskedFieldsCtrl):
    def __init__(self, parent, days=0, hours=0, minutes=0,
                 day_choices=None, hour_choices=None, minute_choices=None):
        elements = [
            ("day", days, day_choices),
            ("literal", _("d") + " "),
            ("hour", hours, hour_choices),
            ("literal", ":"),
            ("minute", minutes, minute_choices),
        ]
        super().__init__(parent, elements)

    def get_duration(self):
        return date.TimeDelta(
            days=self.get_field_value('day'),
            hours=self.get_field_value('hour'),
            minutes=self.get_field_value('minute')
        )

    def set_duration(self, duration):
        if duration is None:
            duration = date.TimeDelta()
        total = int(duration.total_seconds())
        days, remainder = divmod(total, 86400)
        hours, remainder = divmod(remainder, 3600)
        minutes = remainder // 60
        self.set_field_value('day', days)
        self.set_field_value('hour', hours)
        self.set_field_value('minute', minutes)
```

## Translation

Literal strings can use `_()` for translation:

```python
("literal", _("d") + " ")     # day suffix
("literal", " " + _("days") + " ")  # verbose
```

Add to `.po` files:
```
msgid "d"
msgstr "T"  # German: Tag
```

## Demo

```bash
python3 docs/scripts/datetime_controls_demo.py
```

## Technical Notes

### Module Structure

The module has these components:

- **Helper functions**: `get_text_ctrl_content_offset()` (system metrics for custom painting), `monthcalendarex()` (calendar grid generation)
- **Event types**: `EVT_POPUP_DISMISS`, `EVT_CHOICE_SELECTED`
- **Event classes**: `PopupDismissEvent`, `ChoiceSelectedEvent`
- **Popup classes**: `_PopupWindow` (base), `_ChoicesPopup` (dropdown), `_CalendarComboPopup` and `_TimeComboPopup` (the date and the time, each a `wx.ComboPopup`)
- **Field class**: `NumericField` (individual editable subfield)
- **Control classes**: `MaskedFieldsCtrl` (base), `DurationCtrl`, `DurationCtrlVerbose`, `TimeCtrl`, `TimeWithSecondsCtrl`, `TimeComboCtrl`, `DateCtrl`, `DateComboCustomCtrl`, `create_date_ctrl()` (a function), `DateTimeComboCtrl`

### Font Customization

Controls use `self.GetFont()` for rendering, allowing callers to customize the font:

```python
ctrl = DurationCtrl(parent, days=1, hours=2, minutes=30)
ctrl.SetFont(wx.Font(12, wx.FONTFAMILY_MODERN, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
```

### Custom Painting

The control uses `wx.EVT_PAINT` with `wx.PaintDC` for custom rendering. Each subfield and literal is positioned during `__init__` and stored in `_widgets` as `(item, x, y, w, h)` tuples.

### Theme Colours

Most colours are queried from `wx.SystemSettings` at paint time for live theme switching. Calendar-specific colours are configurable via **Edit > Preferences > Theme** with separate settings for light and dark modes.

**MaskedFieldsCtrl (date/time entry fields):**

| Element | Colour Source | Notes |
|---------|--------------|-------|
| Normal text | `SYS_COLOUR_WINDOWTEXT` | Both field values and literal separators |
| Focused field background | `DrawItemSelectionRect` | Native selection rendering |
| Focused field text | `SYS_COLOUR_HIGHLIGHTTEXT` | |
| Disabled "N/A" text | `SYS_COLOUR_GRAYTEXT` | Shown when checkbox unchecked |
| Read-only text | `SYS_COLOUR_GRAYTEXT` | Shown when `SetReadOnly(True)` |
| Border | `DrawTextCtrl` | Native border with focus/disabled flags |

**Calendar Popup (`_CalendarComboPopup`):**

| Element | Colour Source | Notes |
|---------|--------------|-------|
| Header text (month/year) | `SYS_COLOUR_WINDOWTEXT` | |
| Navigation arrows | `SYS_COLOUR_WINDOWTEXT` | Prev/next month, today button |
| Weekday header background | `calendar_light/dark.weekday_header_bg` | Configurable in Theme preferences |
| Weekday header foreground | `calendar_light/dark.weekday_header_fg` | Configurable in Theme preferences |
| Weekday day numbers | `SYS_COLOUR_WINDOWTEXT` | Mon-Fri |
| Weekend day numbers | `calendar_light/dark.weekend_day_fg` | Configurable in Theme preferences |
| Inactive days background | `SYS_COLOUR_BTNFACE` | Days outside min/max range (not hoverable) |
| Other month days background | `calendar_light/dark.other_month_bg` | Configurable in Theme preferences; `SYS_COLOUR_BTNFACE` with `other_month_bg_system` |
| Highlighted day background | `DrawItemSelectionRect` | Native selection (hover/keyboard), drawn on top of backgrounds |
| Highlighted day text | `SYS_COLOUR_HIGHLIGHTTEXT` | Works for both current and other-month days |
| Today border | `calendar_light/dark.today_border` | Configurable in Theme preferences |
| Popup border | `DrawTextCtrl` | With `CONTROL_FOCUSED` flag |

**Calendar Colour Defaults:**

| Setting | Light Mode | Dark Mode |
|---------|-----------|-----------|
| `weekday_header_bg` | (192, 192, 192) grey | (75, 75, 75) dark grey |
| `other_month_bg` | system (`other_month_bg_system`) | (55, 55, 55) dark grey |
| `weekday_header_fg` | (0, 0, 255) blue | (100, 160, 255) soft blue |
| `weekend_day_fg` | (255, 0, 0) red | (255, 100, 100) soft red |
| `today_border` | (255, 0, 0) red | (255, 100, 100) soft red |

### Native Theme Border

Controls use `wx.RendererNative.Get().DrawTextCtrl()` to draw borders matching the system theme:
- Rounded corners on modern themes
- Blue focus ring when control has focus
- Greyed background when disabled or read-only

Flags passed to the renderer:
- `wx.CONTROL_FOCUSED`: When control has focus (not in read-only mode)
- `wx.CONTROL_DISABLED`: When disabled or in read-only mode

### System Metrics for Cross-Platform Compatibility

The controls use `wx.SystemSettings.GetMetric()` to obtain system-specific spacing and padding values, ensuring native appearance across different operating systems and DPI settings.

**Key metrics used:**

| Metric | Purpose | Typical Values |
|--------|---------|----------------|
| `wx.SYS_EDGE_X` | Horizontal 3D border padding | 2px (Windows), varies by theme |
| `wx.SYS_EDGE_Y` | Vertical 3D border padding | 2px (Windows), varies by theme |
| `wx.SYS_BORDER_X` | Inner gap between border and content | 1px |
| `wx.SYS_BORDER_Y` | Inner gap between border and content | 1px |

**Total content offset:** Standard text controls have a visible gap between the border decoration and the content/selection area. This is achieved by combining both metrics:

```
contentOffset = SYS_EDGE + SYS_BORDER
```

**Usage pattern:**

The module provides a helper function `get_text_ctrl_content_offset()` that encapsulates the system metrics logic with proper fallbacks:

```python
from taskcoachlib.widgets.maskedtimectrl import get_text_ctrl_content_offset

# Get content offset for custom-painted controls
contentOffsetX, contentOffsetY = get_text_ctrl_content_offset()

# Draw content starting at (contentOffsetX, contentOffsetY)
# Content width = controlWidth - contentOffsetX * 2
```

**Internal implementation (in the helper function):**

```python
def get_text_ctrl_content_offset():
    # Border padding (3D edge for DrawTextCtrl)
    border_pad_x = wx.SystemSettings.GetMetric(wx.SYS_EDGE_X)
    border_pad_y = wx.SystemSettings.GetMetric(wx.SYS_EDGE_Y)
    if border_pad_x < 0:
        border_pad_x = 2  # Fallback if not supported
    if border_pad_y < 0:
        border_pad_y = 2

    # Inner gap between border and content (1px gap in standard controls)
    inner_gap_x = wx.SystemSettings.GetMetric(wx.SYS_BORDER_X)
    inner_gap_y = wx.SystemSettings.GetMetric(wx.SYS_BORDER_Y)
    if inner_gap_x < 0:
        inner_gap_x = 1
    if inner_gap_y < 0:
        inner_gap_y = 1

    return (border_pad_x + inner_gap_x, border_pad_y + inner_gap_y)
```

**Why this matters:**

1. **DPI Awareness**: System metrics scale automatically with display DPI
2. **Theme Consistency**: Values match the current OS theme
3. **Platform Independence**: Same code works across Windows, macOS, Linux
4. **Future Proofing**: New OS versions with different metrics handled automatically

**Other useful SystemSettings methods:**

```python
# Get system colors for native appearance
wx.SystemSettings.GetColour(wx.SYS_COLOUR_LISTBOX)      # List background
wx.SystemSettings.GetColour(wx.SYS_COLOUR_HIGHLIGHTTEXT) # Selected text
wx.SystemSettings.GetColour(wx.SYS_COLOUR_HIGHLIGHT)    # Selection background
wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)     # Disabled text
```

### Read-Only Mode

All `MaskedFieldsCtrl`-based controls support read-only mode:

```python
ctrl.SetReadOnly(True)   # Values visible but greyed, not editable
ctrl.SetReadOnly(False)  # Normal editable mode
ctrl.IsReadOnly()        # Check read-only state
```

In read-only mode:
- Values are displayed with system grey text color (`wx.SYS_COLOUR_GRAYTEXT`)
- Background uses native disabled styling
- Keyboard input is blocked (except Tab for navigation)
- Mouse clicks do not open dropdowns or calendar

### Focus Management

- `wx.WANTS_CHARS` style captures Tab and arrow keys before default processing
- `_has_focus` tracks whether control has system focus
- `_focus` tracks which subfield is currently selected
- `_focus_stamp` records when focus was gained to prevent popup on initial click
- `_returning_from_popup` flag preserves subfield focus after popup closes

### Popup Toggle Logic

The popup toggle uses timing thresholds to handle race conditions:
- `FOCUS_DELAY` (50ms): Prevents popup on initial focus click
- `POPUP_TOGGLE_DELAY` (200ms): Detects click-to-close toggle

When popup closes via deactivate (click outside), `_popup_dismissed_widget` and `_popup_dismissed_time` track which field's popup was just closed, preventing immediate reopen on the same click.

### Dropdown Width and Position

The dropdown width uses the field width as minimum, ensuring the popup is at least as wide as the field. The popup is centered horizontally below the field so numeric values align visually.

### Events from Popup

The popup fires two events:
- `EVT_CHOICE_SELECTED`: Enter key or click selection (confirms value)
- `EVT_POPUP_DISMISS`: Popup closed for any reason (Escape, click outside, selection)

### Sync Pattern: EVT_VALUE_CHANGED (DateTimeComboCtrl)

DateTimeComboCtrl uses `EVT_VALUE_CHANGED` for AttributeSync synchronization.
This single event fires on all value changes: checkbox toggle, date edit,
and time edit. The checkbox is an internal implementation detail — external
code never binds to `EVT_CHECKBOX`.

The text fields (subject, description, attachment location) still use
`EVT_KILL_FOCUS` for synchronization to batch typed edits.

**AttributeSync Usage:**

```python
self._planned_start_date_time_sync = attributesync.AttributeSync(
    "planned_start_date_time",
    self._planned_start_date_time_combo,
    planned_start_date_time,
    self.items,
    command.EditPlannedStartDateTimeCommand,
    widgets.EVT_VALUE_CHANGED,  # Fires on checkbox toggle AND date/time edits
    self.items[0].planned_start_date_time_changed_event_type(),
)
```

**Setters:**
- `SetTime(t)` - TimeCtrl, TimeWithSecondsCtrl, TimeComboCtrl
- `SetDate(d)` - DateCtrl, DateComboCustomCtrl
- `set_duration(d)` - DurationCtrl, DurationCtrlVerbose

**`validate_change()` for Field Validation:**

The `validate_change()` method is used for field-level validation (e.g., clamping day to valid range when month changes), not for event firing:

```python
def validate_change(self, field, value):
    """Validate date changes, adjusting day if needed for month/year changes."""
    year = self.get_field_value('year')
    month = self.get_field_value('month')
    day = self.get_field_value('date_day')
    max_day = calendar.monthrange(year, month)[1]
    if day > max_day:
        self.set_field_value('date_day', max_day)
    return value
```

### Refresh and Update for Visual Sync

After updating field values programmatically (e.g., from `AttributeSync.on_attribute_changed()`), both `Refresh()` and `Update()` are called:

```python
self.__observer.Refresh()  # Mark for repaint
self.__observer.Update()   # Force immediate repaint
```

`Update()` is necessary because `Refresh()` only schedules a repaint for the next event loop iteration. During synchronous change callbacks, this may not happen quickly enough, causing visual lag. `Update()` forces immediate processing of pending paint events.

### Sub-Control Stash Model

The sub-controls (the date control, TimeComboCtrl) are the stash for DateTimeComboCtrl. They
always hold a datetime value — they cannot be empty. When the checkbox is
unchecked, the sub-controls are hidden behind the "N/A" overlay but retain
their values. When the checkbox is checked, those same values become visible
and are returned by `GetValue()`. The checkbox is the gate; the sub-controls
are the stash.

At construction, the sub-controls are initialized with either:
- The domain value (`value` parameter), if the field is active (preset mode), or
- The preference-suggested datetime (`suggested_value` parameter), if the field
  is inactive (propose mode), or
- `datetime.now()` as a fallback

See [DATETIME_PRESETS.md](DATETIME_PRESETS.md) for how `suggested_value` is
computed from user preferences and passed at editor construction time
([Propose Mode](DATETIME_PRESETS.md#propose-mode),
[Suggested DateTime Computation](DATETIME_PRESETS.md#suggested-datetime-computation)).

The `suggested_value` constructor parameter is a one-time injection point.
Once the sub-controls are initialized, they are the single holder of the
datetime value regardless of checked/unchecked state. No separate stash
variable is needed for activate/deactivate cycles — the sub-controls
survive naturally.

**State Transition Event Contract:**

`activate_value()` and `deactivate_value()` toggle the checkbox, which changes
the widget's externally-visible value (`GetValue()` returns real datetime vs
domain sentinel). Every such toggle must fire `EVT_VALUE_CHANGED` — this is
the contract that keeps AttributeSync in sync with the widget.

- **`activate_value(value=None)`**: If `value` provided, write to sub-controls
  via `SetDate`/`SetTime`. Check checkbox. Fire `EVT_VALUE_CHANGED`.
- **`deactivate_value()`**: Uncheck checkbox. Fire `EVT_VALUE_CHANGED`.
  Sub-controls retain their values (they are the stash).

**Why explicit event firing is needed:**

The sub-controls send nothing when `SetDate`/`SetTime` are called, and a
checkbox toggle alone produces no sub-control event either, so the state
transition methods must fire explicitly. An event that brings no new value
is harmless: AttributeSync's same-value guard drops it.

**User click path:** `_on_checkbox_changed` → `activate_value()`/`deactivate_value()`
→ event fires from within the method.

**Programmatic path:** Editor calls `activate_value()`/`deactivate_value()`
directly. Same event contract — the widget is self-contained.

## Wayland

### Problem

On Wayland, the dropdown popup of a duration's fields (`_ChoicesPopup`) appears at screen center instead of below its parent control. This is because:

- `_PopupWindow` uses `wx.Dialog` which maps to **xdg_toplevel** on Wayland
- Wayland does not allow apps to position xdg_toplevel windows
- `ClientToScreen()` returns wrong coordinates (often 0,0)
- `Move()` / `SetPosition()` is silently ignored by the compositor

Works correctly on X11 because X11 allows absolute screen positioning.

### Why GDK_BACKEND=x11 Is Not Viable

Forcing `GDK_BACKEND=x11` to run under XWayland is **NOT** a viable or sustainable solution:

- Requires user intervention (environment variable or wrapper script)
- Loses Wayland-native benefits (fractional scaling, gesture support, security)
- XWayland is a compatibility shim, not a target platform
- Not discoverable — users won't know why popups are misplaced
- Doesn't fix the root cause

### Not Done: wx.PopupWindow on Wayland

`wx.PopupWindow` maps to **xdg_popup** on Wayland, which compositors DO position relative to their parent window. `_PopupWindow` does not use it: it is a `wx.Dialog` on every platform, so the problem above remains for `_ChoicesPopup`. The calendar and the time picker are not concerned: `wx.ComboCtrl` opens them.

The GTK3 caret visibility bug (wxWidgets #18261) that affects `wx.PopupTransientWindow` would not apply: `_ChoicesPopup` is a custom-painted list (no text input).

## 2026-Jan Refactor: ComboCtrl Integration

### Motivation

The original date control used `_PopupWindow` (wx.Dialog) for its calendar popup, which cannot be positioned on Wayland (xdg_toplevel ignores Move()/SetPosition()). Custom dropdown buttons using `RendererNative.DrawComboBoxDropButton()` are also invisible on Wayland.

### Approach

Use `wx.ComboCtrl` which provides a **native dropdown button** and manages popup positioning natively (including Wayland-safe xdg_popup). The inner date field is a clean `MaskedFieldsCtrl` subclass with all popup/frame logic removed.

### Key Classes

**`DateCtrl(MaskedFieldsCtrl)`** — Clean date control for embedding inside a ComboCtrl:
- No calendar popup, no frame drawing (`_draw_frame=False`), no field dropdown popups
- F4/Enter delegates to parent ComboCtrl.Popup()
- Click only changes subfield focus (no popup toggle)
- Custom `_on_paint` using `IsThisEnabled()` (own state) so parent ComboCtrl's disabled state for read-only mode shows greyed values, not "N/A"
- Same date validation, GetDate/SetDate, locale-aware format as DateComboCustomCtrl

**`_FieldsComboCtrl(wx.ComboCtrl)`** — ComboCtrl wrapper around masked fields (`_EmbeddedFieldsMixin`), the base of `DateComboCustomCtrl` (around `DateCtrl`) and `TimeComboCtrl`:
- Native dropdown button and popup management
- `_CalendarComboPopup` or `_TimeComboPopup` for the dropdown
- `SetReadOnly(True)` disables the ComboCtrl (greys button) + sets inner control read-only
- `Enable(False)` disables both ComboCtrl and inner control (shows "N/A")
- `has_open_popup()` — public API using `IsPopupShown()`
- `Bind()` override forwards UI events (EVT_KEY_DOWN, EVT_KILL_FOCUS, EVT_SET_FOCUS) to inner control
- Focus redirection from ComboCtrl's text control to the fields

**`create_date_ctrl()`**: function returning the platform-appropriate date combo:
- Windows: `_NativeDateCtrl` (native `wx.adv.DatePickerCtrl` wrapper)
- Elsewhere (Linux, macOS): `DateComboCustomCtrl`

**`DateTimeComboCtrl(wx.EvtHandler)`** — Composite date/time control:
- Inherits from `wx.EvtHandler` so it can host event handlers directly
- Composes checkbox + `create_date_ctrl()`'s control + `TimeComboCtrl`
- Owns the change event: fires `EVT_VALUE_CHANGED` on sub-control blur
  and from `activate_value()`/`deactivate_value()`
- Traps and drops sub-control `EVT_VALUE_CHANGED`
- See [DateTimeComboCtrl Event Ownership](#datetimecomboctrl-event-ownership)

**DateTimeComboCtrl States:**

| State | Visual | Entered Via |
|-------|--------|------------|
| **Active + Editable** | Checkbox checked/enabled, fields editable | `activate_value()`, `SetEditable()` |
| **Inactive** | Checkbox unchecked/enabled, fields show "N/A" | `deactivate_value()`, construct with `value=None` |
| **Active + Read-only** | Checkbox checked/disabled, fields greyed | `SetReadOnly()` |

**DateTimeComboCtrl State Transition Methods:**

| Method | Effect | Duration Calc Ref |
|--------|--------|-------------------|
| `activate_value(value=None)` | Inactive → Active. If `value` provided, writes to sub-controls. Checks checkbox. Fires `EVT_VALUE_CHANGED`. See [Sub-Control Stash Model](#sub-control-stash-model). | Steps 2.2, 3.2 |
| `deactivate_value()` | Active → Inactive. Unchecks checkbox. Sub-controls retain values (they are the stash). Fires `EVT_VALUE_CHANGED`. See [Sub-Control Stash Model](#sub-control-stash-model). | Steps 2.6.2, 3.6.2 |
| `SetEditable()` | Make combo editable (no args) | UI Field States |
| `SetReadOnly()` | Make combo read-only (no args) | UI Field States |
| `hide_check_box()` | Hide checkbox for always-active controls | Effort start |

**DateTimeComboCtrl State Query Methods:**

| Method | Returns |
|--------|---------|
| `IsActive()` | True if control has an active value (non-null) |
| `IsEditable()` | True if editable (not read-only) |
| `IsReadOnly()` | True if read-only |

**DateTimeComboCtrl Value Access:**

| Method | Type |
|--------|------|
| `GetValue()` / `SetValue()` | `date.DateTime` (domain-compatible for AttributeSync). `SetValue` routes through `activate_value`/`deactivate_value`. Unchecked is `date.DateTime()`, the latest date: "not set" ([ATTRIBUTE_PATTERN.md](ATTRIBUTE_PATTERN.md#dates-not-set-is-the-latest-date)). |
| `GetDateTime()` | `datetime.datetime` or `None` (read-only) |
| `GetDate()` | `datetime.date` (read-only) |
| `GetTime()` | `datetime.time` (read-only) |

**DateTimeComboCtrl Layout Accessors** (for sizer arrangement, not state logic):

| Method | Returns |
|--------|---------|
| `get_check_box()` | `wx.CheckBox` |
| `get_date_ctrl()` | `DateComboCustomCtrl`, on Windows `_NativeDateCtrl` |
| `get_time_ctrl()` | `TimeComboCtrl` |
| `create_row_panel(parent)` | `wx.Panel` with all three arranged horizontally |

**`_CalendarComboPopup(wx.ComboPopup)`** — Adapter wrapping the custom-painted calendar:
- `Create()` — creates interior panel, binds paint/mouse/key events
- `GetAdjustedSize()` — returns calendar dimensions
- `GetStringValue()` — returns selected date as ISO string
- `OnPopup()` — syncs selection from parent DateComboCustomCtrl
- Duck-typed `_get_date_combo_custom_ctrl()` finds parent via `hasattr` checks

### Focus Management in DateComboCustomCtrl

The ComboCtrl's internal text control is hidden behind the overlaid `DateCtrl`. DateComboCustomCtrl handles this by:

1. **Focus redirection**: `EVT_SET_FOCUS` on the ComboCtrl's text control redirects focus to the inner DateCtrl, with a `_redirecting_focus` guard to prevent recursion.
2. **Text interception**: `EVT_TEXT` handler clears any text the ComboCtrl auto-inserts.
3. **Post-selection focus**: After calendar date selection, focus moves to inner DateCtrl via `patterns.later.soon` ([DEFERRED_CALLS.md](DEFERRED_CALLS.md)).

### Wiring

`__init__.py` exports:
- `DateCtrl`
- `DateComboCustomCtrl`
- `create_date_ctrl()` (a function)
- `DateTimeComboCtrl`

### Demo

Interactive demo showing all controls (duration, time, date, datetime combos)
with various configurations. Run from the project root:

```
python3 docs/scripts/datetime_controls_demo.py
```

## Platform-Specific Date Control: Native Windows, Custom Elsewhere

TaskCoach requires two capabilities from a date picker control:

1. **Masked input** — day, month, and year are independently navigable and
   editable subfields (arrow keys move between fields, typing replaces the
   focused field). This prevents invalid freeform text entry and provides a
   consistent editing experience.
2. **Format override** — the display order and separator must match the user's
   chosen format (e.g. `YMD-`, `DMY/`, `MDY.`) from Preferences → Regional,
   not just the OS locale default.

`create_date_ctrl()` selects the implementation per platform based on whether
the native control satisfies both requirements:

| Platform | Native Control         | Masked Input | Format Override        | Router Returns          |
|----------|------------------------|--------------|------------------------|-------------------------|
| Windows  | Win32 Date-Time Picker | Yes          | Yes (`DTM_SETFORMATW`) | `_NativeDateCtrl`       |
| Linux    | GTK date entry         | No           | No                     | `DateComboCustomCtrl`   |
| macOS    | NSDatePicker           | Yes          | No (wxWidgets #9888)   | `DateComboCustomCtrl`   |

On **Linux**, `wx.adv.DatePickerCtrl` wraps a GTK widget that is a plain text
entry with a dropdown calendar — not a masked control. There is no GTK API to
set a custom date display format. Neither requirement is met, so Linux uses the
custom ComboCtrl + `DateCtrl` architecture.

On **Windows**, the native Win32 Date-Time Picker is already masked (each
subfield is independently selectable and editable) and supports
`DTM_SETFORMATW` for arbitrary format strings. Both requirements are met, and
the native control also fixes the rendering and focus problems that
`DateComboCustomCtrl` has on Windows (see below).

On **macOS**, `NSDatePicker` is masked but wxPython does not expose its format
API, and wxWidgets hardcodes MM/DD/YYYY regardless of locale. Only one
requirement is met, so macOS uses the custom control.

### Windows — Native DatePickerCtrl with DTM_SETFORMAT

**Problem:** On Windows, `DateCtrl` (a custom-painted `wx.Panel`)
inside the `wx.ComboCtrl` renders as a white box with no visible date text.
The panel's background painting conflicts with the ComboCtrl's native text
area. Tab navigation also breaks due to the focus redirection between the
ComboCtrl's internal text control and the inner panel (see
[Focus Management in DateComboCustomCtrl](#focus-management-in-datecombocustomctrl)).

**Solution:** On Windows, `create_date_ctrl()` returns a native `wx.adv.DatePickerCtrl` (the
Win32 Date-Time Picker control) instead of the ComboCtrl + `DateCtrl`
approach. This provides correct rendering, native keyboard navigation, and
accessibility out of the box.

**Format override:** The native Win32 Date-Time Picker supports the
`DTM_SETFORMATW` message (`0x1032`) to set an arbitrary display format at any
time. This is sent via `ctypes.windll.user32.SendMessageW`. The app's format
codes (see [Locale and Date Format Settings](#locale-and-date-format-settings))
are converted to Win32 date format tokens:

| App Format Code | Win32 Format String | Display |
|-----------------|--------------------:|---------|
| `"YMD-"` | `yyyy-MM-dd` | 2026-01-18 |
| `"YMD/"` | `yyyy/MM/dd` | 2026/01/18 |
| `"MDY/"` | `MM/dd/yyyy` | 01/18/2026 |
| `"DMY/"` | `dd/MM/yyyy` | 18/01/2026 |
| `"DMY."` | `dd.MM.yyyy` | 18.01.2026 |
| `""` (auto) | Detected from locale | varies |

**Which format:** the one given (the Preferences preview), else the
date format of Preferences as at start, as the lists show dates.
Until 2.0.3.4 an editor's date field was given none and showed
Windows' own format, whatever Preferences said
([#484](https://github.com/taskcoach/taskcoach/issues/484)).

**Live update:** `set_date_format(date_format)` re-sends `DTM_SETFORMATW` — the
native control updates instantly without needing to destroy/recreate.

### macOS — Custom Control (No Native Format Override)

`wx.adv.DatePickerCtrl` on macOS wraps `NSDatePicker`, which is a
segmented/masked control (each date component is independently editable with
stepper arrows). However:

- wxPython does not expose `NSDatePicker.dateFormatter` — there is no way to
  set a custom format without adding a PyObjC dependency.
- [wxWidgets #9888](https://github.com/wxWidgets/wxWidgets/issues/9888) (open
  since 2008) — the macOS `DatePickerCtrl` ignores the system locale and
  hardcodes MM/DD/YYYY.

Therefore macOS continues using `DateComboCustomCtrl` (the ComboCtrl +
`DateCtrl` architecture documented in [Key Classes](#key-classes)),
which correctly respects the app's format settings.

### Architecture — Factory Function

`create_date_ctrl()` is a function that returns the appropriate implementation
for the current platform:

- **Windows** (`wx.Platform == '__WXMSW__'`): `_NativeDateCtrl` — wraps
  `wx.adv.DatePickerCtrl` with `DTM_SETFORMATW` for format control.
- **Elsewhere** (Linux, macOS): `DateComboCustomCtrl` — the ComboCtrl +
  `DateCtrl` architecture.

Both implementations expose the same public API:

| Method | Description |
|--------|-------------|
| `GetDate()` | Returns `datetime.date` |
| `SetDate(d)` | Sets date (`datetime.date`; Linux and macOS: `None` → today) |
| `SetReadOnly(bool)` | Grey values, block editing |
| `IsReadOnly()` | Query read-only state |
| `has_open_popup()` | Whether calendar popup is open (Windows: always False, it cannot be asked) |
| `dismiss_popup()` | Close any open popup (Windows: does nothing) |
| `Enable(bool)` | Enable/disable (shows "N/A" when disabled) |
| `SetFocus()` | Move focus to the control |
| `Bind(evt, handler)` | Event binding with forwarding |

**Event bridging:** The Windows native wrapper translates
`wx.adv.EVT_DATE_CHANGED` from the native picker into the app's
`EVT_VALUE_CHANGED` (see [Events](#events)), for code that binds the date
control itself. `DateTimeComboCtrl` drops it, as every sub-control's, and
commits when the focus leaves the picker.

### Preferences Demo Live Update

The Preferences → Regional date format preview (in `preferences.py`
`_rebuild_demo_date_ctrl()`) destroys and recreates the date control
on every platform, with the new field order and separator and today's date.
On Windows, `_NativeDateCtrl.set_date_format()` could update the native control
in place via `DTM_SETFORMATW`.
