# DateTime Presets and Proposed Dates

Default date/time values for new tasks, configured in Preferences.

## Index

- [TODO](#todo)
- [Overview](#overview)
- [Preference Setting Format](#preference-setting-format)
- [Preset Mode](#preset-mode)
  - [Flow](#flow)
  - [Constructor Bypass Problem](#constructor-bypass-problem)
  - [Completion Date Preset](#completion-date-preset)
  - [Reminder Preset](#reminder-preset)
- [Propose Mode](#propose-mode)
  - [Old Behavior (DateTimeEntry)](#old-behavior-datetimeentry)
  - [Initial Bug (DateTimeComboCtrl)](#initial-bug-datetimecomboctrl)
  - [Fix](#fix)
- [Duration Mode Interaction](#duration-mode-interaction)
- [Suggested DateTime Computation](#suggested-datetime-computation)
- [Reminder Scheduling on Load](#reminder-scheduling-on-load)
- [Related Documentation](#related-documentation)

---

## TODO

1. **Unify preset and propose paths through the Attribute model or
   DateTimeComboCtrl public API.** Currently, preset mode writes directly to
   the Task constructor kwargs (`TaskNew.do_command()` in `uicommand.py`), bypassing both
   the Attribute setter/callback chain and the editor widget API. Propose
   mode relies on the editor widget to pre-fill a display value. These two
   paths should be consolidated so that both modes go through the same
   public interface — either:
   - The Attribute model (setter + callback), so all domain invariants
     (recurrence, reminder clearing, child completion) fire correctly; or
   - A new `DateTimeComboCtrl` method such as
     `activate_value(value, proposed=True)` + `deactivate_value()`, where
     `proposed=True` means: set the internal display value and mark the
     checkbox checked, but flag the value as "proposed" so the editor
     knows whether the user has explicitly confirmed it.
   This would eliminate the split between `uicommand.py` (preset) and
   `editor.py` (propose) and ensure domain invariants are always enforced.

4. **Duration mode interaction with presets needs resolution.** New tasks
   start in Implicit mode for legacy and preset/propose compatibility
   reasons (see DURATION_CALCULATIONS.md "Logic Flow" note). Implicit
   mode keeps both fields independently editable, avoiding conflicts
   with preset/propose values. However, if a duration mode preference
   is ever added, the interaction must be carefully designed. See
   [Duration Mode Interaction](#duration-mode-interaction).

---

## Overview

When creating a new task, each date field (planned start, due date, actual
start, completion, reminder) can be pre-filled based on user preferences.
There are two modes:

| Mode | Checkbox State | Value Persisted | Where Applied |
|------|---------------|----------------|---------------|
| **Preset** | Checked | Yes — on the domain object at creation | Where the task is created (before editor opens) |
| **Propose** | Unchecked | No — display hint only, hidden behind "N/A" | Editor widget (when editor opens) |

Both modes compute the same datetime using `task.Task.suggested_date_time()`.
The mode only controls where and how the value is applied.

---

## Preference Setting Format

Settings are stored in `TaskCoach.ini` under `[view]`:

```ini
defaultplannedstartdatetime = propose_today_currenttime
defaultduedatetime = propose_tomorrow_endofworkingday
defaultactualstartdatetime = propose_today_currenttime
defaultcompletiondatetime = propose_today_currenttime
defaultreminderdatetime = propose_tomorrow_startofworkingday
```

Format: `{preset|propose}_{day}_{time}`

**Day options:** `today`, `tomorrow`, `dayaftertomorrow`, `nextfriday`, `nextmonday`

**Time options:** `startofday`, `startofworkingday`, `currenttime`, `endofworkingday`, `endofday`

The prefix (`preset` or `propose`) determines the mode. The `suggested_date_time()`
method strips the prefix (`dummy_prefix`) and computes the
same datetime regardless of mode.

**File:** `taskcoachlib/config/defaults.py`

**Preferences UI:** `TaskDatesPage` in `taskcoachlib/gui/dialog/preferences.py`

The preferences UI help text explains the distinction:

> New tasks start with "Preset" dates and times filled in and checked.
> "Proposed" dates and times are filled in, but not checked.

Note: Completion date only supports propose mode (`[check_choices[1]]` in
`TaskDatesPage`).

---

## Preset Mode

### Flow

When the preference starts with `"preset"`:

1. **Task creation** (`TaskNew.do_command()` in `uicommand.py`; the same in
   `new_sub_item_command()` in `viewer/task.py` for a subtask and in
   `_add_attachments()` in `viewer/mixin.py` for a drop):
   ```python
   def do_command(self, event, show=True):
       kwargs = self.task_keywords.copy()
       if self.__should_preset_planned_start_date_time():
           kwargs["planned_start_date_time"] = (
               task.Task.suggested_planned_start_date_time()
           )
       if self.__should_preset_due_date_time():
           kwargs["due_date_time"] = task.Task.suggested_due_date_time()
       # ... same for the actual start, the completion and the reminder
       new_task_command = command.NewTaskCommand(self.task_list, ..., **kwargs)
   ```

2. **Task constructor** (`task.py:84-89`): The value is stored directly
   in the Attribute via `Attribute.__init__()`, NOT via `.set()`.

3. **Editor opens**: Reads from domain object. Value is non-None, so
   `DateTimeComboCtrl` is constructed with `value=datetime`, checkbox starts
   checked, fields show the preset datetime.

### Constructor Bypass Problem

`Attribute.__init__()` stores the value but does **NOT** fire the callback.
Callbacks only fire on `Attribute.set()`. This means any business logic in
the `_on_*_changed` callback is skipped when the constructor sets a value.

For most date fields this is harmless. The callbacks for planned start,
due date, and actual start update the status, which the constructor
computes itself, and send change events, which happen separately during
task creation. In Implicit mode those of planned start and due date also
set the planned duration; after a preset of both, the editor sets it.

For the **reminder**, the callback's event is bypassed (below).

### Completion Date Preset

None: a completion date is only proposed. Were it preset through the
constructor, a new task would be completed without the completion's
side effects (recurrence, children, parent, tracking). Preferences
has offered only Propose for it since release 1.3 (2011-07-26, "More
options for default task date and times"), so the code does not apply
one, **ruled by designer 2026-09-29**: only what the interface offers
is supported.

### Reminder Preset

See also [REMINDERS.md](REMINDERS.md) for the reminder popup, sound
playback, and snooze configuration.

When `reminder` is passed to the Task constructor, `set_reminder()` is not
called, so the `reminder_changed_event_type` event is not fired.

This is **not a problem**: the master timer list takes the new task's
reminder second from the task list's add event (`_on_tasks_added`, via
`timer_seconds()`), and the pass calls `task.process_reminder()` at
that second (see [SCHEDULERS.md](SCHEDULERS.md#the-master-timer-list)),
which reads `task.reminder()` directly.

---

## Propose Mode

### Old Behavior (DateTimeEntry)

The old `DateTimeEntry` control (removed in the DateTimeComboCtrl refactor)
accepted a `suggestedDateTime` parameter:

```python
class DateTimeEntry(widgets.DateTimeCtrl):
    def __init__(self, parent, ..., suggestedDateTime=None, ...):
        if initialDateTime == date.DateTime() and suggestedDateTime:
            self.setSuggested(suggestedDateTime)
        else:
            self.SetValue(initialDateTime)

    def setSuggested(self, suggestedDateTime):
        super().SetValue(suggestedDateTime)  # Pre-fill display fields
        super().SetNone()                    # Uncheck (shows "N/A", hides values)
```

The old editor computed and passed the suggested datetime:

```python
# editor.py (old addDateEntry, ~line 1512)
suggestedDateTime = getattr(self.items[0], "suggestedDueDateTime")()
dateTimeEntry = entry.DateTimeEntry(..., suggestedDateTime=suggestedDateTime, ...)
```

Result: The display fields showed the suggested datetime (hidden behind
"N/A"), and when the user checked the checkbox, the suggested value appeared.
The value was **never persisted** until the user checked the box and the
editor committed it through a command.

### Initial Bug (DateTimeComboCtrl)

`DateTimeComboCtrl` was originally created without suggested datetime support.
When `value=None` (propose mode), the constructor defaulted to
`datetime.now()`, ignoring the user's preference setting entirely.

### Fix

**Done.** `suggested_value` parameter added to `DateTimeComboCtrl.__init__()`.
The editor passes the preference-computed datetime at construction time:

```python
def __init__(self, parent, value=None, suggested_value=None, ...):
    ...
    display_value = value if value is not None else (suggested_value or datetime.datetime.now())
```

The sub-controls are initialized with the suggested datetime and hold it
while the checkbox is unchecked. When the task has the date, preset
or its own, `value` is non-None and `suggested_value` is ignored:
unchecked and checked again, the task's date comes back, as in 1.x.
From 2.0.1.59 to 2.0.3.13 the control kept the suggested date and
wrote it over the task's own.

For how the sub-controls serve as the stash for DateTimeComboCtrl (retaining
the proposed value through activate/deactivate cycles), see
[DATETIME_CONTROLS.md — Sub-Control Stash Model](DATETIME_CONTROLS.md#sub-control-stash-model).

**Editor construction sites** (`taskcoachlib/gui/dialog/editor.py`):

| Date Field | suggested_value |
|-----------|---------------|
| Planned start | `task.Task.suggested_planned_start_date_time()` |
| Due date | `task.Task.suggested_due_date_time()` |
| Actual start | `task.Task.suggested_actual_start_date_time()` |
| Completion | `task.Task.suggested_completion_date_time()` |
| Reminder | `task.Task.suggested_reminder_date_time()` |

---

## Duration Mode Interaction

New tasks start in **Implicit** duration mode (see DURATION_CALCULATIONS.md
"Logic Flow" note). This is intentional: Implicit mode keeps both start
and due fields independently editable, so preset and propose values can
be applied to either field without conflict.

If the default were Automatic mode instead, it would immediately resolve
to adjdue or adjstart when a date is checked, making the other field
read-only and overriding its preset/propose value:

| Start Setting | Due Setting | Automatic Would Resolve To | Problem |
|--------------|------------|---------------------------|---------|
| Preset | Preset | adjdue (start first) | Due preset overwritten by start+duration calc |
| Preset | Propose | adjdue | Due is read-only — propose value unreachable |
| Propose | Preset | adjstart | Start is read-only — propose value unreachable |
| Propose | Propose | stays Automatic | No conflict — both fields editable until user checks one |

Implicit mode avoids all of these problems. Both fields remain editable
regardless of the preset/propose combination.

If a duration mode preference is ever added, these interactions must be
carefully designed — the chosen mode must be compatible with the
preset/propose settings, or the mode must be forced to implicit when
presets are active.

---

## Suggested DateTime Computation

The `suggested_date_time()` classmethod computes a datetime from the preference
setting and `now()`. It is called at dialog open time (propose mode) or at
task creation time (preset mode).

**File:** `taskcoachlib/domain/task/task.py`

```python
@classmethod
def suggested_date_time(cls, default_date_time_setting, now=date.Now):
    default_date_time = settings.get("view", default_date_time_setting)
    dummy_prefix, default_date, default_time = default_date_time.split("_")
    date_time = now()
    # Apply day offset: today, tomorrow, dayaftertomorrow, nextfriday, nextmonday
    # Apply time: startofday, startofworkingday, currenttime, endofworkingday, endofday
    ...
```

Key points:
- Always computed from `now()` at call time — "tomorrow" means tomorrow
  from when the method is called, not relative to task creation date
- The `dummy_prefix` is the mode (`preset`/`propose`) — discarded here
- Working day hours come from `efforthourstart` / `efforthourend` settings

Convenience classmethods:
- `suggested_planned_start_date_time()` → reads `defaultplannedstartdatetime`
- `suggested_due_date_time()` → reads `defaultduedatetime`
- `suggested_actual_start_date_time()` → reads `defaultactualstartdatetime`
- `suggested_completion_date_time()` → reads `defaultcompletiondatetime`
- `suggested_reminder_date_time()` → reads `defaultreminderdatetime`

---

## Reminder Scheduling on Load

When a `.tsk` file is loaded, tasks are reconstructed via `__init__` with
reminder values from XML. The constructor creates the reminder `Attribute`
with that value (not through `set_reminder()`), so no event fires.

The master timer list takes loaded tasks' reminder seconds from the task
list's add event instead, as for a [preset reminder](#reminder-preset)
(see
[MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#what-changes-the-master-timer-list)).

---

## Related Documentation

- [DATETIME_CONTROLS.md](DATETIME_CONTROLS.md) — DateTimeComboCtrl widget API,
  `activate_value()`/`deactivate_value()`, suggested datetime old behavior
  reference
- [ATTRIBUTE_PATTERN.md](ATTRIBUTE_PATTERN.md) — Attribute model, setter/callback
  pattern, constructor vs `.set()` behavior, three-layer relationship
- [DURATION_CALCULATIONS.md](DURATION_CALCULATIONS.md) — Duration modes,
  starting state documentation ("Start: Implicit mode")
- [PERSISTENCE_XML.md](PERSISTENCE_XML.md): XML writer/reader, the
  defaults
