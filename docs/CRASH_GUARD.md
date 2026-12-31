# Crash Guard System

## Table of Contents

1. [Overview](#overview)
2. [The Problem](#the-problem)
3. [Guards](#guards)
4. [Log Output](#log-output)
5. [Stale Wrappers of wx's Own Windows](#stale-wrappers-of-wxs-own-windows)
6. [Event Handlers That Are Not Windows](#event-handlers-that-are-not-windows)
7. [Debugging a Segfault](#debugging-a-segfault)
8. [Key Files](#key-files)

---

## Overview

Task Coach uses wxPython, which wraps C++ widgets. When Python holds a reference to a wx object whose C++ counterpart has been destroyed, calling any method on it causes a segfault. This commonly happens with `wx.CallAfter`: a callback is scheduled, but the target widget is destroyed before the callback fires. The same class of crash happens without any Python involvement when a `wx.Timer` is still running after its owner window has been destroyed: the timer keeps a raw C++ pointer to the owner and delivers the next tick into freed memory.

The crash guard system prevents these segfaults and logs diagnostic information when they would have occurred.

Since 2026-09-29 the app's own deferred calls go through `patterns.later`, which cannot reach a deleted window ([DEFERRED_CALLS.md](DEFERRED_CALLS.md)); the guards below remain for bundled and system library code (AUI, the tree list, the calendar), which still uses `wx.CallAfter` and `wx.Timer` directly.

The crash guard is one of the runtime patches listed in [THIRD_PARTY_CODE.md](THIRD_PARTY_CODE.md#runtime-patches).

---

## The Problem

wxPython segfaults from deleted C++ objects are:
- **Intermittent** — depend on timing between event dispatch, widget destruction, and deferred callbacks
- **Untraceable at C++ level** — Python's `faulthandler` can only show frames up to `wx.MainLoop`, not the actual C++ crash site
- **Silent** — without guards, the app simply dies with no useful information

Common triggers:
- `wx.CallAfter(widget.method)` where the widget is destroyed before the callback runs
- `wx.Timer(window)` still running when `window` is destroyed, for example a timer (re)started by an event that is processed after the window's close handler already stopped it. No Python code runs when the tick arrives, so the only trace is a native crash with `MainLoop` as the only Python frame
- Event handlers firing on widgets that are being or have been closed (AUI panes, dialogs)
- Publisher observers referencing destroyed widgets (a window's own observers are removed when it is destroyed)
- HyperTreeList operations (`GetItemPyData`, `GetSelections`) on deleted tree items

---

## Guards

### 1. wx.CallAfter Wrapper (`monkeypatches.py`)

A global monkey-patch replaces `wx.CallAfter` with a guarded version. When the callback is a bound method on a `wx.Object`:

- The scheduling call stack is captured at `CallAfter` time
- Before executing the callback, `bool(obj)` is checked — returns `False` if the C++ object is deleted
- If the object is dead, the call is skipped and a `[CRASH_GUARD]` message is logged with the original scheduling traceback
- `RuntimeError` from deleted C++ objects is also caught as a fallback

Non-wx callbacks pass through with zero overhead.

### 2. wx.Timer Owner Guard (`monkeypatches.py`)

`wx.Timer.Start`, `StartOnce` and `SetOwner` are patched. When a timer whose owner is a `wx.Window` is started:

- The call stack of the `Start()` caller is recorded (source lines are only looked up if the stack is logged, so the cost per start is small)
- The owner is watched with `EVT_WINDOW_DESTROY`, holding only a weak reference to the timer so timer lifetimes are unchanged
- When the owner is destroyed, the timer is moved to a harmless sink owner. wx runs later-bound handlers first, so the owner's own destroy handler may still stop the timer after the guard; only a tick that actually reaches the sink stops the timer and logs a `[CRASH_GUARD]` message with the stack the timer was last started from
- A later `Start()` on a timer whose owner was destroyed is refused and logged with the current stack; `SetOwner()` clears that state

Without this guard the crash happens entirely in C++, so neither the `wx.CallAfter` guard nor `OnExceptionInMainLoop` sees it, and `faulthandler` shows only `MainLoop`. Timers whose owner is not a window (`wx.CallLater`, `wx.PyTimer`, timers owned by a plain `wx.EvtHandler`) pass through unchanged.

### 3. OnExceptionInMainLoop (`application.py`, `wxApp`)

Catches any unhandled Python exception that occurs during wx event dispatch. Logs the full traceback with a `[CRASH_GUARD]` prefix and returns `True` to continue running. Without this, some exceptions during event handling are silently swallowed by wx.

### 4. faulthandler (`taskcoach.py`)

Enabled at startup with `all_threads=True`. Produces Python-level stack traces on hard crashes (SIGSEGV, SIGBUS). This is the last line of defense — if a segfault gets past the guards, faulthandler at least shows which Python code was executing.

### 5. An Editor That Fails to Build (`gui/dialog/editor.py`)

An error raised while an editor is built would leave it half made and
hidden: never shown, its pages still subscribed to the items, and on
macOS, where the app has no console, nothing would tell the user
(#487). `Editor.__init__` closes it at once (its subscriptions end, it
is hidden and destroyed as on a close), logs the traceback
(`[EDITOR]`) and shows the error in a message, then raises again so
the caller never shows it.

### 6. Display Lookups (`tools/wxhelper.py`)

`wx.Display(wx.NOT_FOUND)` crashes natively: it indexes past the
displays it holds. The description popup asked for the display at the
pointer plus (20, 10), on no display near the right or bottom edge of
the last one. On macOS wx also asserts for a mirrored display, and a
display asleep can report an empty work area. Every lookup goes
through `display_index()` (wx.NOT_FOUND for none, or for an
assertion), `work_area()` (the primary display's for none, the whole
display for an empty work area) and `centre()` (`CentreOnParent`, its
assertion caught); `DisplayLookupTest` fails on a lookup made
elsewhere.

### 7. The Mouse Taken Mid-Drag (`EVT_MOUSE_CAPTURE_LOST`)

A window holding the mouse for a drag loses it when another window
takes it: Alt+Tab, a reminder shown. wx tells it with
`EVT_MOUSE_CAPTURE_LOST` and raises if it is not handled
(`src/common/wincmn.cpp`); a later `ReleaseMouse()` without the mouse
raises again. The calendar's event drag (`widgets/wxevents.py`) and
its period width drag (`wxSchedulerPaint.py`) raised before they
reset, so they went on following the mouse. Each window that takes
the mouse ends its drag on that event and releases only while
`HasCapture()`; `test_mouse_capture.py` fails on a file that captures the
mouse without handling it.

---

## Log Output

All guard messages use the `CRASH_GUARD` prefix via `log_step()` (see `taskcoachlib/meta/debug.py`).

### Blocked CallAfter to destroyed object:
```
[16:30:45.123] [CRASH_GUARD] Blocked CallAfter to destroyed object: TreeListCtrl.DoResize
[16:30:45.123] [CRASH_GUARD] Originally scheduled from:
[16:30:45.123] [CRASH_GUARD]   File "taskcoachlib/widgets/autowidth.py", line 64, in onResize
[16:30:45.123] [CRASH_GUARD]     wx.CallAfter(self.DoResize)
```

### RuntimeError caught during callback:
```
[16:30:45.125] [CRASH_GUARD] RuntimeError calling TreeListCtrl.DoResize: wrapped C/C++ object has been deleted
[16:30:45.125] [CRASH_GUARD] Originally scheduled from:
[16:30:45.125] [CRASH_GUARD]   File "taskcoachlib/widgets/autowidth.py", line 64, in onResize
[16:30:45.125] [CRASH_GUARD]     wx.CallAfter(self.DoResize)
```

### Timer still running after its owner window was destroyed:
```
[00:21:21.826] [CRASH_GUARD] Stopped timer still running after its owner window was destroyed: owner=EffortEditBook timer_id=844
[00:21:21.826] [CRASH_GUARD] Without this guard this tick would have been dispatched to the freed owner (native crash).
[00:21:21.826] [CRASH_GUARD] Timer was last started from:
...
[00:21:21.826] [CRASH_GUARD]     File ".../wx/core.py", line 2262, in MainLoop
[00:21:21.826] [CRASH_GUARD]       rv = wx.PyApp.MainLoop(self)
[00:21:21.826] [CRASH_GUARD]     File ".../taskcoachlib/gui/dialog/attributesync.py", line 62, in onAttributeEdited
[00:21:21.826] [CRASH_GUARD]       self.__executeCommand(new_value)
...
[00:21:21.826] [CRASH_GUARD]     File ".../taskcoachlib/gui/dialog/editor.py", line 4221, in __updateTimeSpentDisplay
[00:21:21.826] [CRASH_GUARD]       self.__startTimeSpentTimer()
[00:21:21.826] [CRASH_GUARD]     File ".../taskcoachlib/gui/dialog/editor.py", line 4254, in __startTimeSpentTimer
[00:21:21.826] [CRASH_GUARD]       self._timeSpentTimer.Start(1000)
```

From the effort editor case, before its fix: the start time of a tracked effort was changed and the dialog closed with the title bar X while the time field still had focus. The queued start-time commit ran after the close handler had stopped the timer, and restarted it on the page about to be destroyed. Fixed by moving the Time Spent display from its own `wx.Timer` to the GlobalTimer tick (see [SCHEDULERS.md](SCHEDULERS.md#subscribing-to-the-tick)).

### Start() of a timer whose owner window was destroyed:
```
[16:30:45.150] [CRASH_GUARD] Blocked Start() of timer whose owner window was destroyed: timer_id=-31950
[16:30:45.150] [CRASH_GUARD] Start() called from:
[16:30:45.150] [CRASH_GUARD]   File "...", line ..., in ...
```

### Unhandled exception in event loop:
```
[16:30:45.130] [CRASH_GUARD] Unhandled exception in MainLoop: Traceback (most recent call last):
  File "...", line ..., in ...
RuntimeError: wrapped C/C++ object of type TreeListMainWindow has been deleted
```

---

## Stale Wrappers of wx's Own Windows

A window Task Coach creates is a Python object wxPython knows: once wx
destroys it, a call through it raises "wrapped C/C++ object ... has
been deleted". A window wx creates itself (a `wx.ListCtrl`'s header and
rows windows on GTK) gets a plain `wx.Window` wrapper the first time
Python asks for it, and wxPython is not told when wx destroys it. Kept
in an attribute, that wrapper outlives the window: wxPython then hands
it out for whatever wx creates at the same address, and a call through
it crashes the process (P113 in
[MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#pre-existing-issues)).
Seen in the unit tests, which open and destroy hundreds of editors in
one process: a new dialog's OK button came back as a `wx.Window` (the
lookup by type missed it), and two crashes, one creating a panel under
such a parent, one calling `GetName()` through it. The source was the
auto-width code keeping the list's header window; it now looks it up
each time, and the dialogs find their buttons by id
(`wxhelper.get_dialog_button()`). Rule:
[DEVELOPMENT.md](DEVELOPMENT.md#design).

## Event Handlers That Are Not Windows

A `wx.EvtHandler` made in Python that is not a window (an AGW AUI
manager, the date and time control `DateTimeComboCtrl`) is never
freed: wx holds the handlers bound on it, and each holds it, a cycle
through C++ that Python's collector cannot see. All it holds stays
too: a closed view, a closed editor's pages, and their menu items'
wrappers, which wxPython was not told are gone (the hazard above; P149
in
[MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#pre-existing-issues)).
`wxhelper.delete_with_window(handler, window)` deletes such a handler
once its window is destroyed, as wx's C++ classes delete theirs with
their window. An AUI manager first stops its own timers, which the
timer guard above passes through (their owner is not a window). Uses:
[AUI.md](AUI.md#managers-never-freed), and a `DateTimeComboCtrl` goes
with its checkbox. `DeleteWithWindowTest` fails once wx frees such a
handler itself: the helper can then go.

## Debugging a Segfault

If a segfault still occurs (the guards don't catch everything: direct event handlers on dead widgets bypass `CallAfter`, and the timer guard only covers timers owned by a `wx.Window` whose destroy event arrives, not an `AuiNotebook`: [AUI.md](AUI.md#destroy-event)):

### Using GDB for C++ backtraces
```bash
gdb -ex run -ex "thread apply all bt" -ex quit --args python3 taskcoach.py
```

This shows the actual C++ frames that `faulthandler` cannot.

### Filtering guard logs
```bash
python3 taskcoach.py 2>&1 | grep CRASH_GUARD
```

If `CRASH_GUARD` messages appear during normal use, they indicate code paths that would have segfaulted without the guards. These should be investigated and fixed (typically by adding proper cleanup or removing unnecessary `CallAfter` usage).

---

## Key Files

| File | Component |
|------|-----------|
| `taskcoachlib/workarounds/monkeypatches.py` | `wx.CallAfter` wrapper, `wx.Timer` owner guard |
| `taskcoachlib/tools/wxhelper.py` | `delete_with_window()`, for event handlers that are not windows |
| `taskcoachlib/patterns/deferred.py` | The app's deferred calls, which need no guard ([DEFERRED_CALLS.md](DEFERRED_CALLS.md)) |
| `taskcoachlib/application/application.py` | `wxApp.OnExceptionInMainLoop` |
| `taskcoach.py` | `faulthandler.enable()` setup |
| `taskcoachlib/meta/debug.py` | `log_step()` utility for ad-hoc debugging |
