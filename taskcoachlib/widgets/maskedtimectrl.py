"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>

Task Coach is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Task Coach is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <http://www.gnu.org/licenses/>.

Simple time/duration controls with explicit subfields and translatable
labels.

Visually identical to smartdatetimectrl Entry controls - single painted
field with navigable subfields. Uses explicit element lists instead of
format strings.

Elements list:
- Tuple: (fieldType, value) or (fieldType, value, choices) - numeric
  subfield
- ("literal", "text") - static text label (use _() for translation)

Example:
    elements = [
        ("day", 1),  # day field, no dropdown
        ("literal", "d "),
        ("hour", 2, [8, 9, 10, 17]),  # hour field with choices
        ("literal", ":"),
        ("minute", 30, [0, 15, 30, 45]),
    ]

Dropdown Choices - Static or Dynamic:
    Choices can be a list or a callable (for dynamic updates):

    # Static choices (evaluated once at creation):
    hour_choices=[8, 9, 10, 17, 18]

    # Dynamic choices (evaluated each time dropdown opens):
    minute_choices=get_default_minute_choices

    Dynamic choices are useful when preferences may change while the
    control is open (e.g., user changes "Minutes between suggested
    times" in prefs).

IMPORTANT - Focus Event Handling for External Code:
    When binding EVT_KILL_FOCUS or EVT_SET_FOCUS to these controls from
    external code (e.g., editor dialogs, forms), the handler MUST call
    event.Skip() to allow the event to propagate to the control's
    internal focus handlers. Without event.Skip(), the control will not
    update its visual focus state (highlight won't clear on focus loss).

    Example (in editor.py or similar):
        # Binding in external code
        self._duration_ctrl.Bind(
            wx.EVT_KILL_FOCUS, self.on_duration_focus_lost
        )

        def on_duration_focus_lost(self, event):
            # Do your processing...
            self.save_value()
            # REQUIRED - allows control to update focus state
            event.Skip()

    This is a fundamental wxPython/wxWidgets rule: focus event handlers
    should almost always call event.Skip() to allow default handling and
    propagation.
"""

import wx
import wx.adv
import math
import datetime
import time
import calendar

from taskcoachlib import patterns
from taskcoachlib.config import settings
from taskcoachlib.i18n import _
from taskcoachlib.tools import working_day, wxhelper
from taskcoachlib.widgets import skipfocus
from taskcoachlib.domain import date

_HOME_KEYS = (wx.WXK_HOME, wx.WXK_NUMPAD_HOME)
_END_KEYS = (wx.WXK_END, wx.WXK_NUMPAD_END)

# ======================================================================
# Helper Functions
# ======================================================================


def get_text_ctrl_content_offset():
    """Get the content offset for custom-painted controls that use
    DrawTextCtrl.

    Returns (offsetX, offsetY) - the total offset from control edge to
    content. This includes:
    - Border padding (SYS_EDGE): The 3D border drawn by DrawTextCtrl
    - Inner gap (SYS_BORDER): The 1px gap between border and content in
      standard controls

    Falls back to sensible defaults if metrics are unsupported (-1 on
    some platforms).

    Usage:
        offsetX, offsetY = get_text_ctrl_content_offset()
        # Draw content starting at (offsetX, offsetY)
        # Content width = controlWidth - offsetX * 2
    """
    # Border padding (3D edge for DrawTextCtrl)
    border_pad_x = wx.SystemSettings.GetMetric(wx.SYS_EDGE_X)
    border_pad_y = wx.SystemSettings.GetMetric(wx.SYS_EDGE_Y)
    if border_pad_x < 0:
        border_pad_x = 2  # Fallback if not supported
    if border_pad_y < 0:
        border_pad_y = 2

    # Inner gap between border and content (1px gap in standard
    # controls)
    inner_gap_x = wx.SystemSettings.GetMetric(wx.SYS_BORDER_X)
    inner_gap_y = wx.SystemSettings.GetMetric(wx.SYS_BORDER_Y)
    if inner_gap_x < 0:
        inner_gap_x = 1
    if inner_gap_y < 0:
        inner_gap_y = 1

    return (border_pad_x + inner_gap_x, border_pad_y + inner_gap_y)


def get_locale_date_format(override=None):
    """Detect or return the date format based on locale or override
    setting.

    Args:
        override: Optional format string to override locale detection.
                  Format: "XYZ?" where XYZ is field order (Y=year,
                  M=month, D=day) and ? is separator. E.g., "YMD-",
                  "MDY/", "DMY.", "DMY/"

    Returns a tuple: (field_order, separator)
    - field_order: list of field names in display order, e.g., ['month',
      'date_day', 'year']
    - separator: the separator character used between fields, e.g., '/'
      or '-' or '.'

    This mimics the approach from smartdatetimectrl.py to ensure the
    same locale-aware date formatting.
    """
    # Override grammar: 3 chars from {Y, M, D} followed by a separator,
    # e.g. "YMD-", "MDY/". Raises IndexError/KeyError on malformed input
    # rather than silently falling back, so bad settings surface loudly.
    if override:
        field_map = {"Y": "year", "M": "month", "D": "date_day"}
        order_str = override[:3].upper()
        separator = override[3]
        field_order = [field_map[c] for c in order_str]
        return (field_order, separator)

    # Use a test date with unique values that are easy to identify:
    # year=3333, month=11, day=22 - these won't be confused with each
    # other
    test_date = datetime.date(year=3333, month=11, day=22)
    formatted = test_date.strftime("%x")

    # Find positions of each component in the formatted string
    # Year could appear as "3333" (4-digit) or "33" (2-digit)
    year_pos = formatted.find("3333")
    if year_pos == -1:
        year_pos = formatted.find("33")

    month_pos = formatted.find("11")
    day_pos = formatted.find("22")

    # If we can't find all components, fall back to ISO format
    if year_pos == -1 or month_pos == -1 or day_pos == -1:
        return (["year", "month", "date_day"], "-")

    # Sort by position to get the order
    components = [
        (year_pos, "year"),
        (month_pos, "month"),
        (day_pos, "date_day"),
    ]
    components.sort(key=lambda x: x[0])
    field_order = [comp[1] for comp in components]

    # Detect the separator by finding the first non-digit character
    # after the first field
    # Common separators: '/', '-', '.'
    separator = "-"  # Default to ISO style
    for char in formatted:
        if char in "/-. ":
            separator = char
            break

    return (field_order, separator)


def get_detected_locale_date_format():
    """Get the auto-detected locale date format (ignoring any override).

    Returns a tuple: (field_order, separator) detected from
    strftime("%x")."""
    return get_locale_date_format(override=None)


# The date and time formats as the application started with them, as
# the lists show dates (render.py): a change applies after a restart,
# as Preferences says
_formats_at_start = {}


def _format_at_start(option):
    if option not in _formats_at_start:
        _formats_at_start[option] = settings.get("view", option)
    return _formats_at_start[option]


def get_date_format_from_settings():
    """Get the date format override from user settings.

    Returns the format string (e.g., "YMD-", "MDY/") or empty string for
    automatic."""
    return _format_at_start("dateformat")


def get_effective_date_format():
    """Get the effective date format, respecting user settings.

    Returns a tuple: (field_order, separator) based on settings or
    locale detection."""
    override = get_date_format_from_settings()
    return get_locale_date_format(override=override if override else None)


def get_detected_locale_time_format():
    """Detect locale time format (12-hour vs 24-hour).

    Returns "12" if locale uses 12-hour format with AM/PM, "24"
    otherwise."""
    # Test with a time that would show AM/PM indicator
    test_time = datetime.time(hour=14, minute=30)
    formatted = test_time.strftime("%X")  # Locale's time format

    # Check for AM/PM indicators
    am_indicator = datetime.time(hour=1).strftime("%p")
    pm_indicator = datetime.time(hour=13).strftime("%p")

    if am_indicator or pm_indicator:
        # Locale has AM/PM, check if it's used in the format
        if "PM" in formatted.upper() or "AM" in formatted.upper():
            return "12"
        # Check for localized AM/PM
        if pm_indicator and pm_indicator in formatted:
            return "12"

    return "24"


def get_time_format_from_settings():
    """Get the time format override from user settings.

    Returns "24", "12", or "" for automatic.
    """
    return _format_at_start("timeformat")


def get_effective_time_format():
    """Get the effective time format, respecting user settings.

    Returns "24" or "12".

    When set to automatic (empty string), detects from system locale.
    Default setting is "24" to match original design.
    """
    override = get_time_format_from_settings()
    if override in ("24", "12"):
        return override
    # Automatic: detect from system locale
    return get_detected_locale_time_format()


def get_default_minute_choices():
    """Get default minute choices for duration dropdowns from settings.

    Returns minutes based on effortminuteinterval setting.

    Returns:
        list of minute values for dropdown
    """
    interval = settings.view.effortminuteinterval
    return list(range(0, 60, interval))


def get_default_second_choices():
    """Get default second choices for duration dropdowns from settings.

    Returns seconds based on effortsecondinterval setting.

    Returns:
        list of second values for dropdown
    """
    interval = settings.view.effortsecondinterval
    return list(range(0, 60, interval))


def get_default_day_choices():
    """Get default day choices for DurationCtrl dropdowns.

    Returns:
        list of day values for dropdown
    """
    return [0, 1, 2, 3, 5, 7, 14, 21, 28, 30, 60, 90]


def get_default_duration_hour_choices():
    """Get default hour choices for DurationCtrl dropdowns.

    Returns a pattern suitable for duration entry (not time-of-day).

    Returns:
        list of hour values for dropdown
    """
    return [0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20]


def get_calendar_colours():
    """Get the active calendar colour set based on current theme mode.

    Returns a dict with keys: 'weekday_header_bg', 'weekday_header_fg',
    'weekend_day_fg', 'today_border', 'other_month_bg'.
    Each value is a wx.Colour, except 'other_month_bg' which is
    wx.Colour or None (None means use system default).
    """
    try:
        colours = settings.section(
            "calendar_dark"
            if settings.window.theme_is_dark
            else "calendar_light"
        )
        if colours.other_month_bg_system:
            other_month_bg = None
        else:
            other_month_bg = wx.Colour(*colours.other_month_bg)
        return {
            "weekday_header_bg": wx.Colour(*colours.weekday_header_bg),
            "weekday_header_fg": wx.Colour(*colours.weekday_header_fg),
            "weekend_day_fg": wx.Colour(*colours.weekend_day_fg),
            "today_border": wx.Colour(*colours.today_border),
            "other_month_bg": other_month_bg,
        }
    except Exception:
        return {
            "weekday_header_bg": wx.LIGHT_GREY,
            "weekday_header_fg": wx.BLUE,
            "weekend_day_fg": wx.RED,
            "today_border": wx.RED,
            "other_month_bg": None,
        }


def monthcalendarex(year, month, weeks=0):
    """Return a matrix of (year, month, day) tuples for a calendar month
    display.

    Includes days from previous/next months to fill complete weeks.
    The weeks parameter adds extra weeks before and after the month.
    """
    week_day, month_length = calendar.monthrange(year, month)
    start_date = datetime.date(year, month, 1)
    end_date = datetime.date(year, month, month_length)
    # To start of week
    start_date -= datetime.timedelta(
        days=(start_date.weekday() - calendar.firstweekday()) % 7
    )
    end_date += datetime.timedelta(
        days=(7 + calendar.firstweekday() - end_date.weekday()) % 7
    )
    start_date -= datetime.timedelta(weeks=weeks)
    end_date += datetime.timedelta(weeks=weeks)
    month_cal = list()
    while start_date < end_date:
        week = list()
        for day_number in range(7):
            the_date = start_date + datetime.timedelta(days=day_number)
            week.append((the_date.year, the_date.month, the_date.day))
        month_cal.append(week)
        start_date += datetime.timedelta(weeks=1)
    return month_cal


# Field type definitions: (width, min, max, pad_zeros)
# The control knows these field types internally
# pad_zeros: True = pad with zeros (hours, minutes), False = no padding
# (days)
# Dropdown choices must be provided by caller - no defaults
FIELD_TYPES = {
    # Duration/time fields
    "day": (3, 0, 999, False),
    "hour": (2, 0, 23, True),
    "hour12": (2, 1, 12, False),  # 12-hour format: 1-12, no leading zero
    "minute": (2, 0, 59, True),
    "second": (2, 0, 59, True),
    "period": (2, 0, 1, False),  # AM=0, PM=1 (special display handling)
    # Date fields - calendar popup instead of dropdowns
    "year": (4, 1, 9999, True),
    "month": (2, 1, 12, True),
    "date_day": (2, 1, 31, True),
}


# ======================================================================
# Event Types
# ======================================================================

wxEVT_POPUP_DISMISS = wx.NewEventType()
EVT_POPUP_DISMISS = wx.PyEventBinder(wxEVT_POPUP_DISMISS)

wxEVT_CHOICE_SELECTED = wx.NewEventType()
EVT_CHOICE_SELECTED = wx.PyEventBinder(wxEVT_CHOICE_SELECTED)

wxEVT_VALUE_CHANGED = wx.NewEventType()
EVT_VALUE_CHANGED = wx.PyEventBinder(wxEVT_VALUE_CHANGED, 1)


class ValueChangedEvent(wx.PyCommandEvent):
    """Event fired when a control's value changes (live, before focus
    loss)."""

    def __init__(self, owner):
        super().__init__(wxEVT_VALUE_CHANGED, owner.GetId())
        self.SetEventObject(owner)


class PopupDismissEvent(wx.PyCommandEvent):
    """Event fired when popup is dismissed."""

    def __init__(self, owner):
        super().__init__(wxEVT_POPUP_DISMISS)
        self.SetEventObject(owner)


class ChoiceSelectedEvent(wx.PyCommandEvent):
    """Event fired when a choice is selected in popup."""

    def __init__(self, owner, value):
        super().__init__(wxEVT_CHOICE_SELECTED)
        self.__value = value
        self.SetEventObject(owner)

    def GetValue(self):
        return self.__value


# ======================================================================
# Popup Window Classes
# ======================================================================


class _PopupWindow(wx.Dialog):
    """Popup window base class. wx.PopupWindow doesn't work well
    cross-platform."""

    def __init__(self, *args, **kwargs):
        kwargs["style"] = (
            wx.FRAME_NO_TASKBAR | wx.NO_BORDER | wx.FRAME_FLOAT_ON_PARENT
        )
        if "__WXMSW__" in wx.PlatformInfo:
            kwargs["style"] |= wx.WANTS_CHARS
        super().__init__(*args, **kwargs)

        # No border on panel - DrawTextCtrl handles border and focus
        # styling
        style = wx.BORDER_NONE
        if "__WXMSW__" in wx.PlatformInfo:
            style |= wx.WANTS_CHARS
        self.__interior = wx.Panel(self, style=style)
        self._dismissed = False

        self.Bind(wx.EVT_ACTIVATE, self._on_activate)
        if "__WXMAC__" in wx.PlatformInfo:
            self.Bind(wx.EVT_CHAR, self._on_char)
        else:
            self.__interior.Bind(wx.EVT_CHAR, self._on_char)

        self.fill(self.__interior)

        sizer = wx.BoxSizer()
        sizer.Add(self.__interior, 1, wx.EXPAND)
        self.SetSizer(sizer)

    def interior(self):
        return self.__interior

    def fill(self, interior):
        """Override to populate the popup interior."""
        pass

    def Popup(self, position):
        self.Move(position)
        self.Show()
        if "__WXGTK__" in wx.PlatformInfo:
            self.SetFocus()

    def Dismiss(self):
        if self._dismissed:
            return
        self._dismissed = True
        self.Hide()
        self.Unbind(wx.EVT_ACTIVATE)
        self.Unbind(wx.EVT_CHAR)
        try:
            interior = self.interior()
            if interior:
                interior.Unbind(wx.EVT_CHAR)
                interior.Unbind(wx.EVT_PAINT)
                interior.Unbind(wx.EVT_LEFT_UP)
        except RuntimeError:
            pass
        self.ProcessEvent(PopupDismissEvent(self))
        patterns.later.call(self, 100, self.Destroy)

    def _on_char(self, event):
        if not self.handle_key(event):
            self.GetParent().on_char(event)

    def handle_key(self, event):
        return False

    def _on_activate(self, event):
        if event.GetActive():
            event.Skip()
        else:
            self.Dismiss()


class _ChoicesPopup(_PopupWindow):
    """Dropdown popup for field choices. Width matches target field."""

    def __init__(self, choices, value, min_width, font, *args, **kwargs):
        self.__choices = choices
        self.__highlighted_value = (
            value  # Currently highlighted (mouse or keys)
        )
        self.__min_width = min_width  # Minimum width to match field
        self.__font = font  # Font from parent control
        super().__init__(*args, **kwargs)

    def fill(self, interior):
        interior.Bind(wx.EVT_PAINT, self._on_paint)
        interior.Bind(wx.EVT_LEFT_UP, self._on_left_up)
        interior.Bind(wx.EVT_MOTION, self._on_motion)
        interior.Bind(wx.EVT_LEAVE_WINDOW, self._on_leave_window)
        self.SetClientSize(self._get_extent(wx.ClientDC(interior)))

    def _get_extent(self, dc):
        dc.SetFont(self.__font)
        max_w = self.__min_width  # Start with minimum width from field
        # Standard item padding: 2px vertical, 4px horizontal
        v_pad = 2
        h_pad = 4
        content_offset_x, content_offset_y = get_text_ctrl_content_offset()
        tot_h = 0
        for label, value in self.__choices:
            tw, th = dc.GetTextExtent(str(label))
            max_w = max(tw, max_w)
            tot_h += th + v_pad * 2  # Add vertical padding per item
        return wx.Size(
            max_w + h_pad * 2 + content_offset_x * 2,
            tot_h + content_offset_y * 2,
        )

    def _on_paint(self, event):
        dc = wx.PaintDC(event.GetEventObject())
        win = event.GetEventObject()
        w, h = self.GetClientSize()
        renderer = wx.RendererNative.Get()

        # Draw text control frame with editing focus highlight (blue
        # ring)
        renderer.DrawTextCtrl(win, dc, wx.Rect(0, 0, w, h), wx.CONTROL_FOCUSED)

        dc.SetFont(self.__font)

        # Standard item padding
        v_pad = 2
        h_pad = 4
        content_offset_x, content_offset_y = get_text_ctrl_content_offset()
        y = content_offset_y

        for label, value in self.__choices:
            tw, th = dc.GetTextExtent(label)
            item_h = th + v_pad * 2
            item_rect = wx.Rect(
                content_offset_x, y, w - content_offset_x * 2, item_h
            )

            is_highlighted = value == self.__highlighted_value

            if is_highlighted:
                # Use native selection rectangle rendering (fully
                # highlighted)
                renderer.DrawItemSelectionRect(
                    win,
                    dc,
                    item_rect,
                    wx.CONTROL_SELECTED | wx.CONTROL_FOCUSED,
                )

            # Draw text right-aligned with padding, vertically centered
            text_y = y + v_pad
            text_x = w - content_offset_x - h_pad - tw
            if is_highlighted:
                dc.SetTextForeground(
                    wx.SystemSettings.GetColour(wx.SYS_COLOUR_HIGHLIGHTTEXT)
                )
            else:
                dc.SetTextForeground(
                    wx.SystemSettings.GetColour(wx.SYS_COLOUR_LISTBOXTEXT)
                )
            dc.DrawText(label, text_x, text_y)

            y += item_h

    def __highlighted_index(self):
        for idx, (label, value) in enumerate(self.__choices):
            if value == self.__highlighted_value:
                return idx
        return 0

    def handle_key(self, event):
        key_code = event.GetKeyCode()
        if key_code == wx.WXK_UP:
            self.__highlighted_value = self.__choices[
                (self.__highlighted_index() + len(self.__choices) - 1)
                % len(self.__choices)
            ][1]
            self.Refresh()
            return True

        if key_code == wx.WXK_DOWN:
            self.__highlighted_value = self.__choices[
                (self.__highlighted_index() + 1) % len(self.__choices)
            ][1]
            self.Refresh()
            return True

        if key_code == wx.WXK_RETURN:
            self.ProcessEvent(
                ChoiceSelectedEvent(self, self.__highlighted_value)
            )
            return True

        if key_code == wx.WXK_ESCAPE:
            self.Dismiss()
            return True

        return False

    def _on_left_up(self, event):
        v_pad = 2
        _, content_offset_y = get_text_ctrl_content_offset()
        y = content_offset_y
        dc = wx.ClientDC(event.GetEventObject())
        dc.SetFont(self.__font)
        for label, value in self.__choices:
            tw, th = dc.GetTextExtent(label)
            item_h = th + v_pad * 2
            if event.GetY() >= y and event.GetY() < y + item_h:
                self.ProcessEvent(ChoiceSelectedEvent(self, value))
                break
            y += item_h

    def _on_motion(self, event):
        """Track mouse movement to highlight item under cursor."""
        v_pad = 2
        _, content_offset_y = get_text_ctrl_content_offset()
        y = content_offset_y
        dc = wx.ClientDC(event.GetEventObject())
        dc.SetFont(self.__font)
        new_highlight = None
        for label, value in self.__choices:
            tw, th = dc.GetTextExtent(label)
            item_h = th + v_pad * 2
            if event.GetY() >= y and event.GetY() < y + item_h:
                new_highlight = value
                break
            y += item_h
        if (
            new_highlight is not None
            and new_highlight != self.__highlighted_value
        ):
            self.__highlighted_value = new_highlight
            self.Refresh()

    def _on_leave_window(self, event):
        """Mouse left popup - keep current highlight (don't clear
        it)."""
        # Don't clear highlight when mouse leaves - standard dropdown
        # behavior


# ======================================================================
# Drawing Helpers
# ======================================================================


def draw_focus_rect(win, dc, x, y, w, h):
    """Draw focus highlight rectangle using native rendering."""
    rect = wx.Rect(int(x), int(y), int(w), int(h))
    wx.RendererNative.Get().DrawItemSelectionRect(
        win, dc, rect, wx.CONTROL_SELECTED | wx.CONTROL_FOCUSED
    )


class NumericField:
    """A numeric subfield within a MaskedFieldsCtrl."""

    def __init__(
        self,
        name,
        width,
        min_val,
        max_val,
        value,
        choices,
        observer,
        pad_zeros=True,
    ):
        self.__name = name
        self.__width = width
        self.__min_val = min_val
        self.__max_val = max_val
        self.__value = max(min_val, min(max_val, value))
        self.__choices = None  # Will be set by set_choices
        self.__observer = observer
        self.__pad_zeros = pad_zeros
        self.__digit_count = 0  # Number of digits typed in current entry
        self.__last_key_time = 0  # Timestamp of last digit keystroke
        self._negative_prefix = False  # If True, paint "-" before value
        self.set_choices(choices)  # Use set_choices for proper handling

    @property
    def name(self):
        return self.__name

    def GetValue(self):
        return self.__value

    def SetValue(self, value):
        old_value = self.__value
        value = max(self.__min_val, min(self.__max_val, int(value)))
        self.__value = value
        # Always validate (e.g., DateComboCustomCtrl adjusts day when
        # month changes)
        result = self.__observer.validate_change(self, value)
        if result is None:
            # Validation rejected - restore old value
            self.__value = old_value
            return
        if result != value:
            # Validation modified the value
            self.__value = result
        self.__observer.Refresh()
        self.__observer.Update()  # Force immediate repaint

    def set_raw_value(self, value):
        """Store value without clamping - used during typing."""
        self.__value = int(value)
        self.__observer.Refresh()
        self.__observer.Update()

    def get_choices(self):
        """Get choices for dropdown. If choices is callable, call it to
        get fresh values.

        Choices are returned in tuple format: [(label, value), ...]
        If the source provides simple values [1, 2, 3], they are
        converted automatically."""
        choices = (
            self.__choices() if callable(self.__choices) else self.__choices
        )
        if not choices:
            return choices
        # Convert simple list [1, 2, 3] to tuple format [("1", 1), ...]
        if choices and not isinstance(choices[0], tuple):
            return [(str(v), v) for v in choices]
        return choices

    def set_choices(self, choices):
        """Set choices. Can be a list or a callable that returns a list.

        Static choices are converted to tuple format immediately.
        Callable choices are converted each time get_choices() is
        called.
        """
        if callable(choices):
            self.__choices = choices
        elif choices:
            # Convert simple list to tuple format for static choices
            if not isinstance(choices[0], tuple):
                self.__choices = [(str(v), v) for v in choices]
            else:
                self.__choices = choices
        else:
            self.__choices = []

    def get_extent(self, dc):
        """Get the pixel size needed for this field."""
        # Use observer's font if available, otherwise system default
        font = (
            self.__observer.GetFont()
            if self.__observer
            else wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
        )
        dc.SetFont(font)
        # Special handling for AM/PM period field
        if self.__name == "period":
            # Use the wider of AM/PM for consistent sizing
            am_w, am_h = dc.GetTextExtent("AM")
            pm_w, pm_h = dc.GetTextExtent("PM")
            return (max(am_w, pm_w), max(am_h, pm_h))
        w = max(self.__width, 1)
        if self._negative_prefix:
            w += 1  # Extra char for "-" prefix
        return dc.GetTextExtent("0" * w)

    def paint_value(self, dc, x, y, w, h):
        """Paint the field value in its area.

        Zero-padded fields (hours, minutes): centered
        Space-padded fields (days): right-aligned so digit touches
        following literal
        Period field (AM/PM): displays text instead of number
        """
        # Use observer's font if available, otherwise system default
        font = (
            self.__observer.GetFont()
            if self.__observer
            else wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
        )
        dc.SetFont(font)
        # Special handling for AM/PM period field
        if self.__name == "period":
            txt = "PM" if self.__value else "AM"
            tw, th = dc.GetTextExtent(txt)
            dc.DrawText(txt, int(x + (w - tw) / 2), int(y + (h - th) / 2))
            return
        if self.__pad_zeros:
            txt = ("%%0%dd" % max(self.__width, 1)) % self.__value
            tw, th = dc.GetTextExtent(txt)
            # Center zero-padded values
            dc.DrawText(txt, int(x + (w - tw) / 2), int(y + (h - th) / 2))
        else:
            # Right-align space-padded values so rightmost digit touches
            # next element
            txt = str(self.__value)
            if self._negative_prefix:
                txt = "-" + txt
            tw, th = dc.GetTextExtent(txt)
            dc.DrawText(txt, int(x + w - tw), int(y + (h - th) / 2))

    def reset_state(self):
        """Reset digit entry state."""
        self.__digit_count = 0
        self.__last_key_time = 0

    def handle_key(self, event):
        """Handle keyboard input. Returns True if handled."""
        key_code = event.GetKeyCode()

        if key_code == wx.WXK_UP:
            new_val = self.__value + 1
            if new_val > self.__max_val:
                new_val = self.__min_val
            self.SetValue(new_val)
            return True

        if key_code == wx.WXK_DOWN:
            new_val = self.__value - 1
            if new_val < self.__min_val:
                new_val = self.__max_val
            self.SetValue(new_val)
            return True

        # Special handling for AM/PM period field
        if self.__name == "period":
            if key_code in (ord("A"), ord("a")):
                self.SetValue(0)  # AM
                return True
            if key_code in (ord("P"), ord("p")):
                self.SetValue(1)  # PM
                return True
            # Space bar toggles AM/PM
            if key_code == wx.WXK_SPACE:
                self.SetValue(1 - self.__value)
                return True
            return False  # Don't allow numeric input for period field

        # Handle numeric input
        if wx.WXK_NUMPAD0 <= key_code <= wx.WXK_NUMPAD9:
            number = key_code - wx.WXK_NUMPAD0
        elif ord("0") <= key_code <= ord("9"):
            number = key_code - ord("0")
        else:
            number = -1

        if 0 <= number <= 9:
            now = time.time()
            # Reset if timeout elapsed since last keystroke (750ms)
            if now - self.__last_key_time > 0.75:
                self.__digit_count = 0
            self.__last_key_time = now

            if self.__digit_count == 0:
                # First digit: replace value entirely (no clamp during
                # typing)
                self.set_raw_value(number)
            else:
                new_val = (self.__value * 10 + number) % int(
                    math.pow(10, self.__width)
                )
                self.set_raw_value(new_val)
            self.__digit_count += 1
            self.__observer.dismiss_popup()
            # Auto-advance to next field after all digits typed
            if self.__digit_count >= self.__width:
                self.SetValue(
                    self.__value
                )  # Clamp + validate before advancing
                self.__digit_count = 0
                self.__last_key_time = 0
                # Advance unless this is the last field
                field_list = self.__observer._field_list
                if field_list and field_list.index(self) < len(field_list) - 1:
                    self.__observer._focus_next_field()
            return True

        if key_code in (wx.WXK_BACK, wx.WXK_DELETE, wx.WXK_NUMPAD_DELETE):
            self.SetValue(int(self.__value / 10))
            return True

        return False


class MaskedFieldsCtrl(wx.Panel):
    """
    Base control with explicit subfields and labels.
    Visually identical to smartdatetimectrl Entry - single painted
    field.

    Elements list - each element is a tuple:
    - ("day", value) - day field with initial value, default choices
    - ("day", value, choices) - day field with custom choices list
    - ("hour", value) - hour field (0-23)
    - ("minute", value) - minute field (0-59)
    - ("second", value) - second field (0-59)
    - ("literal", "text") - literal text label (use _() for translation)

    Choices can be a simple list [1, 2, 3] or tuples [("label", value),
    ...]

    Example:
        elements = [
            ("day", 1),
            ("literal", _("d") + " "),
            ("hour", 2, [8, 9, 10, 17, 18]),  # custom hour choices
            ("literal", ":"),
            ("minute", 30),
        ]
    """

    def __init__(self, parent, elements):
        super().__init__(parent, style=wx.WANTS_CHARS)

        # Get margin from system metrics for native look
        self.MARGIN, _ = get_text_ctrl_content_offset()

        self._draw_frame = True  # Draw own frame; False when inside ComboCtrl
        self._fields = {}  # name -> NumericField
        self._field_list = []  # All NumericField objects in order
        self._widgets = []  # (item, x, y, w, h) - item is Field or string
        self._focus = None  # Currently focused field
        self._has_focus = False
        self._popup = None
        self._focus_stamp = 0  # Time when focus was gained
        self._returning_from_popup = (
            False  # Flag to preserve focus after popup
        )
        self._popup_dismissed_widget = (
            None  # Widget whose popup was just dismissed
        )
        self._popup_dismissed_time = 0  # When popup was dismissed
        self._read_only = (
            False  # Read-only mode: show values greyed, not editable
        )

        # Build widgets from elements
        cur_x = self.MARGIN
        min_w = 0
        min_h = 0

        dc = wx.ClientDC(self)
        dc.SetFont(self.GetFont())

        for i, elem in enumerate(elements):
            field_type = elem[0]

            if field_type == "literal":
                # Literal text label
                label = str(elem[1])
                tw, th = dc.GetTextExtent(label)
                self._widgets.append((label, cur_x, self.MARGIN, tw, th))
                min_w += tw
                min_h = max(min_h, th)
                cur_x += tw
            elif field_type in FIELD_TYPES:
                # Known field type
                # Element format: (fieldType, value) or (fieldType,
                # value, choices) choices can be a list of values [1, 2,
                # 3] or list of tuples [("label", value), ...]
                # If no choices provided, there is no dropdown
                value = elem[1] if len(elem) > 1 else 0
                custom_choices = elem[2] if len(elem) > 2 else None

                width, min_val, max_val, pad_zeros = FIELD_TYPES[field_type]

                # Pass choices to NumericField - it handles conversion
                # and callables
                # Choices can be: None, list of values, list of tuples,
                # or callable
                choices = custom_choices

                field = NumericField(
                    field_type,
                    width,
                    min_val,
                    max_val,
                    value,
                    choices,
                    self,
                    pad_zeros,
                )
                self._fields[field_type] = field
                self._field_list.append(field)

                w, h = field.get_extent(dc)
                self._widgets.append((field, cur_x, self.MARGIN, w, h))
                min_w += w
                min_h = max(min_h, h)
                cur_x += w

        # Set minimum size and remember the natural content size for
        # centering
        self._natural_size = wx.Size(
            cur_x + self.MARGIN, min_h + 2 * self.MARGIN
        )
        self.SetMinSize(self._natural_size)

        # Focus first field
        if self._field_list:
            self._focus = self._field_list[0]

        # Bind events
        self.Bind(wx.EVT_PAINT, self._on_paint)
        self.Bind(wx.EVT_CHAR, self._on_char)
        self.Bind(wx.EVT_LEFT_UP, self._on_left_up)
        self.Bind(wx.EVT_SET_FOCUS, self._on_set_focus)
        self.Bind(wx.EVT_KILL_FOCUS, self._on_kill_focus)

    def _on_paint(self, event):
        dc = wx.PaintDC(self)
        w, h = self.GetClientSize()
        has_focus = self._has_focus

        # Draw native text control border using system theme
        # (skip when embedded inside ComboCtrl which provides its own
        # frame)
        if self._draw_frame:
            flags = 0
            if has_focus and not self._read_only:
                flags |= wx.CONTROL_FOCUSED
            if not self.IsEnabled() or self._read_only:
                flags |= wx.CONTROL_DISABLED
            wx.RendererNative.Get().DrawTextCtrl(
                self, dc, wx.Rect(0, 0, w, h), flags
            )

        dc.SetFont(self.GetFont())

        # Offset to center content when control is larger than minimum
        x_off, y_off = self._get_content_offset()

        if self.IsEnabled() and not self._read_only:
            # Normal editable mode - show values
            text_colour = wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT)
            for widget, x, y, ww, hh in self._widgets:
                if isinstance(widget, str):
                    dc.SetTextForeground(text_colour)
                    dc.DrawText(widget, int(x + x_off), int(y + y_off))
                else:
                    # NumericField - draw focus highlight only if
                    # focused
                    if widget == self._focus and has_focus:
                        draw_focus_rect(self, dc, x + x_off, y + y_off, ww, hh)
                        dc.SetTextForeground(
                            wx.SystemSettings.GetColour(
                                wx.SYS_COLOUR_HIGHLIGHTTEXT
                            )
                        )
                    else:
                        dc.SetTextForeground(text_colour)
                    widget.paint_value(dc, x + x_off, y + y_off, ww, hh)
        elif not self.IsEnabled():
            # Disabled mode (unchecked checkbox) - show "N/A" centered
            # Values are preserved internally but hidden behind "N/A"
            # Matches old SmartDateTimeCtrl behavior
            # (smartdatetimectrl.py:667-671)
            text = "N/A"
            tw, th = dc.GetTextExtent(text)
            dc.SetTextForeground(
                wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
            )
            dc.DrawText(text, (w - tw) // 2, (h - th) // 2)
        else:
            # Read-only mode (inactive) - show values greyed but visible
            # This is for SetEditable(False) state where values should
            # be visible
            dc.SetTextForeground(
                wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
            )
            for widget, x, y, ww, hh in self._widgets:
                if isinstance(widget, str):
                    dc.DrawText(widget, int(x + x_off), int(y + y_off))
                else:
                    widget.paint_value(dc, x + x_off, y + y_off, ww, hh)

    def _on_char(self, event):
        key_code = event.GetKeyCode()

        if not self._focus:
            event.Skip()
            return

        # Block all input except Tab in read-only mode
        if self._read_only:
            if key_code == wx.WXK_TAB:
                self.Navigate(not event.ShiftDown())
            return

        # Tab exits control (matches Entry behavior)
        if key_code == wx.WXK_TAB:
            self.dismiss_popup()
            self.Navigate(not event.ShiftDown())
            return

        # Escape dismisses popup
        if key_code == wx.WXK_ESCAPE:
            if self._popup:
                self.dismiss_popup()
                return
            event.Skip()
            return

        # Enter or F4 toggles popup for current field
        if key_code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER, wx.WXK_F4):
            if self._popup:
                self.dismiss_popup()
            else:
                self._open_popup_for_focused_field()
            return

        # Left/Right arrows wrap within subfields (matches Entry
        # behavior)
        if key_code == wx.WXK_LEFT:
            self._focus_prev_field()
            return
        if key_code == wx.WXK_RIGHT:
            self._focus_next_field()
            return

        # Let the focused field handle the key
        if self._focus.handle_key(event):
            return

        event.Skip()

    def _focus_next_field(self):
        """Move to next field, wrapping from last to first."""
        if not self._field_list:
            return
        try:
            idx = self._field_list.index(self._focus)
            # Clamp + validate old field before leaving
            self._focus.SetValue(self._focus.GetValue())
            # Wrap: last -> first
            next_idx = (idx + 1) % len(self._field_list)
            self._focus = self._field_list[next_idx]
            self._focus.reset_state()
            self.dismiss_popup()
            self.Refresh()
        except ValueError:
            pass

    def _focus_prev_field(self):
        """Move to previous field, wrapping from first to last."""
        if not self._field_list:
            return
        try:
            idx = self._field_list.index(self._focus)
            # Clamp + validate old field before leaving
            self._focus.SetValue(self._focus.GetValue())
            # Wrap: first -> last
            prev_idx = (idx - 1) % len(self._field_list)
            self._focus = self._field_list[prev_idx]
            self._focus.reset_state()
            self.dismiss_popup()
            self.Refresh()
        except ValueError:
            pass

    def _open_popup_for_focused_field(self):
        """Open dropdown popup for currently focused field."""
        if not self._focus:
            return
        x_off, y_off = self._get_content_offset()
        # Find the widget entry for the focused field
        for widget, x, y, w, h in self._widgets:
            if widget == self._focus:
                choices = self._focus.get_choices()
                if choices:
                    self._show_popup(
                        self._focus, choices, x + x_off, y + y_off, w, h
                    )
                break

    # Time thresholds for focus and popup behavior (in seconds)
    FOCUS_DELAY = 0.05  # Minimum time before showing popup after focus
    POPUP_TOGGLE_DELAY = 0.2  # Time window to detect click-to-close toggle

    def _get_content_offset(self):
        """Offset to center content when control is larger than natural
        size."""
        cw, ch = self.GetClientSize()
        mw, mh = self._natural_size
        x_off = max(0, (cw - mw) // 2) if cw > mw else 0
        y_off = max(0, (ch - mh) // 2) if ch > mh else 0
        return x_off, y_off

    def _on_left_up(self, event):
        pt = event.GetPosition()

        # No interaction in read-only mode
        if self._read_only:
            event.Skip()
            return

        x_off, y_off = self._get_content_offset()
        # Find which widget was clicked
        for widget, x, y, w, h in self._widgets:
            if isinstance(widget, NumericField):
                if (x + x_off) <= pt.x <= (x + x_off) + w and (
                    y + y_off
                ) <= pt.y <= (y + y_off) + h:
                    # Clamp + validate old field before leaving
                    if self._focus and self._focus != widget:
                        self._focus.SetValue(self._focus.GetValue())
                    # Set focus to this field
                    self._focus = widget
                    self._focus.reset_state()
                    self.SetFocus()

                    # Check if clicking on same field with open popup -
                    # toggle close
                    if self._popup is not None and self._popup[1] == widget:
                        self.dismiss_popup()
                    # Check if popup was just dismissed for this widget
                    # (toggle case)
                    elif (
                        self._popup_dismissed_widget == widget
                        and time.time() - self._popup_dismissed_time
                        < self.POPUP_TOGGLE_DELAY
                    ):
                        # Popup was just closed by click, don't reopen
                        # (toggle off)
                        self._popup_dismissed_widget = None
                    else:
                        # Dismiss any existing popup, then open new one
                        self.dismiss_popup()
                        # Delay popup to avoid showing on initial focus
                        if time.time() - self._focus_stamp >= self.FOCUS_DELAY:
                            choices = widget.get_choices()
                            if choices:
                                self._show_popup(
                                    widget, choices, x + x_off, y + y_off, w, h
                                )

                    self.Refresh()
                    return

        event.Skip()

    def _show_popup(self, field, choices, field_x, field_y, field_w, field_h):
        """Show dropdown popup for field. Width matches the field width,
        centered."""
        if self._popup:
            return

        # Get current value for highlighting
        current_value = field.GetValue()

        # Create popup with field width as minimum width and same font
        popup = _ChoicesPopup(
            choices, current_value, field_w, self.GetFont(), self
        )
        self._popup = (popup, field)

        # Center popup horizontally on the field
        popup_w = popup.GetSize().GetWidth()
        center_x = field_x + (field_w - popup_w) // 2

        pos = self.ClientToScreen(
            wx.Point(int(center_x), int(field_y + field_h))
        )
        popup.Popup(pos)
        popup.Bind(EVT_POPUP_DISMISS, self._on_popup_dismiss)
        popup.Bind(EVT_CHOICE_SELECTED, self._on_choice_selected)

    def _on_popup_dismiss(self, event):
        """Handle popup dismissal - track for toggle behavior and
        preserve focus."""
        if self._popup is not None:
            self._popup_dismissed_widget = self._popup[1]
            self._popup_dismissed_time = time.time()
        self._popup = None
        self._returning_from_popup = True
        self.SetFocus()  # Return focus to control
        event.Skip()

    def _on_choice_selected(self, event):
        """Handle choice selection from popup."""
        if self._popup:
            popup, field = self._popup
            field.SetValue(event.GetValue())
            popup.Dismiss()

    def dismiss_popup(self):
        """Dismiss any open popup."""
        if self._popup:
            self._popup[0].Dismiss()
        self._popup = None

    def on_char(self, event):
        """Handle char events from popup - delegate to internal
        handler."""
        self._on_char(event)

    def _on_set_focus(self, event):
        """Handle focus gain with proper subfield preservation.

        When returning from popup, preserve current subfield focus.
        When tabbing into control, focus first or last subfield based on
        direction."""
        self._has_focus = True
        self._focus_stamp = time.time()
        # Don't reset subfield focus when returning from popup
        if self._returning_from_popup:
            self._returning_from_popup = False
        else:
            # Set focus to first or last subfield based on Tab direction
            if self._field_list:
                if wx.GetKeyState(wx.WXK_SHIFT):
                    self._focus = self._field_list[-1]
                else:
                    self._focus = self._field_list[0]
                self._focus.reset_state()
        self.Refresh()
        event.Skip()

    def _on_kill_focus(self, event):
        """Handle focus loss - clear visual focus state.

        Note: Don't dismiss popup here - popup handles its own dismissal
        via EVT_ACTIVATE. Calling dismiss_popup() here would break
        dropdowns."""
        self._has_focus = False
        if self._focus:
            # Clamp + validate before losing focus
            self._focus.SetValue(self._focus.GetValue())
            self._focus.reset_state()  # Clear any partial digit entry
        self.Refresh()
        self.notify_value_changed()
        event.Skip()

    def validate_change(self, field, value):
        """Override in subclasses to validate field changes (e.g., clamp
        day for month)."""
        return value

    def get_field_value(self, name):
        field = self._fields.get(name)
        return field.GetValue() if field else 0

    def set_field_value(self, name, value):
        field = self._fields.get(name)
        if field:
            field.SetValue(value)

    def SetFocus(self):
        super().SetFocus()

    def SetReadOnly(self, read_only=True):
        """Set read-only mode. Shows values greyed out but visible, not
        editable."""
        self._read_only = read_only
        # Update window's focusability to match read-only state
        self.SetCanFocus(not read_only)
        self.Refresh()

    def IsReadOnly(self):
        """Return whether control is in read-only mode."""
        return self._read_only

    def AcceptsFocusFromKeyboard(self):
        """Skip this control when tabbing if it's read-only or
        disabled."""
        if self._read_only or not self.IsEnabled():
            return False
        return super().AcceptsFocusFromKeyboard()

    def notify_value_changed(self):
        """Fire EVT_VALUE_CHANGED event to notify listeners of value
        change."""
        event = ValueChangedEvent(self)
        wx.PostEvent(self, event)


class DurationCtrl(MaskedFieldsCtrl):
    """Duration control: DDDd HH:MM[:SS] with translatable 'd' suffix.

    Args:
        parent: Parent window
        days, hours, minutes, seconds: Initial values
        day_choices: Dropdown choices for days:
            - None (default): Use defaults [0, 1, 2, 3, 5, 7, 14, 21,
              28, 30, 60, 90]
            - list: Use that specific list
            - False: No dropdown
        hour_choices: Dropdown choices for hours:
            - None (default): Use defaults [0, 1, 2, 3, 4, 5, 6, 8, 10,
              12, 16, 20]
            - list: Use that specific list
            - False: No dropdown
        minute_choices: Dropdown choices for minutes:
            - None (default): Use defaults from settings (based on
              effortminuteinterval)
            - list: Use that specific list
            - False: No dropdown
        show_seconds: If True, include seconds field (default False)
        second_choices: Dropdown choices for seconds:
            - None (default): Use defaults from settings (based on
              effortsecondinterval)
            - list: Use that specific list
            - False: No dropdown
    """

    def __init__(
        self,
        parent,
        days=0,
        hours=0,
        minutes=0,
        seconds=0,
        day_choices=None,
        hour_choices=None,
        minute_choices=None,
        show_seconds=False,
        second_choices=None,
    ):
        self._show_seconds = show_seconds

        # Resolve day choices: None=defaults, False=no dropdown,
        # list=use as-is
        if day_choices is None:
            day_choices = get_default_day_choices()
        elif day_choices is False:
            day_choices = None

        # Resolve hour choices: None=defaults, False=no dropdown,
        # list=use as-is
        if hour_choices is None:
            hour_choices = get_default_duration_hour_choices()
        elif hour_choices is False:
            hour_choices = None

        # Resolve minute choices: None=defaults, False=no dropdown,
        # list=use as-is
        if minute_choices is None:
            minute_choices = get_default_minute_choices()
        elif minute_choices is False:
            minute_choices = None

        # Resolve second choices: None=defaults, False=no dropdown,
        # list=use as-is
        if second_choices is None:
            second_choices = get_default_second_choices()
        elif second_choices is False:
            second_choices = None

        elements = [
            ("day", days, day_choices),
            ("literal", _("d") + " "),
            ("hour", hours, hour_choices),
            ("literal", ":"),
            ("minute", minutes, minute_choices),
        ]

        if show_seconds:
            elements.append(("literal", ":"))
            elements.append(("second", seconds, second_choices))

        self._negative = False
        super().__init__(parent, elements)

    def get_duration(self):
        result = date.TimeDelta(
            days=self.get_field_value("day"),
            hours=self.get_field_value("hour"),
            minutes=self.get_field_value("minute"),
        )
        if self._show_seconds:
            result += date.TimeDelta(seconds=self.get_field_value("second"))
        if self._negative:
            result = -result
        return result

    def get_time_delta(self):
        """Alias for get_duration for consistency with other
        controls."""
        return self.get_duration()

    def set_duration(self, duration):
        """Set the duration value.

        Args:
            duration: timedelta or None (defaults to zero)
        """
        if duration is None:
            duration = date.TimeDelta()
        total = int(duration.total_seconds())
        negative = total < 0
        total = abs(total)
        days, remainder = divmod(total, 86400)
        hours, remainder = divmod(remainder, 3600)
        minutes, seconds = divmod(remainder, 60)

        self._negative = negative
        day_field = self._fields.get("day")
        if day_field:
            day_field._negative_prefix = negative
        self.set_field_value("day", days)
        self.set_field_value("hour", hours)
        self.set_field_value("minute", minutes)
        if self._show_seconds:
            self.set_field_value("second", seconds)
        self.notify_value_changed()

    def GetValue(self):
        """Alias for get_duration for AttributeSync compatibility."""
        return self.get_duration()

    def SetValue(self, duration):
        """Alias for set_duration for AttributeSync compatibility."""
        self.set_duration(duration)


class DurationCtrlVerbose(MaskedFieldsCtrl):
    """Duration control with full word suffixes: 000 days 00 hours 00
    mins [00 secs].

    Not used by the application: a test playground, shown in the demo,
    kept for an option with worded durations
    (docs/DATETIME_CONTROLS.md#durationctrlverbose).

    Args:
        parent: Parent window
        days, hours, minutes, seconds: Initial values
        day_choices: Dropdown choices for days:
            - None (default): Use defaults [0, 1, 2, 3, 5, 7, 14, 21,
              28, 30, 60, 90]
            - list: Use that specific list
            - False: No dropdown
        hour_choices: Dropdown choices for hours:
            - None (default): Use defaults [0, 1, 2, 3, 4, 5, 6, 8, 10,
              12, 16, 20]
            - list: Use that specific list
            - False: No dropdown
        minute_choices: Dropdown choices for minutes:
            - None (default): Use defaults from settings (based on
              effortminuteinterval)
            - list: Use that specific list
            - False: No dropdown
        show_seconds: If True, include seconds field (default False)
        second_choices: Dropdown choices for seconds:
            - None (default): Use defaults from settings (based on
              effortsecondinterval)
            - list: Use that specific list
            - False: No dropdown
    """

    def __init__(
        self,
        parent,
        days=0,
        hours=0,
        minutes=0,
        seconds=0,
        day_choices=None,
        hour_choices=None,
        minute_choices=None,
        show_seconds=False,
        second_choices=None,
    ):
        self._show_seconds = show_seconds

        # Resolve day choices: None=defaults, False=no dropdown,
        # list=use as-is
        if day_choices is None:
            day_choices = get_default_day_choices()
        elif day_choices is False:
            day_choices = None

        # Resolve hour choices: None=defaults, False=no dropdown,
        # list=use as-is
        if hour_choices is None:
            hour_choices = get_default_duration_hour_choices()
        elif hour_choices is False:
            hour_choices = None

        # Resolve minute choices: None=defaults, False=no dropdown,
        # list=use as-is
        if minute_choices is None:
            minute_choices = get_default_minute_choices()
        elif minute_choices is False:
            minute_choices = None

        # Resolve second choices: None=defaults, False=no dropdown,
        # list=use as-is
        if second_choices is None:
            second_choices = get_default_second_choices()
        elif second_choices is False:
            second_choices = None

        elements = [
            ("day", days, day_choices),
            ("literal", " " + _("days") + " "),
            ("hour", hours, hour_choices),
            ("literal", " " + _("hours") + " "),
            ("minute", minutes, minute_choices),
            ("literal", " " + _("mins")),
        ]

        if show_seconds:
            elements.append(("literal", " "))
            elements.append(("second", seconds, second_choices))
            elements.append(("literal", " " + _("secs")))

        self._negative = False
        super().__init__(parent, elements)

    def get_duration(self):
        result = date.TimeDelta(
            days=self.get_field_value("day"),
            hours=self.get_field_value("hour"),
            minutes=self.get_field_value("minute"),
        )
        if self._show_seconds:
            result += date.TimeDelta(seconds=self.get_field_value("second"))
        if self._negative:
            result = -result
        return result

    def get_time_delta(self):
        """Alias for get_duration for consistency with other
        controls."""
        return self.get_duration()

    def set_duration(self, duration):
        """Set the duration value.

        Args:
            duration: timedelta or None (defaults to zero)
        """
        if duration is None:
            duration = date.TimeDelta()
        total = int(duration.total_seconds())
        negative = total < 0
        total = abs(total)
        days, remainder = divmod(total, 86400)
        hours, remainder = divmod(remainder, 3600)
        minutes, seconds = divmod(remainder, 60)

        self._negative = negative
        day_field = self._fields.get("day")
        if day_field:
            day_field._negative_prefix = negative
        self.set_field_value("day", days)
        self.set_field_value("hour", hours)
        self.set_field_value("minute", minutes)
        if self._show_seconds:
            self.set_field_value("second", seconds)
        self.notify_value_changed()

    def GetValue(self):
        """Alias for get_duration for AttributeSync compatibility."""
        return self.get_duration()

    def SetValue(self, duration):
        """Alias for set_duration for AttributeSync compatibility."""
        self.set_duration(duration)


class TimeCtrl(MaskedFieldsCtrl):
    """Simple time control: HH:MM (24-hour) or HH:MM AM/PM (12-hour).

    Supports both 24-hour and 12-hour time formats. The format can be
    specified explicitly or determined from settings.

    Args:
        parent: Parent window
        hours, minutes: Initial values (always in 24-hour format
            internally)
        time_format: "24" for 24-hour, "12" for 12-hour with AM/PM, None
            to use settings
    """

    def __init__(
        self,
        parent,
        hours=0,
        minutes=0,
        time_format=None,
    ):
        # Determine time format from parameter or settings
        if time_format is not None:
            self._time_format = (
                time_format if time_format in ("24", "12") else "24"
            )
        else:
            self._time_format = get_effective_time_format()

        if self._time_format == "12":
            # 12-hour format: convert 24h to 12h display
            hour12, period = self._to12_hour(hours)
            elements = [
                ("hour12", hour12),
                ("literal", ":"),
                ("minute", minutes),
                ("literal", " "),
                ("period", period),
            ]
        else:
            # 24-hour format (default)
            elements = [
                ("hour", hours),
                ("literal", ":"),
                ("minute", minutes),
            ]

        super().__init__(parent, elements)

    def _to12_hour(self, hour24):
        """Convert 24-hour to 12-hour format. Returns (hour12,
        period)."""
        if hour24 == 0:
            return (12, 0)  # 12 AM
        elif hour24 < 12:
            return (hour24, 0)  # AM
        elif hour24 == 12:
            return (12, 1)  # 12 PM
        else:
            return (hour24 - 12, 1)  # PM

    def _to24_hour(self, hour12, period):
        """Convert 12-hour to 24-hour format."""
        if hour12 == 12:
            return 0 if period == 0 else 12  # 12 AM = 0, 12 PM = 12
        else:
            return hour12 if period == 0 else hour12 + 12

    def GetTime(self):
        if self._time_format == "12":
            hour12 = self.get_field_value("hour12")
            period = self.get_field_value("period")
            hour24 = self._to24_hour(hour12, period)
            return datetime.time(
                hour=hour24, minute=self.get_field_value("minute")
            )
        else:
            return datetime.time(
                hour=self.get_field_value("hour"),
                minute=self.get_field_value("minute"),
            )

    def SetTime(self, t):
        """Set the time value.

        Args:
            t: datetime.time or None (defaults to 00:00)
        """
        if t is None:
            t = datetime.time()
        if self._time_format == "12":
            hour12, period = self._to12_hour(t.hour)
            self.set_field_value("hour12", hour12)
            self.set_field_value("period", period)
        else:
            self.set_field_value("hour", t.hour)
        self.set_field_value("minute", t.minute)


class TimeWithSecondsCtrl(MaskedFieldsCtrl):
    """Time control with seconds: HH:MM:SS (24-hour) or HH:MM:SS AM/PM
    (12-hour).

    Supports both 24-hour and 12-hour time formats. The format can be
    specified explicitly or determined from settings.

    Args:
        parent: Parent window
        hours, minutes, seconds: Initial values (always in 24-hour
            format internally)
        time_format: "24" for 24-hour, "12" for 12-hour with AM/PM, None
            to use settings
    """

    def __init__(
        self,
        parent,
        hours=0,
        minutes=0,
        seconds=0,
        time_format=None,
    ):
        # Determine time format from parameter or settings
        if time_format is not None:
            self._time_format = (
                time_format if time_format in ("24", "12") else "24"
            )
        else:
            self._time_format = get_effective_time_format()

        if self._time_format == "12":
            # 12-hour format: convert 24h to 12h display
            hour12, period = self._to12_hour(hours)
            elements = [
                ("hour12", hour12),
                ("literal", ":"),
                ("minute", minutes),
                ("literal", ":"),
                ("second", seconds),
                ("literal", " "),
                ("period", period),
            ]
        else:
            # 24-hour format (default)
            elements = [
                ("hour", hours),
                ("literal", ":"),
                ("minute", minutes),
                ("literal", ":"),
                ("second", seconds),
            ]

        super().__init__(parent, elements)

    def _to12_hour(self, hour24):
        """Convert 24-hour to 12-hour format. Returns (hour12,
        period)."""
        if hour24 == 0:
            return (12, 0)  # 12 AM
        elif hour24 < 12:
            return (hour24, 0)  # AM
        elif hour24 == 12:
            return (12, 1)  # 12 PM
        else:
            return (hour24 - 12, 1)  # PM

    def _to24_hour(self, hour12, period):
        """Convert 12-hour to 24-hour format."""
        if hour12 == 12:
            return 0 if period == 0 else 12  # 12 AM = 0, 12 PM = 12
        else:
            return hour12 if period == 0 else hour12 + 12

    def GetTime(self):
        if self._time_format == "12":
            hour12 = self.get_field_value("hour12")
            period = self.get_field_value("period")
            hour24 = self._to24_hour(hour12, period)
            return datetime.time(
                hour=hour24,
                minute=self.get_field_value("minute"),
                second=self.get_field_value("second"),
            )
        else:
            return datetime.time(
                hour=self.get_field_value("hour"),
                minute=self.get_field_value("minute"),
                second=self.get_field_value("second"),
            )

    def SetTime(self, t):
        """Set the time value.

        Args:
            t: datetime.time or None (defaults to 00:00:00)
        """
        if t is None:
            t = datetime.time()
        if self._time_format == "12":
            hour12, period = self._to12_hour(t.hour)
            self.set_field_value("hour12", hour12)
            self.set_field_value("period", period)
        else:
            self.set_field_value("hour", t.hour)
        self.set_field_value("minute", t.minute)
        self.set_field_value("second", t.second)


class _CalendarComboPopup(wx.ComboPopup):
    """ComboPopup adapter for the custom-painted calendar.

    Wraps the calendar painting/interaction logic into the wx.ComboPopup
    interface, so it can be used with wx.ComboCtrl.
    The ComboCtrl provides the native dropdown button and manages the
    popup window (including Wayland-safe positioning).
    """

    def __init__(self, min_date=None, max_date=None):
        super().__init__()
        self._min_date = min_date
        self._max_date = max_date
        self._panel = None
        self._selection = datetime.date.today()
        self._highlighted_date = self._selection
        self._year = self._selection.year
        self._month = self._selection.month
        self._max_dim = None
        self._font = None
        self._days = []
        self._win = None

    def Create(self, parent):
        self._panel = wx.Panel(parent, style=wx.BORDER_NONE)
        self._panel.Bind(wx.EVT_PAINT, self._on_paint)
        self._panel.Bind(wx.EVT_LEFT_UP, self._on_left_up)
        self._panel.Bind(wx.EVT_MOTION, self._on_motion)
        self._panel.Bind(wx.EVT_LEAVE_WINDOW, self._on_leave_window)
        self._panel.Bind(wx.EVT_CHAR, self._on_char)
        patterns.Publisher().register_observer(
            self._on_colours_changed, event_type="calendar.colours.changed"
        )
        return True

    def GetControl(self):
        return self._panel

    def SetStringValue(self, val):
        """Parse date string from ComboCtrl text field."""
        pass  # We don't use the text field for date parsing

    def GetStringValue(self):
        """Return selected date as string."""
        return str(self._highlighted_date) if self._highlighted_date else ""

    def GetAdjustedSize(self, min_width, pref_height, max_height):
        if self._panel is None:
            return wx.Size(min_width, pref_height)
        dc = wx.ClientDC(self._panel)
        size = self._get_extent(dc)
        return size

    def _get_date_combo_custom_ctrl(self):
        """Get the DateComboCustomCtrl (ComboCtrl) that owns this
        popup."""
        combo = self.GetComboCtrl()
        if combo:
            if hasattr(combo, "_date_ctrl") and hasattr(
                combo, "_set_date_from_calendar"
            ):
                return combo
        return None

    def OnPopup(self):
        """Called when popup is shown - sync selection from parent or
        text."""
        dc2 = self._get_date_combo_custom_ctrl()
        if dc2:
            self._selection = dc2._date_ctrl.GetDate()
            self._font = dc2._date_ctrl.GetFont()
        else:
            # Standalone ComboCtrl - try to parse date from text field
            combo = self.GetComboCtrl()
            if combo:
                self._font = combo.GetFont()
                text = combo.GetValue().strip()
                if text:
                    try:
                        self._selection = datetime.date.fromisoformat(text)
                    except (ValueError, AttributeError):
                        pass
        self._highlighted_date = self._selection
        self._year = self._selection.year
        self._month = self._selection.month
        if self._panel:
            dc = wx.ClientDC(self._panel)
            self._panel.SetMinSize(self._get_extent(dc))

    def DestroyPopup(self):
        patterns.Publisher().remove_observer(
            self._on_colours_changed, event_type="calendar.colours.changed"
        )

    def _on_colours_changed(self, event):
        if self._panel:
            self._panel.Refresh()

    def _on_char(self, event):
        key_code = event.GetKeyCode()
        if key_code in (wx.WXK_ESCAPE, wx.WXK_F4):
            self.Dismiss()
        elif key_code == wx.WXK_RETURN:
            dc2 = self._get_date_combo_custom_ctrl()
            if dc2:
                dc2._set_date_from_calendar(self._highlighted_date)
            self.Dismiss()
        elif key_code == wx.WXK_LEFT:
            self._move_highlight(datetime.timedelta(days=-1))
        elif key_code == wx.WXK_RIGHT:
            self._move_highlight(datetime.timedelta(days=1))
        elif key_code == wx.WXK_UP:
            self._move_highlight(datetime.timedelta(days=-7))
        elif key_code == wx.WXK_DOWN:
            self._move_highlight(datetime.timedelta(days=7))
        else:
            event.Skip()

    def _move_highlight(self, delta):
        new_date = self._highlighted_date + delta
        if self._min_date is not None and new_date < self._min_date:
            wx.Bell()
            return
        if self._max_date is not None and new_date > self._max_date:
            wx.Bell()
            return
        if new_date.year < 1 or new_date.year > 9999:
            wx.Bell()
            return
        self._highlighted_date = new_date
        if (
            self._highlighted_date.year != self._year
            or self._highlighted_date.month != self._month
        ):
            self._year = self._highlighted_date.year
            self._month = self._highlighted_date.month
            dc = wx.ClientDC(self._panel)
            self._panel.SetMinSize(self._get_extent(dc))
            self._panel.GetParent().Layout()
        self._panel.Refresh()

    # --- Calendar painting and interaction ---

    def _get_extent(self, dc):
        if self._font:
            dc.SetFont(self._font)
        w, h = 0, 0
        for month in range(1, 13):
            header = datetime.date(
                year=self._year, month=month, day=11
            ).strftime("%B %Y")
            tw, th = dc.GetTextExtent(header)
            w = max(w, tw)
            h = max(h, th)

        lines = monthcalendarex(self._year, self._month, weeks=1)
        self._max_dim = 0
        for line in lines:
            for year, month, day in line:
                tw, th = dc.GetTextExtent("%d" % day)
                self._max_dim = max(self._max_dim, tw, th)

        for hdr in calendar.weekheader(2).split():
            tw, th = dc.GetTextExtent(hdr)
            self._max_dim = max(self._max_dim, tw, th)

        self._max_dim += 4
        content_offset_x, content_offset_y = get_text_ctrl_content_offset()
        return wx.Size(
            max(w + 48 + 4, self._max_dim * len(lines[0]))
            + content_offset_x * 2,
            h + 2 + self._max_dim * (len(lines) + 1) + content_offset_y * 2,
        )

    def _on_paint(self, event):
        win = event.GetEventObject()
        dc = wx.PaintDC(win)
        w, h = win.GetClientSize()
        renderer = wx.RendererNative.Get()

        renderer.DrawTextCtrl(win, dc, wx.Rect(0, 0, w, h), wx.CONTROL_FOCUSED)

        content_offset_x, content_offset_y = get_text_ctrl_content_offset()
        content_w = w - content_offset_x * 2

        if self._font:
            dc.SetFont(self._font)
        self._win = win

        colours = get_calendar_colours()

        text_colour = wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT)
        dc.SetPen(wx.Pen(text_colour))
        dc.SetBrush(wx.Brush(text_colour))
        dc.SetTextForeground(text_colour)

        header = datetime.date(
            year=self._year, month=self._month, day=1
        ).strftime("%B %Y")
        tw, th = dc.GetTextExtent(header)
        dc.DrawText(
            header,
            content_offset_x + (content_w - 48 - tw) // 2,
            content_offset_y,
        )

        button_dim = min(th, 10)

        cx = w - content_offset_x - 24
        cy = content_offset_y + th // 2 + 1

        gc = wx.GraphicsContext.Create(dc)
        gc.SetPen(gc.CreatePen(wx.Pen(text_colour)))
        gc.SetBrush(gc.CreateBrush(wx.Brush(text_colour)))

        # Prev month button (left arrow)
        if self._month != 1 or self._year != 1:
            gp = gc.CreatePath()
            xinf = w - content_offset_x - 48 + 16 - button_dim
            xsup = w - content_offset_x - 48 + 16
            yinf = content_offset_y + th / 2 + 1 - button_dim / 2

            gp.MoveToPoint(xinf, content_offset_y + th // 2 + 1)
            gp.AddArc(
                cx,
                cy,
                math.sqrt(
                    (xsup - cx) * (xsup - cx) + (yinf - cy) * (yinf - cy)
                ),
                math.pi * 3 / 4,
                math.pi * 5 / 4,
                True,
            )
            gc.DrawPath(gp)

        # Next month button (right arrow)
        if self._month != 12 or self._year != 9999:
            gp = gc.CreatePath()
            xinf = w - content_offset_x - 16
            xsup = w - content_offset_x - 16 + button_dim
            yinf = content_offset_y + th / 2 + 1 - button_dim / 2

            gp.MoveToPoint(xsup, content_offset_y + th // 2 + 1)
            gp.AddArc(
                cx,
                cy,
                math.sqrt(
                    (xinf - cx) * (xinf - cx) + (yinf - cy) * (yinf - cy)
                ),
                math.pi / 4,
                -math.pi / 4,
                False,
            )
            gc.DrawPath(gp)

        # Today button (circle)
        gp = gc.CreatePath()
        gp.AddArc(cx, cy, button_dim * 3 / 4, 0, math.pi * 2, True)
        gc.DrawPath(gp)

        y = content_offset_y + th + 2

        # Weekday headers
        hdr_bg = colours["weekday_header_bg"]
        dc.SetPen(wx.Pen(hdr_bg))
        dc.SetBrush(wx.Brush(hdr_bg))
        dc.DrawRectangle(content_offset_x, y, self._max_dim * 7, self._max_dim)
        dc.SetTextForeground(colours["weekday_header_fg"])
        for idx, hdr in enumerate(calendar.weekheader(2).split()):
            tw, th_hdr = dc.GetTextExtent(hdr)
            dc.DrawText(
                hdr,
                content_offset_x
                + self._max_dim * idx
                + int((self._max_dim - tw) // 2),
                y + int((self._max_dim - th_hdr) // 2),
            )

        y += self._max_dim

        # Days
        self._days = []
        for line in monthcalendarex(self._year, self._month, weeks=1):
            x = content_offset_x
            for day_index, (year, month, day) in enumerate(line):
                dt = datetime.date(year=year, month=month, day=day)
                active = (self._min_date is None or dt >= self._min_date) and (
                    self._max_date is None or dt <= self._max_date
                )
                this_month = year == self._year and month == self._month

                dc.SetPen(wx.Pen(text_colour))
                dc.SetTextForeground(
                    colours["weekend_day_fg"]
                    if (day_index + calendar.firstweekday()) % 7 in [5, 6]
                    else text_colour
                )

                if not active:
                    inactive_bg = wx.SystemSettings.GetColour(
                        wx.SYS_COLOUR_BTNFACE
                    )
                    dc.SetPen(wx.Pen(inactive_bg))
                    dc.SetBrush(wx.Brush(inactive_bg))
                    dc.DrawRectangle(x, y, self._max_dim, self._max_dim)
                elif not this_month:
                    other_month_bg = (
                        colours["other_month_bg"]
                        if colours["other_month_bg"] is not None
                        else wx.SystemSettings.GetColour(wx.SYS_COLOUR_BTNFACE)
                    )
                    dc.SetPen(wx.Pen(other_month_bg))
                    dc.SetBrush(wx.Brush(other_month_bg))
                    dc.DrawRectangle(x, y, self._max_dim, self._max_dim)

                is_highlighted = dt == self._highlighted_date and active

                if is_highlighted:
                    draw_focus_rect(
                        self._win, dc, x, y, self._max_dim, self._max_dim
                    )
                    dc.SetTextForeground(
                        wx.SystemSettings.GetColour(
                            wx.SYS_COLOUR_HIGHLIGHTTEXT
                        )
                    )

                now = datetime.datetime.now()
                if (dt.year, dt.month, dt.day) == (
                    now.year,
                    now.month,
                    now.day,
                ):
                    dc.SetPen(wx.Pen(colours["today_border"]))
                    dc.SetBrush(wx.TRANSPARENT_BRUSH)
                    dc.DrawRectangle(x, y, self._max_dim, self._max_dim)

                label = "%d" % day
                tw, th_day = dc.GetTextExtent(label)
                dc.DrawText(
                    label,
                    x + (self._max_dim - tw) // 2,
                    y + (self._max_dim - th_day) // 2,
                )

                if active:
                    self._days.append((x, y, (year, month, day)))
                x += self._max_dim
            y += self._max_dim

    def _on_left_up(self, event):
        w, h = self._panel.GetClientSize()
        content_offset_x, content_offset_y = get_text_ctrl_content_offset()

        dc = wx.ClientDC(self._panel)
        if self._font:
            dc.SetFont(self._font)
        header = datetime.date(
            year=self._year, month=self._month, day=1
        ).strftime("%B %Y")
        tw, th = dc.GetTextExtent(header)

        # Buttons area (top right)
        if (
            event.GetY() < content_offset_y + th + 2
            and event.GetX() > w - content_offset_x - 48
        ):
            if event.GetX() < w - content_offset_x - 48 + 16 and (
                self._month != 1 or self._year != 1
            ):
                if self._month == 1:
                    self._year -= 1
                    self._month = 12
                else:
                    self._month -= 1
            elif event.GetX() < w - content_offset_x - 48 + 32:
                today = datetime.datetime.now()
                self._year = today.year
                self._month = today.month
            elif self._month != 12 or self._year != 9999:
                if self._month == 12:
                    self._year += 1
                    self._month = 1
                else:
                    self._month += 1
            dc2 = wx.ClientDC(self._panel)
            self._panel.SetMinSize(self._get_extent(dc2))
            self._panel.GetParent().Layout()
            self._panel.Refresh()
            return

        # Day selection
        for x, y, (year, month, day) in self._days:
            if (
                event.GetX() >= x
                and event.GetX() < x + self._max_dim
                and event.GetY() >= y
                and event.GetY() < y + self._max_dim
            ):
                dc2 = self._get_date_combo_custom_ctrl()
                if dc2:
                    dc2._set_date_from_calendar(
                        datetime.date(year=year, month=month, day=day)
                    )
                self.Dismiss()
                break

    def _on_motion(self, event):
        new_highlight = None
        for x, y, (year, month, day) in self._days:
            if (
                event.GetX() >= x
                and event.GetX() < x + self._max_dim
                and event.GetY() >= y
                and event.GetY() < y + self._max_dim
            ):
                new_highlight = datetime.date(year=year, month=month, day=day)
                break
        if (
            new_highlight is not None
            and new_highlight != self._highlighted_date
        ):
            self._highlighted_date = new_highlight
            self._panel.Refresh()

    def _on_leave_window(self, event):
        pass


class _EmbeddedFieldsMixin:
    """Masked fields inside a ComboCtrl, which owns the drop-down button
    and the popup: these only edit, navigate and paint.

    - No frame of their own (_draw_frame = False)
    - No popup of their own: F4 and Enter open the ComboCtrl's
      (_combo_ctrl), a click only moves to another field
    """

    _combo_ctrl = None

    def _on_paint(self, event):
        """Paint override for embedded context.

        Uses IsThisEnabled() (own state) instead of IsEnabled() (parent
        chain) so that disabling the parent ComboCtrl for read-only
        visuals doesn't trigger the "N/A" branch. Only a direct
        Enable(False) on the ComboCtrl (which propagates to this
        control's own state) shows "N/A".

        No frame drawing - the parent ComboCtrl provides the frame.
        """
        dc = wx.PaintDC(self)
        w, h = self.GetClientSize()
        dc.SetFont(self.GetFont())
        x_off, y_off = self._get_content_offset()

        if self._read_only:
            # Read-only: greyed values (standalone or inside disabled
            # ComboCtrl)
            dc.SetTextForeground(
                wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
            )
            for widget, x, y, ww, hh in self._widgets:
                if isinstance(widget, str):
                    dc.DrawText(widget, int(x + x_off), int(y + y_off))
                else:
                    widget.paint_value(dc, x + x_off, y + y_off, ww, hh)
        elif not self.IsThisEnabled():
            # Disabled (checkbox unchecked): show "N/A" centered
            text = "N/A"
            tw, th = dc.GetTextExtent(text)
            dc.SetTextForeground(
                wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
            )
            dc.DrawText(text, (w - tw) // 2, (h - th) // 2)
        else:
            # Normal editable
            has_focus = self._has_focus
            text_colour = wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT)
            for widget, x, y, ww, hh in self._widgets:
                if isinstance(widget, str):
                    dc.SetTextForeground(text_colour)
                    dc.DrawText(widget, int(x + x_off), int(y + y_off))
                else:
                    if widget == self._focus and has_focus:
                        draw_focus_rect(self, dc, x + x_off, y + y_off, ww, hh)
                        dc.SetTextForeground(
                            wx.SystemSettings.GetColour(
                                wx.SYS_COLOUR_HIGHLIGHTTEXT
                            )
                        )
                    else:
                        dc.SetTextForeground(text_colour)
                    widget.paint_value(dc, x + x_off, y + y_off, ww, hh)

    def _tab_out(self, forward):
        """Leave the field as Tab does. On Windows and macOS from the
        combo box around it, as wxComboCtrl moves on with Tab
        (src/common/combocmn.cpp): Navigate() from the field went to
        the combo box, which is no tab container there, and the
        focus stayed. GTK moves the focus itself, and Shift+Tab
        there passes the combo box's hidden text field."""
        if wx.Platform == "__WXGTK__" or self._combo_ctrl is None:
            self.Navigate(forward)
        else:
            skipfocus.navigate_from(self._combo_ctrl, forward)

    def _on_char(self, event):
        """Handle keyboard input - F4/Enter open parent ComboCtrl
        popup."""
        if not self._focus:
            event.Skip()
            return

        key_code = event.GetKeyCode()

        # Tab exits control (always allowed, even in read-only mode)
        if key_code == wx.WXK_TAB:
            self._tab_out(not event.ShiftDown())
            return

        # Block all other input in read-only mode
        if self._read_only:
            return

        # Escape - nothing to dismiss, let parent handle it
        if key_code == wx.WXK_ESCAPE:
            event.Skip()
            return

        # F4/Enter open the parent ComboCtrl popup
        if key_code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER, wx.WXK_F4):
            if self._combo_ctrl:
                self._combo_ctrl.Popup()
            return

        # Left/Right arrows navigate between subfields
        if key_code == wx.WXK_LEFT:
            self._focus_prev_field()
            return
        if key_code == wx.WXK_RIGHT:
            self._focus_next_field()
            return

        # Let the focused field handle the key (Up/Down for
        # increment/decrement)
        if self._focus.handle_key(event):
            return

        event.Skip()

    def _on_left_up(self, event):
        """Click changes subfield focus only - no popup."""
        if self._read_only:
            event.Skip()
            return

        pt = event.GetPosition()
        x_off, y_off = self._get_content_offset()

        for widget, x, y, w, h in self._widgets:
            if isinstance(widget, NumericField):
                if (x + x_off) <= pt.x <= (x + x_off) + w and (
                    y + y_off
                ) <= pt.y <= (y + y_off) + h:
                    # Clamp + validate old field before leaving
                    if self._focus and self._focus != widget:
                        self._focus.SetValue(self._focus.GetValue())
                    self._focus = widget
                    self._focus.reset_state()
                    self.SetFocus()
                    self.Refresh()
                    return

        event.Skip()

    def _open_popup_for_focused_field(self):
        """No-op - embedded control has no field dropdown popups."""
        pass

    def dismiss_popup(self):
        """No-op - embedded control owns no popups."""
        pass


class DateCtrl(_EmbeddedFieldsMixin, MaskedFieldsCtrl):
    """Date control designed for embedding inside a ComboCtrl.

    The parent ComboCtrl owns the dropdown - this control only handles
    subfield editing, keyboard navigation, and date validation.
    """

    def __init__(
        self,
        parent,
        combo_ctrl,
        year=None,
        month=None,
        day=None,
        min_date=None,
        max_date=None,
        date_format=None,
    ):
        # Default to today's date
        today = datetime.date.today()
        if year is None:
            year = today.year
        if month is None:
            month = today.month
        if day is None:
            day = today.day

        self._min_date = min_date
        self._max_date = max_date
        self._combo_ctrl = combo_ctrl

        # Get date format: use explicit override, or read from settings,
        # or detect from locale
        if date_format is not None:
            field_order, separator = get_locale_date_format(
                override=date_format if date_format else None
            )
        else:
            field_order, separator = get_effective_date_format()

        # Map field names to their values
        field_values = {
            "year": year,
            "month": month,
            "date_day": day,
        }

        # Build elements list based on locale order
        elements = []
        for i, field_name in enumerate(field_order):
            if i > 0:
                elements.append(("literal", separator))
            elements.append((field_name, field_values[field_name]))

        super().__init__(parent, elements)
        self._draw_frame = False

    def validate_change(self, field, value):
        """Validate date changes, adjusting day if needed for month/year
        changes."""
        year = self.get_field_value("year")
        month = self.get_field_value("month")
        day = self.get_field_value("date_day")

        max_day = calendar.monthrange(year, month)[1]
        if day > max_day:
            day = max_day
            self.set_field_value("date_day", day)

        return value

    def GetDate(self):
        """Get the current date value."""
        return datetime.date(
            year=self.get_field_value("year"),
            month=self.get_field_value("month"),
            day=self.get_field_value("date_day"),
        )

    def SetDate(self, d):
        """Set the date value.

        Args:
            d: datetime.date or None (defaults to today)
        """
        if d is None:
            d = datetime.date.today()
        self.set_field_value("year", d.year)
        self.set_field_value("month", d.month)
        self.set_field_value("date_day", d.day)


class _FieldsComboCtrl(wx.ComboCtrl):
    """Masked fields (_EmbeddedFieldsMixin) inside a ComboCtrl, which
    provides the native dropdown button and manages the popup's
    position (also on Wayland).

    Args:
        popup: The wx.ComboPopup
        create_field: Makes the fields, given their parent
    """

    def __init__(self, parent, popup, create_field):
        super().__init__(parent)
        self._popup = popup
        self.SetPopupControl(popup)
        self._field = create_field(self)

        # Derive horizontal padding from the vertical padding the
        # ComboCtrl naturally adds around the text area
        # (theme-dependent).
        field_w, field_h = self._field._natural_size
        std_h = self.GetBestSize().height
        self._padding = max(0, (std_h - field_h) // 2)
        combo_w = field_w + 2 * self._padding + self.GetButtonSize().width
        self.SetMinSize(wx.Size(combo_w, std_h))

        # Redirect focus from ComboCtrl's text control to the fields
        # so the caret never appears in the hidden text field.
        self._redirecting_focus = False
        self._tabbing_out = False
        self._popup_was_shown = False
        text_ctrl = self.GetTextCtrl()
        if text_ctrl:
            text_ctrl.Bind(wx.EVT_SET_FOCUS, self._on_text_ctrl_focus)

        # Intercept Shift+Tab from the fields: set _tabbing_out flag
        # so _on_text_ctrl_focus knows to pass focus through instead of
        # redirecting back to them.
        orig_navigate = self._field.Navigate

        def _navigate_with_flag(forward=True):
            if not forward:
                self._tabbing_out = True
            return orig_navigate(forward)

        self._field.Navigate = _navigate_with_flag

        # Intercept any text the ComboCtrl auto-inserts (e.g. on popup
        # dismiss)
        self.Bind(wx.EVT_TEXT, self._on_combo_text)

        # Track when popup opens (covers both F4/Enter and button click)
        self.Bind(wx.EVT_COMBOBOX_DROPDOWN, self._on_popup_open)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)

        # Position the fields on resize
        self.Bind(wx.EVT_SIZE, self._on_size)
        # Also do initial positioning after layout settles
        patterns.later.soon(self, self._position_field)

    def _on_text_ctrl_focus(self, event):
        """Redirect focus from ComboCtrl's text control to the
        fields."""
        if self._redirecting_focus:
            return
        if self._tabbing_out:
            self._tabbing_out = False
            patterns.later.soon(
                self.GetTextCtrl(), self.GetTextCtrl().Navigate, False
            )
            return
        if self._popup_was_shown:
            self._field._returning_from_popup = True
            self._popup_was_shown = False
        self._redirecting_focus = True
        self._field.SetFocus()
        self._redirecting_focus = False

    def _on_combo_text(self, event):
        """Clear any text the ComboCtrl auto-inserts on popup
        dismiss."""
        if not self:
            return  # Sent once more while the control is destroyed
        if self.GetValue():
            self.ChangeValue("")

    def _position_field(self):
        """Center the fields over the ComboCtrl's text area."""
        if not self:
            return
        combo_w, combo_h = self.GetClientSize()
        btn_w = self.GetButtonSize().width
        text_area_w = combo_w - btn_w
        field_w, field_h = self._field._natural_size
        x = (text_area_w - field_w) // 2
        y = (combo_h - field_h) // 2
        self._field.SetPosition(wx.Point(max(0, x), max(0, y)))
        self._field.SetSize(wx.Size(field_w, field_h))

    def _on_size(self, event):
        self._position_field()
        event.Skip()

    def _on_popup_open(self, event):
        """Track that popup was shown, so we can restore subfield on
        dismiss."""
        self._popup_was_shown = True
        event.Skip()

    def _on_char_hook(self, event):
        """Escape closes the open popup only. The dialog around it
        takes the key before the popup gets it, and closed."""
        if event.GetKeyCode() == wx.WXK_ESCAPE and self.has_open_popup():
            self.dismiss_popup()
        else:
            event.Skip()

    def fields(self):
        """The masked fields."""
        return self._field

    def _back_to_fields(self):
        """After a choice in the popup."""
        self.ChangeValue("")
        self._field._returning_from_popup = True
        patterns.later.soon(self._field, self._field.SetFocus)

    def dismiss_popup(self):
        """Dismiss any open popup."""
        self.Dismiss()

    # --- Delegate public API to the fields ---

    def SetReadOnly(self, read_only=True):
        """Set read-only mode: values greyed but visible, dropdown
        disabled.

        Disables the ComboCtrl (greys the dropdown button) and sets
        the fields to read-only. The inner control's _on_paint uses
        IsThisEnabled() so it shows greyed values, not "N/A", even
        though the parent ComboCtrl is disabled.
        """
        self._field.SetReadOnly(read_only)
        super().Enable(not read_only)

    def IsReadOnly(self):
        return self._field.IsReadOnly()

    def has_open_popup(self):
        """Return True if the popup is currently shown."""
        return self.IsPopupShown()

    def Bind(
        self, event_type, handler, source=None, id=wx.ID_ANY, id2=wx.ID_ANY
    ):
        """Forward UI events to the fields.

        Events like EVT_VALUE_CHANGED, EVT_KEY_DOWN, EVT_KILL_FOCUS, and
        EVT_SET_FOCUS fire on the inner control, not the ComboCtrl
        wrapper. Other events (e.g. EVT_SIZE) go to the ComboCtrl
        itself.
        """
        if event_type in (
            EVT_VALUE_CHANGED,
            wx.EVT_KEY_DOWN,
            wx.EVT_KILL_FOCUS,
            wx.EVT_SET_FOCUS,
        ):
            self._field.Bind(event_type, handler, source, id, id2)
        else:
            super().Bind(event_type, handler, source, id, id2)

    def Enable(self, enable=True):
        """Enable or disable the control (shows N/A when disabled)."""
        super().Enable(enable)
        self._field.Enable(enable)

    def SetFocus(self):
        self._field.SetFocus()


class DateComboCustomCtrl(_FieldsComboCtrl):
    """Date control: DateCtrl inside a ComboCtrl, with a calendar."""

    def __init__(
        self,
        parent,
        year=None,
        month=None,
        day=None,
        min_date=None,
        max_date=None,
        date_format=None,
    ):
        super().__init__(
            parent,
            _CalendarComboPopup(min_date=min_date, max_date=max_date),
            lambda combo: DateCtrl(
                combo,
                combo_ctrl=combo,
                year=year,
                month=month,
                day=day,
                min_date=min_date,
                max_date=max_date,
                date_format=date_format,
            ),
        )
        self._date_ctrl = self.fields()

    def _set_date_from_calendar(self, date):
        """Called by _CalendarComboPopup when user selects a date."""
        self.SetDate(date)
        self._back_to_fields()

    def GetDate(self):
        return self._date_ctrl.GetDate()

    def SetDate(self, d):
        self._date_ctrl.SetDate(d)


class _TimeComboPopup(wx.ComboPopup):
    """The time picker: the whole day in half hours, in columns, AM and
    PM in each time in the 12-hour format. A choice sets the whole
    time. The start and the end of the working day stand out in the
    calendar's weekday header colours (docs/DATETIME_CONTROLS.md, The
    Time Picker)."""

    STEP = 30  # Minutes from one time to the next
    ROWS = 8

    def __init__(self):
        super().__init__()
        self._panel = None
        self._highlighted = 0  # Index of a time
        self._times = [
            datetime.time(*divmod(minutes, 60))
            for minutes in range(0, 24 * 60, self.STEP)
        ]

    # --- wx.ComboPopup ---

    def Create(self, parent):
        self._panel = wx.Panel(parent, style=wx.BORDER_NONE)
        self._panel.Bind(wx.EVT_PAINT, self._on_paint)
        self._panel.Bind(wx.EVT_LEFT_UP, self._on_left_up)
        self._panel.Bind(wx.EVT_MOTION, self._on_motion)
        self._panel.Bind(wx.EVT_CHAR, self._on_char)
        return True

    def GetControl(self):
        return self._panel

    def SetStringValue(self, val):
        pass  # The time comes from the fields, not from the text

    def GetStringValue(self):
        return ""

    def GetAdjustedSize(self, min_width, pref_height, max_height):
        cell = self._cell_size(wx.ClientDC(self._panel))
        offset_x, offset_y = get_text_ctrl_content_offset()
        return wx.Size(
            cell.width * self._columns() + 2 * offset_x,
            cell.height * self.ROWS + 2 * offset_y,
        )

    def OnPopup(self):
        self._highlight(self._index_of(self._fields().GetTime()))

    # --- The times ---

    def _fields(self):
        return self.GetComboCtrl().fields()

    def _index_of(self, time_of_day):
        """The index of the time, or of the last one before it."""
        return (time_of_day.hour * 60 + time_of_day.minute) // self.STEP

    def _columns(self):
        return -(-len(self._times) // self.ROWS)

    def _highlight(self, index):
        self._highlighted = min(max(index, 0), len(self._times) - 1)
        self._panel.Refresh()

    def _choose(self):
        chosen = self._times[self._highlighted]
        self.Dismiss()
        self.GetComboCtrl().set_time_from_picker(chosen)

    # --- Painting ---

    def _cell_size(self, dc):
        """The widest time, bold as the marked ones are, with the
        padding of the fields' other drop-downs."""
        dc.SetFont(self._fields().GetFont().Bold())
        extents = [
            dc.GetTextExtent(self._fields().text_of(t)) for t in self._times
        ]
        return wx.Size(
            max(width for width, _height in extents) + 12,
            max(height for _width, height in extents) + 4,
        )

    def _cell(self, index, cell_size):
        """Down the column first, as one reads the times."""
        column, row = divmod(index, self.ROWS)
        offset_x, offset_y = get_text_ctrl_content_offset()
        return wx.Rect(
            wx.Point(
                offset_x + column * cell_size.width,
                offset_y + row * cell_size.height,
            ),
            cell_size,
        )

    def _on_paint(self, event):
        dc = wx.PaintDC(self._panel)
        renderer = wx.RendererNative.Get()
        renderer.DrawTextCtrl(
            self._panel,
            dc,
            wx.Rect(self._panel.GetClientSize()),
            wx.CONTROL_FOCUSED,
        )
        cell_size = self._cell_size(dc)
        font = self._fields().GetFont()
        colours = get_calendar_colours()
        marked = (working_day.start(), working_day.end())
        for index, time_of_day in enumerate(self._times):
            cell = self._cell(index, cell_size)
            text_colour = wx.SystemSettings.GetColour(
                wx.SYS_COLOUR_LISTBOXTEXT
            )
            if time_of_day in marked:
                text_colour = colours["weekday_header_fg"]
                dc.SetPen(wx.TRANSPARENT_PEN)
                dc.SetBrush(wx.Brush(colours["weekday_header_bg"]))
                dc.DrawRectangle(cell)
            if index == self._highlighted:
                text_colour = wx.SystemSettings.GetColour(
                    wx.SYS_COLOUR_HIGHLIGHTTEXT
                )
                renderer.DrawItemSelectionRect(
                    self._panel,
                    dc,
                    cell,
                    wx.CONTROL_SELECTED | wx.CONTROL_FOCUSED,
                )
            dc.SetFont(font.Bold() if time_of_day in marked else font)
            dc.SetTextForeground(text_colour)
            dc.DrawLabel(
                self._fields().text_of(time_of_day),
                cell.Deflate(6, 0),
                wx.ALIGN_RIGHT | wx.ALIGN_CENTER_VERTICAL,
            )

    # --- Mouse and keyboard ---

    def _index_at(self, position):
        cell_size = self._cell_size(wx.ClientDC(self._panel))
        for index in range(len(self._times)):
            if self._cell(index, cell_size).Contains(position):
                return index
        return None

    def _on_motion(self, event):
        index = self._index_at(event.GetPosition())
        if index is not None and index != self._highlighted:
            self._highlight(index)

    def _on_left_up(self, event):
        index = self._index_at(event.GetPosition())
        if index is not None:
            self._highlight(index)
            self._choose()

    def _on_char(self, event):
        key_code = event.GetKeyCode()
        moves = {
            wx.WXK_UP: -1,
            wx.WXK_DOWN: 1,
            wx.WXK_LEFT: -self.ROWS,
            wx.WXK_RIGHT: self.ROWS,
        }
        if key_code in moves:
            index = self._highlighted + moves[key_code]
            if 0 <= index < len(self._times):
                self._highlight(index)
        elif key_code in _HOME_KEYS:
            self._highlight(self._index_of(working_day.start()))
        elif key_code in _END_KEYS:
            self._highlight(self._index_of(working_day.end()))
        elif key_code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            self._choose()
        elif key_code in (wx.WXK_ESCAPE, wx.WXK_F4):
            self.Dismiss()
        else:
            # Typing goes on in the fields
            self.Dismiss()
            self._fields().on_char(event)


class _EmbeddedTimeMixin(_EmbeddedFieldsMixin):
    """The time fields inside a TimeComboCtrl. Home and End enter the
    start and the end of the working day."""

    def __init__(self, combo_ctrl, *args, **kwargs):
        super().__init__(combo_ctrl, *args, **kwargs)
        self._combo_ctrl = combo_ctrl
        self._draw_frame = False

    def text_of(self, time_of_day):
        """The time's hours and minutes as the fields show them."""
        if self._time_format == "24":
            return "%02d:%02d" % (time_of_day.hour, time_of_day.minute)
        hour, period = self._to12_hour(time_of_day.hour)
        period = "PM" if period else "AM"
        return "%d:%02d %s" % (hour, time_of_day.minute, period)

    def _on_char(self, event):
        key_code = event.GetKeyCode()
        if self._read_only or key_code not in _HOME_KEYS + _END_KEYS:
            super()._on_char(event)
            return
        if self._focus:
            self._focus.reset_state()  # Digits typed so far
        self.SetTime(
            working_day.start()
            if key_code in _HOME_KEYS
            else working_day.end()
        )
        self.Refresh()


class _EmbeddedTimeCtrl(_EmbeddedTimeMixin, TimeCtrl):
    pass


class _EmbeddedTimeWithSecondsCtrl(_EmbeddedTimeMixin, TimeWithSecondsCtrl):
    pass


class TimeComboCtrl(_FieldsComboCtrl):
    """Time control: the time fields inside a ComboCtrl, with the time
    picker.

    Args:
        parent: Parent window
        hours, minutes: Initial values (always in 24-hour format)
        seconds: Initial value, None for no field for seconds
        time_format: "24" or "12", None to use the settings
    """

    def __init__(
        self, parent, hours=0, minutes=0, seconds=None, time_format=None
    ):
        kwargs = dict(hours=hours, minutes=minutes, time_format=time_format)
        fields = _EmbeddedTimeCtrl
        if seconds is not None:
            kwargs["seconds"] = seconds
            fields = _EmbeddedTimeWithSecondsCtrl
        super().__init__(
            parent, _TimeComboPopup(), lambda combo: fields(combo, **kwargs)
        )

    def set_time_from_picker(self, time_of_day):
        """Called by _TimeComboPopup when the user picks a time."""
        self.SetTime(time_of_day)
        self._back_to_fields()

    def GetTime(self):
        return self._field.GetTime()

    def SetTime(self, t):
        self._field.SetTime(t)


class _NativeDateCtrl(wx.Panel):
    """Windows wrapper around wx.adv.DatePickerCtrl.

    Provides the same public API as DateComboCustomCtrl so
    create_date_ctrl()'s callers don't need platform branches.

    Uses the Win32 Date-Time Picker control underneath, which provides:
    - Native rendering matching Windows theme
    - Correct tab navigation
    - Screen reader accessibility
    - Built-in dropdown calendar popup
    """

    def __init__(
        self,
        parent,
        year=None,
        month=None,
        day=None,
        min_date=None,
        max_date=None,
        date_format=None,
    ):
        super().__init__(parent)

        today = datetime.date.today()
        if year is None:
            year = today.year
        if month is None:
            month = today.month
        if day is None:
            day = today.day

        self._read_only = False
        self._showing_na = False

        # Create native date picker (wx.DateTime months are 0-based)
        wxdt = wx.DateTime.FromDMY(day, month - 1, year)
        self._picker = wx.adv.DatePickerCtrl(
            self, dt=wxdt, style=wx.adv.DP_DROPDOWN
        )

        # Set date range if specified
        if min_date is not None or max_date is not None:
            wx_min = (
                self._date_to_wxdt(min_date)
                if min_date
                else wx.DefaultDateTime
            )
            wx_max = (
                self._date_to_wxdt(max_date)
                if max_date
                else wx.DefaultDateTime
            )
            self._picker.SetRange(wx_min, wx_max)

        # The format given (the Preferences preview), else the one the
        # lists show; Windows' own would ignore Preferences
        self.set_date_format(
            get_date_format_from_settings()
            if date_format is None
            else date_format
        )

        # Bridge native EVT_DATE_CHANGED -> app's EVT_VALUE_CHANGED
        self._picker.Bind(wx.adv.EVT_DATE_CHANGED, self._on_date_changed)

        # Layout: picker fills the panel
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(self._picker, 1, wx.EXPAND)
        self.SetSizer(sizer)
        self.SetMinSize(self._picker.GetBestSize())

        # Paint handler for "N/A" when disabled (picker hidden)
        self.bind_paint_na = lambda evt: self._on_paint_na(evt)
        self.Bind(wx.EVT_PAINT, self.bind_paint_na)

    # --- Date conversion helpers ---

    @staticmethod
    def _wxdt_to_date(wxdt):
        """wx.DateTime -> datetime.date"""
        return datetime.date(
            wxdt.GetYear(), wxdt.GetMonth() + 1, wxdt.GetDay()
        )

    @staticmethod
    def _date_to_wxdt(d):
        """datetime.date -> wx.DateTime"""
        return wx.DateTime.FromDMY(d.day, d.month - 1, d.year)

    # --- N/A paint ---

    def _on_paint_na(self, event):
        """Paint 'N/A' centered when disabled. No-op when picker is
        visible."""
        if not self._showing_na:
            event.Skip()
            return
        dc = wx.PaintDC(self)
        w, h = self.GetClientSize()
        dc.SetBackground(
            wx.Brush(wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW))
        )
        dc.Clear()
        dc.SetFont(self._picker.GetFont())
        dc.SetTextForeground(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )
        text = "N/A"
        tw, th = dc.GetTextExtent(text)
        dc.DrawText(text, (w - tw) // 2, (h - th) // 2)

    # --- Event bridge ---

    def _on_date_changed(self, event):
        """Bridge native EVT_DATE_CHANGED -> app's EVT_VALUE_CHANGED."""
        evt = ValueChangedEvent(self)
        wx.PostEvent(self, evt)

    # --- Public API (matching DateComboCustomCtrl) ---

    def GetDate(self):
        """Return current date as datetime.date."""
        return self._wxdt_to_date(self._picker.GetValue())

    def SetDate(self, d):
        """Set date from datetime.date."""
        self._picker.SetValue(self._date_to_wxdt(d))

    def SetReadOnly(self, read_only=True):
        """Set read-only mode: picker greyed but values visible, not
        'N/A'."""
        self._read_only = read_only
        self._showing_na = False
        self._picker.Show()
        self._picker.Enable(not read_only)
        self.Refresh()

    def IsReadOnly(self):
        return self._read_only

    def Enable(self, enable=True):
        """Enable or disable. When disabled, hides picker and paints
        'N/A'."""
        super().Enable(enable)
        if enable:
            self._showing_na = False
            self._picker.Show()
            self._picker.Enable(True)
        else:
            self._picker.Hide()
            self._showing_na = True
        self.Refresh()
        return True

    def SetFocus(self):
        self._picker.SetFocus()

    def has_open_popup(self):
        """Native popup state is not queryable - return False."""
        return False

    def dismiss_popup(self):
        """No-op - native control manages its own popup."""
        pass

    def Bind(
        self, event_type, handler, source=None, id=wx.ID_ANY, id2=wx.ID_ANY
    ):
        """Route EVT_VALUE_CHANGED to this panel; others to super()."""
        if event_type in (
            EVT_VALUE_CHANGED,
            wx.EVT_KEY_DOWN,
            wx.EVT_KILL_FOCUS,
            wx.EVT_SET_FOCUS,
        ):
            # These fire on the inner picker - bind there
            if event_type == EVT_VALUE_CHANGED:
                # EVT_VALUE_CHANGED fires on this panel (posted by
                # _on_date_changed)
                super().Bind(event_type, handler, source, id, id2)
            else:
                self._picker.Bind(event_type, handler, source, id, id2)
        else:
            super().Bind(event_type, handler, source, id, id2)

    def set_date_format(self, date_format):
        """Set display format using Win32 DTM_SETFORMATW message.

        Args:
            date_format: 4-char format string (e.g. "YMD-", "MDY/",
                "DMY.") as used by get_locale_date_format(), or "" for
                the detected one.
        """
        if wx.Platform != "__WXMSW__":
            return  # DTM_SETFORMATW is Windows-only

        field_order, separator = get_locale_date_format(override=date_format)
        dtp_map = {"year": "yyyy", "month": "MM", "date_day": "dd"}
        fmt = separator.join(dtp_map[f] for f in field_order)

        try:
            import ctypes

            dtm_setformatw = 0x1032  # DTM_FIRST (0x1000) + 50
            hwnd = self._picker.GetHandle()
            ctypes.windll.user32.SendMessageW(hwnd, dtm_setformatw, 0, fmt)
        except Exception:
            pass  # Silently fail on non-Windows or if handle unavailable


def create_date_ctrl(*args, **kwargs):
    """Return the date control for this platform.

    - Windows: _NativeDateCtrl (native Win32 Date-Time Picker)
    - Elsewhere (Linux, macOS): DateComboCustomCtrl (custom masked
      fields
      + calendar popup)
    """
    if wx.Platform == "__WXMSW__":
        return _NativeDateCtrl(*args, **kwargs)
    return DateComboCustomCtrl(*args, **kwargs)


class DateTimeComboCtrl(wx.EvtHandler):
    """Composite date/time control with checkbox, DateComboCustomCtrl,
    and TimeComboCtrl.

    Inherits wx.EvtHandler so it can host event handlers directly.
    DTC owns the change event - fires EVT_VALUE_CHANGED on sub-control
    blur and from activate_value()/deactivate_value(). Sub-control
    EVT_VALUE_CHANGED events are trapped and dropped.

    The checkbox state is determined by the value:
    - value=None -> checkbox unchecked, fields disabled (show "N/A")
    - value=datetime -> checkbox checked, fields show that datetime

    Three states:
    1. Checked (normal): checkbox ON, fields enabled and editable
    2. Unchecked: checkbox OFF, fields disabled, GetDateTime() returns
       None
    3. Inactive (SetEditable(False)): checkbox ON but disabled, fields
       show values greyed out (read-only), not editable

    For flexible table layouts, get individual widgets with:
    - get_check_box() - wx.CheckBox (no label)
    - get_date_ctrl() - DateComboCustomCtrl
    - get_time_ctrl() - TimeComboCtrl

    Args:
        parent: Parent window for the widgets
        value: datetime.datetime object, or None for unchecked state
        suggested_value: What the fields hold at first when value is
            None, shown when the checkbox is checked
        show_seconds: If True, the time has seconds (default False)
    """

    def __init__(
        self,
        parent,
        value=None,
        suggested_value=None,
        show_seconds=False,
    ):
        wx.EvtHandler.__init__(self)
        self._parent = parent
        self._show_seconds = show_seconds

        checked = value is not None
        # Whole seconds, as every date in Task Coach
        now = datetime.datetime.now().replace(microsecond=0)
        display_value = (
            value if value is not None else (suggested_value or now)
        )

        self._checkbox = wx.CheckBox(parent)
        self._checkbox.SetValue(checked)
        self._checkbox.Bind(wx.EVT_CHECKBOX, self._on_checkbox_changed)
        # Not a window: it goes with its widgets
        wxhelper.delete_with_window(self, self._checkbox)

        self._date_ctrl = create_date_ctrl(
            parent,
            year=display_value.year,
            month=display_value.month,
            day=display_value.day,
        )

        self._time_ctrl = TimeComboCtrl(
            parent,
            hours=display_value.hour,
            minutes=display_value.minute,
            seconds=display_value.second if show_seconds else None,
        )

        self._read_only = False
        self._update_enabled()

        # DTC owns the change event. Listen to sub-control blur and fire
        # DTC's own EVT_VALUE_CHANGED. Sub-control EVT_VALUE_CHANGED
        # events are trapped and explicitly dropped - DTC must never
        # rely on them.
        self._date_ctrl.Bind(wx.EVT_KILL_FOCUS, self._on_sub_control_blur)
        self._time_ctrl.Bind(wx.EVT_KILL_FOCUS, self._on_sub_control_blur)
        self._date_ctrl.Bind(
            EVT_VALUE_CHANGED, self._on_sub_control_value_changed
        )
        self._time_ctrl.Bind(
            EVT_VALUE_CHANGED, self._on_sub_control_value_changed
        )

    def _on_sub_control_blur(self, event):
        """Sub-control lost focus - fire DTC's own EVT_VALUE_CHANGED."""
        self.notify_value_changed()
        event.Skip()

    def _on_sub_control_value_changed(self, event):
        """Trap and explicitly drop sub-control EVT_VALUE_CHANGED.

        DTC is the composite control and owns the change event. It fires
        EVT_VALUE_CHANGED on sub-control blur and from activate_value()/
        deactivate_value(). Sub-control change events are an internal
        implementation detail and must not propagate to external
        handlers.

        IMPORTANT: This is a debug log point. If this fires, something
        is writing directly to the sub-controls instead of going through
        DTC's public API (activate_value, deactivate_value, SetValue).
        That is a bug - all value changes must go through DTC.
        """
        # Do NOT call event.Skip() - intentionally consumed

    def notify_value_changed(self):
        """Fire EVT_VALUE_CHANGED on self (DTC is a wx.EvtHandler) once
        the current event is done. Not a window, DTC outlives its
        widgets: its checkbox owns the call, which is skipped once they
        are gone (docs/DEFERRED_CALLS.md)."""
        patterns.later.soon(self._checkbox, self._send_value_changed)

    def _send_value_changed(self):
        self.ProcessEvent(ValueChangedEvent(self))

    def _on_checkbox_changed(self, event):
        """Handle checkbox state change - route through abstraction."""
        checked = self._checkbox.GetValue()
        if checked:
            self.activate_value()
        else:
            self.deactivate_value()
        event.Skip()

    def _update_enabled(self):
        """Apply visual state based on checkbox + _read_only flags.

        This is the single authority for the visual state of all
        sub-controls. SetEditable/SetReadOnly set flags and call this
        method.
        """
        checked = self._checkbox.GetValue()
        self._checkbox.Enable(not self._read_only)

        if not checked:
            # Unchecked: show "N/A". Clear read-only first so inner
            # control paints "N/A" (not greyed values), then disable.
            self._date_ctrl.SetReadOnly(False)
            self._date_ctrl.Enable(False)
            self._time_ctrl.SetReadOnly(False)
            self._time_ctrl.Enable(False)
        elif self._read_only:
            # Checked + read-only: re-enable from unchecked, then grey
            self._date_ctrl.Enable(True)
            self._date_ctrl.SetReadOnly(True)
            self._time_ctrl.Enable(True)
            self._time_ctrl.SetReadOnly(True)
        else:
            # Checked + editable: re-enable from unchecked
            self._date_ctrl.Enable(True)
            self._date_ctrl.SetReadOnly(False)
            self._time_ctrl.Enable(True)
            self._time_ctrl.SetReadOnly(False)

    # Widget accessors (for layout only - use state methods for logic)
    def get_check_box(self):
        return self._checkbox

    def get_date_ctrl(self):
        return self._date_ctrl

    def get_time_ctrl(self):
        return self._time_ctrl

    def hide_check_box(self):
        """Hide the checkbox for always-active controls (e.g. effort
        start)."""
        self._checkbox.Hide()

    def create_row_panel(self, parent=None):
        """Create a panel containing checkbox + date + time in a
        horizontal row."""
        if parent is None:
            parent = self._parent

        panel = wx.Panel(parent)
        sizer = wx.BoxSizer(wx.HORIZONTAL)

        self._checkbox.Reparent(panel)
        self._date_ctrl.Reparent(panel)
        self._time_ctrl.Reparent(panel)

        sizer.Add(self._checkbox, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)
        sizer.Add(self._date_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)
        sizer.Add(self._time_ctrl, 0, wx.ALIGN_CENTER_VERTICAL)

        panel.SetSizer(sizer)

        # Re-apply enabled state after reparenting. wx.ComboCtrl
        # (DateComboCustomCtrl) loses its native visual state (button
        # greying, background color) when reparented, because the
        # platform re-creates theme state for the new parent hierarchy.
        # MaskedFieldsCtrl-based controls don't have this issue since
        # they paint everything in _on_paint.
        self._update_enabled()

        return panel

    def has_open_popup(self):
        """Return True if any child control has an open popup."""
        return (
            self._date_ctrl.has_open_popup()
            or self._time_ctrl.has_open_popup()
        )

    def Bind(
        self, event_type, handler, source=None, id=wx.ID_ANY, id2=wx.ID_ANY
    ):
        """Bind event handler.

        Routing:
        - EVT_VALUE_CHANGED: bind on self (DTC owns the change event via
          wx.EvtHandler). DTC fires this on sub-control blur and from
          activate_value()/deactivate_value().
        - Other events (e.g. EVT_KILL_FOCUS): forwarded to all
          sub-controls.

        Note: EVT_CHECKBOX is NOT exposed - the checkbox is an internal
        implementation detail.
        """
        if event_type == EVT_VALUE_CHANGED:
            super().Bind(event_type, handler, source, id, id2)
        else:
            self._checkbox.Bind(event_type, handler, source, id, id2)
            self._date_ctrl.Bind(event_type, handler, source, id, id2)
            self._time_ctrl.Bind(event_type, handler, source, id, id2)

    # --- State transitions ---

    def _set_checkbox_state(self, checked):
        """Set checkbox only if state differs (prevents recursive
        EVT_CHECKBOX)."""
        if self._checkbox.GetValue() != checked:
            self._checkbox.SetValue(checked)

    def activate_value(self, value=None):
        """Inactive -> Active. Checks checkbox, optionally writes
        sub-controls.

        Args:
            value: datetime.datetime to set, or None to keep the
                   internally stored sub-control values (the stash).

        Contract: always fires EVT_VALUE_CHANGED.
        See DATETIME_CONTROLS.md, Sub-Control Stash Model.
        """
        if value is not None:
            self._date_ctrl.SetDate(value.date())
            self._time_ctrl.SetTime(value.time())
        self._set_checkbox_state(True)
        self._update_enabled()
        self.notify_value_changed()

    def deactivate_value(self):
        """Active -> Inactive. Unchecks checkbox, sub-controls retain
        values.

        The sub-controls are the stash - they hold the datetime while
        the checkbox is unchecked. Contract: always fires
        EVT_VALUE_CHANGED. See DATETIME_CONTROLS.md, Sub-Control Stash
        Model.
        """
        self._set_checkbox_state(False)
        self._update_enabled()
        self.notify_value_changed()

    def IsActive(self):
        """Return True if the control has an active value (non-null)."""
        return self._checkbox.GetValue()

    def GetDateTime(self):
        if not self._checkbox.GetValue():
            return None
        d = self._date_ctrl.GetDate()
        t = self._time_ctrl.GetTime()
        return datetime.datetime.combine(d, t)

    # Domain-compatible GetValue/SetValue for AttributeSync
    def GetValue(self):
        if not self._checkbox.GetValue():
            return date.DateTime()
        d = self._date_ctrl.GetDate()
        t = self._time_ctrl.GetTime()
        dt = datetime.datetime.combine(d, t)
        return date.DateTime.fromDateTime(dt)

    def SetValue(self, new_value):
        if new_value is None or new_value == date.DateTime():
            self.deactivate_value()
        else:
            self.activate_value(
                datetime.datetime(
                    new_value.year,
                    new_value.month,
                    new_value.day,
                    new_value.hour,
                    new_value.minute,
                    new_value.second,
                )
            )

    def GetDate(self):
        return self._date_ctrl.GetDate()

    def GetTime(self):
        return self._time_ctrl.GetTime()

    def GetChildren(self):
        return [self._checkbox, self._date_ctrl, self._time_ctrl]

    def GetId(self):
        return self._checkbox.GetId()

    def SetEditable(self):
        """Make the combo editable.

        - Checkbox enabled (user can toggle)
        - Date/time fields editable with normal colors
        - Dropdown button active
        """
        self._read_only = False
        self._update_enabled()

    def SetReadOnly(self):
        """Make the combo read-only.

        - Checkbox disabled (shows checked state, not clickable)
        - Date/time fields show greyed values, not editable
        - Dropdown button disabled
        """
        self._read_only = True
        self._update_enabled()

    def IsEditable(self):
        """Return True if the combo is editable (not read-only)."""
        return not self._read_only

    def IsReadOnly(self):
        """Return True if the combo is read-only."""
        return self._read_only

    def SetFocus(self):
        if self._date_ctrl.IsEnabled():
            self._date_ctrl.SetFocus()
        else:
            self._checkbox.SetFocus()
