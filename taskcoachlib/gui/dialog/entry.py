"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2008 Rob McMullen <rob.mcmullen@gmail.com>
Copyright (C) 2008 Carl Zmola <zmola@acm.org>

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
"""

from taskcoachlib import widgets, operating_system
from taskcoachlib.config import settings
from taskcoachlib.domain import date
from taskcoachlib.domain.base import NO_ICON
from taskcoachlib.i18n import _
from wx.lib import combotreebox, newevent
import wx
import wx.adv

# Helper functions to get suggested time choices from preferences
# These are used by both entry.py and editor.py for datetime controls
#
# For dynamic updates when preferences change, pass as lambda:
#   hour_choices=get_suggested_hour_choices


def get_suggested_hour_choices(override=None):
    """Get hour choices list for dropdowns.

    Args:
        override: Optional override value:
            - None (default): Use preferences (efforthourstart to
              efforthourend)
            - list: Use that specific list of hours
            - False: Return None (no dropdown)

    Returns:
        List of hour choices, or None if disabled

    Note: In 12-hour time format mode, returns 1-12 instead of working
    hours, since the AM/PM is controlled separately by the period field.
    """
    if override is False:
        return None
    if override is not None:
        return override
    # Check time format - in 12-hour mode, return 1-12
    from taskcoachlib.widgets.maskedtimectrl import get_effective_time_format

    if get_effective_time_format() == "12":
        return list(range(1, 13))
    # 24-hour mode: use working hours from preferences
    start = settings.view.efforthourstart
    end = settings.view.efforthourend
    # Cap at 23 to handle legacy settings that may have sentinel value
    # 24
    return list(range(start, min(end + 1, 24)))


def get_suggested_minute_choices(override=None):
    """Get minute choices list for dropdowns.

    Args:
        override: Optional override value:
            - None (default): Use preferences (based on
              effortminuteinterval)
            - list: Use that specific list of minutes
            - False: Return None (no dropdown)

    Returns:
        List of minute choices, or None if disabled
    """
    if override is False:
        return None
    if override is not None:
        return override
    interval = settings.view.effortminuteinterval
    return list(range(0, 60, interval))


def get_suggested_second_choices(override=None):
    """Get second choices list for dropdowns.

    Args:
        override: Optional override value:
            - None (default): Use preferences (based on
              effortsecondinterval)
            - list: Use that specific list of seconds
            - False: Return None (no dropdown)

    Returns:
        List of second choices, or None if disabled
    """
    if override is False:
        return None
    if override is not None:
        return override
    interval = settings.view.effortsecondinterval
    return list(range(0, 60, interval))


class AmountEntry(widgets.PanelWithBoxSizer):
    def __init__(self, parent, amount=0.0, readonly=False, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)
        self._entry = self.create_entry(amount)
        if readonly:
            self._entry.Disable()
            # Set grey background to clearly indicate non-editable
            self._entry.SetBackgroundColour(
                wx.SystemSettings.GetColour(wx.SYS_COLOUR_BTNFACE)
            )
        self.add(self._entry)
        self.fit()

    def create_entry(self, amount):
        return widgets.CurrencyCtrl(self, amount)

    def navigate_book(self, event):
        self.GetParent().navigate_book(not event.ShiftDown())
        return True

    def GetValue(self):
        return self._entry.GetValue()

    def SetValue(self, value):
        self._entry.SetValue(value)

    def Bind(self, *args, **kwargs):
        self._entry.Bind(*args, **kwargs)


PercentageEntryEvent, EVT_PERCENTAGEENTRY = newevent.NewEvent()


class PercentageEntry(widgets.PanelWithBoxSizer):
    def __init__(self, parent, percentage=0, *args, **kwargs):
        kwargs["orientation"] = wx.HORIZONTAL
        super().__init__(parent, *args, **kwargs)
        self._entry = self._create_spin_ctrl(percentage)
        self._slider = self._create_slider(percentage)
        self.add(self._entry, flag=wx.ALIGN_LEFT, proportion=0)
        self.add((5, -1), flag=wx.ALIGN_LEFT, proportion=0)
        self.add(self._slider, flag=wx.ALL | wx.EXPAND, proportion=1)
        self.fit()

    def _create_slider(self, percentage):
        slider = wx.Slider(
            self,
            value=int(percentage),
            style=wx.SL_AUTOTICKS,
            minValue=0,
            maxValue=100,
            size=(150, -1),
        )
        slider.SetTickFreq(25)
        slider.Bind(wx.EVT_SCROLL, self.on_slider_scroll)
        return slider

    def _create_spin_ctrl(self, percentage):
        entry = widgets.SpinCtrl(
            self,
            value=percentage,
            min=0,
            max=100,
            size=(60 if operating_system.is_mac() else 50, -1),
        )
        for event_type in wx.EVT_SPINCTRL, wx.EVT_KILL_FOCUS:
            entry.Bind(event_type, self.on_spin)
        return entry

    def GetValue(self):
        return self._entry.GetValue()

    def SetValue(self, value):
        self._entry.SetValue(value)
        self._slider.SetValue(value)

    def on_slider_scroll(self, event):
        self.sync_control(self._entry, self._slider)

    def on_spin(self, event):
        self.sync_control(self._slider, self._entry)

    def sync_control(self, control_to_write, control_to_read):
        value = control_to_read.GetValue()
        # Prevent potential endless loop by checking that we really need
        # to set the value:
        if control_to_write.GetValue() != value:
            control_to_write.SetValue(value)
        wx.PostEvent(self, PercentageEntryEvent())


FontEntryEvent, EVT_FONTENTRY = newevent.NewEvent()


class FontEntry(widgets.PanelWithBoxSizer):
    def __init__(
        self,
        parent,
        current_font,
        current_color,
        current_bg_color=None,
        *args,
        **kwargs
    ):
        kwargs["orientation"] = wx.HORIZONTAL
        super().__init__(parent, *args, **kwargs)
        self._font_check_box = self._create_check_box(current_font)
        self._font_picker = self._create_font_picker(
            current_font, current_color, current_bg_color
        )
        self.add(
            self._font_check_box,
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=15,
            proportion=0,
        )
        self.add(
            self._font_picker,
            flag=wx.ALIGN_CENTER_VERTICAL,
            border=0,
            proportion=1,
        )
        self.fit_no_min_size()

    def _create_check_box(self, current_font):
        check_box = wx.CheckBox(self, label="")
        check_box.SetValue(current_font is not None)
        check_box.Bind(wx.EVT_CHECKBOX, self.on_checked)
        return check_box

    def _create_font_picker(
        self, current_font, current_color, current_bg_color
    ):
        default_font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
        picker = widgets.FontPickerCtrl(
            self,
            font=current_font or default_font,
            colour=current_color,
            bg_colour=current_bg_color,
        )
        picker.Bind(wx.EVT_FONTPICKER_CHANGED, self.on_font_picked)
        return picker

    def set_effective_font(self, font):
        """Set the effective font to display when unchecked."""
        if font is None:
            return
        self._effective_font = font
        if not self._font_check_box.IsChecked():
            self._font_picker.SetSelectedFont(self._effective_font)

    def on_checked(self, event):
        event.Skip()
        checked = self._font_check_box.IsChecked()
        if (
            not checked
            and hasattr(self, "_effective_font")
            and self._effective_font
        ):
            self._font_picker.SetSelectedFont(self._effective_font)
        wx.PostEvent(self, FontEntryEvent())

    def on_font_picked(self, event):
        event.Skip()
        self._font_check_box.SetValue(True)
        wx.PostEvent(self, FontEntryEvent())

    def GetValue(self):
        return (
            self._font_picker.GetSelectedFont()
            if self._font_check_box.IsChecked()
            else None
        )

    def SetValue(self, new_font):
        checked = new_font is not None
        self._font_check_box.SetValue(checked)
        if checked:
            self._font_picker.SetSelectedFont(new_font)

    def get_color(self):
        return self._font_picker.GetSelectedColour()

    def set_color(self, new_color):
        self._font_picker.SetSelectedColour(new_color)

    def set_bg_color(self, new_color):
        self._font_picker.set_selected_bg_colour(new_color)


ColorEntryEvent, EVT_COLORENTRY = newevent.NewEvent()


class ColorEntry(widgets.PanelWithBoxSizer):
    """Color entry with checkbox for override colors.

    When unchecked: shows effective color (set via set_effective_color).
    When checked: user can pick a custom color.
    Editor provides derived color (inherited value or system theme
    fallback)."""

    def __init__(self, parent, current_color, default_color, *args, **kwargs):
        kwargs["orientation"] = wx.HORIZONTAL
        super().__init__(parent, *args, **kwargs)
        self._effective_color = (
            None  # Set via set_effective_color() after construction
        )
        self._color_check_box = self._create_check_box(current_color)
        self._color_picker = self._create_color_picker(
            current_color, default_color
        )
        self.add(
            self._color_check_box,
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=15,
            proportion=0,
        )
        self.add(
            self._color_picker,
            flag=wx.ALIGN_CENTER_VERTICAL,
            border=0,
            proportion=1,
        )
        self.fit()

    def _create_check_box(self, current_color):
        check_box = wx.CheckBox(self, label="")
        check_box.SetValue(current_color is not None)
        check_box.Bind(wx.EVT_CHECKBOX, self.on_checked)
        return check_box

    def _create_color_picker(self, current_color, default_color):
        # ColourPickerCtrl on Mac OS X expects a wx.Colour and fails on
        # tuples so convert the tuples to a wx.Colour:
        if current_color:
            display_color = wx.Colour(*current_color)
        else:
            # No override - show system theme initially (derived color
            # set later)
            if default_color == wx.BLACK:
                display_color = wx.SystemSettings.GetColour(
                    wx.SYS_COLOUR_WINDOWTEXT
                )
            elif default_color == wx.WHITE:
                display_color = wx.SystemSettings.GetColour(
                    wx.SYS_COLOUR_WINDOW
                )
            else:
                display_color = default_color
        picker = widgets.ColourPickerCtrl(self, colour=display_color)
        picker.Bind(wx.EVT_COLOURPICKER_CHANGED, self.on_color_picked)
        return picker

    def set_effective_color(self, color):
        """Set the effective color to display when unchecked.

        Editor provides the effective color from the SSOT model.
        """
        if color is None or (
            isinstance(color, wx.Colour) and not color.IsOk()
        ):
            return
        if not isinstance(color, wx.Colour):
            color = wx.Colour(*color)
        self._effective_color = color
        if not self._color_check_box.IsChecked():
            self._color_picker.SetColour(self._effective_color)

    def on_checked(self, event):
        event.Skip()
        checked = self._color_check_box.IsChecked()
        if not checked and self._effective_color:
            self._color_picker.SetColour(self._effective_color)
        wx.PostEvent(self, ColorEntryEvent())

    def on_color_picked(self, event):
        event.Skip()
        self._color_check_box.SetValue(True)
        wx.PostEvent(self, ColorEntryEvent())

    def GetValue(self):
        return (
            self._color_picker.GetColour()
            if self._color_check_box.IsChecked()
            else None
        )

    def SetValue(self, new_color):
        checked = new_color is not None
        self._color_check_box.SetValue(checked)
        if checked:
            self._color_picker.SetColour(new_color)


IconEntryEvent, EVT_ICONENTRY = newevent.NewEvent()


class IconEntry(widgets.PanelWithBoxSizer):
    """Icon override with a checkbox. Unticked: none, the icon from
    above shows (""). Ticked: the icon picked, or with "No icon" none at
    all, which stops the icons from above (NO_ICON)."""

    def __init__(self, parent, current_icon_id, exclude=None, *args, **kwargs):
        kwargs["orientation"] = wx.HORIZONTAL
        super().__init__(parent, *args, **kwargs)
        self._icon_check_box = self._create_check_box(current_icon_id)
        self._icon_picker = self._create_icon_picker(
            parent, current_icon_id, exclude
        )
        self.add(
            self._icon_check_box,
            flag=wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            border=15,
            proportion=0,
        )
        self.add(
            self._icon_picker,
            flag=wx.ALIGN_CENTER_VERTICAL,
            border=0,
            proportion=1,
        )
        self.fit_no_min_size()

    def _create_check_box(self, current_icon_id):
        check_box = wx.CheckBox(self, label="")
        check_box.SetValue(current_icon_id != "")
        check_box.Bind(wx.EVT_CHECKBOX, self.on_checked)
        return check_box

    def _create_icon_picker(self, parent, current_icon_id, exclude):
        picker = widgets.IconPicker(
            self, _picked(current_icon_id), exclude=exclude
        )
        picker.Bind(wx.EVT_COMBOBOX, self.on_icon_picked)
        return picker

    def on_checked(self, event):
        event.Skip()
        if not self._icon_check_box.IsChecked():
            self._icon_picker.SetValue("")
        wx.PostEvent(self, IconEntryEvent())

    def on_icon_picked(self, event):
        event.Skip()
        self._icon_check_box.SetValue(True)  # "No icon" too: a choice
        wx.PostEvent(self, IconEntryEvent())

    def GetValue(self):
        if self._icon_check_box.IsChecked():
            return self._icon_picker.GetValue() or NO_ICON
        return ""

    def SetValue(self, new_value):
        checked = new_value != ""
        self._icon_check_box.SetValue(checked)
        self._icon_picker.SetValue(_picked(new_value))


def _picked(icon_id):
    """The picker's entry for an icon override: "No icon" for none."""
    return "" if icon_id in ("", NO_ICON, None) else icon_id


ChoiceEntryEvent, EVT_CHOICEENTRY = newevent.NewEvent()


class ChoiceEntry(wx.Choice):
    def __init__(self, parent, choices, current_choice_value, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)
        for choice_value, choice_text in choices:
            self.Append(choice_text, choice_value)
            if choice_value == current_choice_value:
                self.SetSelection(self.GetCount() - 1)
        if self.GetSelection() == wx.NOT_FOUND:
            # Force a selection if necessary:
            self.SetSelection(0)
        self.Bind(wx.EVT_CHOICE, self.on_choice)

    def on_choice(self, event):
        event.Skip()
        wx.PostEvent(self, ChoiceEntryEvent())

    def GetValue(self):
        return self.GetClientData(self.GetSelection())

    def SetValue(self, new_value):
        for index in range(self.GetCount()):
            if new_value == self.GetClientData(index):
                self.SetSelection(index)
                break


TaskEntryEvent, EVT_TASKENTRY = newevent.NewEvent()


class TaskEntry(wx.Panel):
    """A ComboTreeBox with tasks. This class does not inherit from the
    ComboTreeBox widget, because that widget is created using a
    factory function."""

    def __init__(self, parent, root_tasks, selected_task):
        """Initialize the ComboTreeBox, add the root tasks recursively
        and set the selection."""
        super().__init__(parent)
        self._create_interior()
        self._add_tasks_recursively(root_tasks)
        self.SetValue(selected_task)
        # Bind to window close to properly clean up the popup
        self.Bind(wx.EVT_WINDOW_DESTROY, self._on_destroy)

    def __getattr__(self, attr):
        """Delegate unknown attributes to the ComboTreeBox. This is
        needed since we cannot inherit from ComboTreeBox, but have to
        use delegation."""
        return getattr(self._combo_tree_box, attr)

    def _create_interior(self):
        """Create the ComboTreebox widget."""
        self._combo_tree_box = combotreebox.ComboTreeBox(
            self, style=wx.CB_READONLY | wx.CB_SORT | wx.TAB_TRAVERSAL
        )
        self._combo_tree_box.Bind(wx.EVT_COMBOBOX, self.on_task_selected)
        self._popup_frame = self._combo_tree_box.GetTree().GetParent()
        self._popup_frame.Bind(wx.EVT_SHOW, self._on_popup_show)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)
        box_sizer = wx.BoxSizer()
        box_sizer.Add(self._combo_tree_box, flag=wx.EXPAND, proportion=1)
        self.SetSizerAndFit(box_sizer)

    def _add_tasks_recursively(self, tasks, parent_item=None):
        """Add tasks to the ComboTreeBox and then recursively add their
        subtasks."""
        for task in tasks:
            self._add_task_recursively(task, parent_item)

    def _add_task_recursively(self, task, parent_item=None):
        """Add a task to the ComboTreeBox and then recursively add its
        subtasks."""
        item = self._combo_tree_box.Append(task.subject(), parent=parent_item)
        self._combo_tree_box.SetClientData(item, task)
        self._add_tasks_recursively(task.children(), item)

    def on_task_selected(self, event):
        wx.PostEvent(self, TaskEntryEvent())

    def _on_popup_show(self, event):
        """Put the list under its field again: wxGTK can lose the
        position set before a window's first show, and take the height
        of a title bar from it (docs/WINDOW_GEOMETRY.md, Position Lost
        on a Deferred First Show)."""
        event.Skip()
        if event.IsShown():
            box = self._combo_tree_box
            self._popup_frame.SetPosition(
                box.ClientToScreen(0, box.GetSize().height)
            )
            # The size it was given, which is its minimum size too
            self._popup_frame.SetClientSize(self._popup_frame.GetMinSize())

    def _on_char_hook(self, event):
        """Escape closes the open list only. The dialog around it takes
        the key before the list gets it, and closed."""
        if event.GetKeyCode() == wx.WXK_ESCAPE and self._popup_frame.IsShown():
            self._combo_tree_box.Hide()
            self._combo_tree_box.SetFocus()
        else:
            event.Skip()

    def SetValue(self, task):
        """Select the given task."""
        self._combo_tree_box.SetClientDataSelection(task)

    def GetValue(self):
        """Return the selected task."""
        selection = self._combo_tree_box.GetSelection()
        return self._combo_tree_box.GetClientData(selection)

    def _on_destroy(self, event):
        """Clean up the popup frame before destruction to avoid
        RuntimeErrors.

        The wx.lib.combotreebox has issues where focus events fire
        during destruction, causing RuntimeErrors when C++ objects are
        already deleted."""
        event.Skip()
        # Only handle destruction of this specific window
        if event.GetEventObject() is not self:
            return
        try:
            # Try to unbind the kill focus handler before destruction
            popup_frame = self._popup_frame
            if popup_frame:
                try:
                    popup_frame._unbindKillFocus()
                except (RuntimeError, AttributeError):
                    pass  # Already destroyed or doesn't have the method
                # Hide the popup if it's showing
                if popup_frame.IsShown():
                    try:
                        popup_frame.Hide()
                    except RuntimeError:
                        pass  # Already destroyed
        except (RuntimeError, AttributeError):
            pass  # ComboTreeBox already destroyed


RecurrenceEntryEvent, EVT_RECURRENCEENTRY = newevent.NewEvent()


class RecurrenceEntry(wx.Panel):
    horizontal_space = (3, -1)

    def __init__(self, parent, recurrence, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)
        recurrence_frequency_panel = wx.Panel(self)
        self._recurrence_period_entry = wx.Choice(
            recurrence_frequency_panel,
            choices=[
                _("None"),
                _("Daily"),
                _("Weekly"),
                _("Monthly"),
                _("Yearly"),
            ],
        )
        self._recurrence_period_entry.Bind(
            wx.EVT_CHOICE, self.on_recurrence_period_edited
        )
        self._recurrence_frequency_entry = widgets.SpinCtrl(
            recurrence_frequency_panel, size=(120, -1), value=1, min=1
        )
        self._recurrence_frequency_entry.Bind(
            wx.EVT_SPINCTRL, self.on_recurrence_edited
        )
        self._recurrence_static_text = wx.StaticText(
            recurrence_frequency_panel, label="reserve some space"
        )
        self._recurrence_same_weekday_check_box = wx.CheckBox(
            recurrence_frequency_panel,
            label=_("keeping dates on the same weekday"),
        )
        self._recurrence_same_weekday_check_box.Bind(
            wx.EVT_CHECKBOX, self.on_recurrence_edited
        )
        panel_sizer = wx.BoxSizer(wx.HORIZONTAL)
        panel_sizer.Add(
            self._recurrence_period_entry, flag=wx.ALIGN_CENTER_VERTICAL
        )
        panel_sizer.Add(self.horizontal_space)
        panel_sizer.Add(
            wx.StaticText(recurrence_frequency_panel, label=_(", every")),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        panel_sizer.Add(self.horizontal_space)
        panel_sizer.Add(
            self._recurrence_frequency_entry, flag=wx.ALIGN_CENTER_VERTICAL
        )
        panel_sizer.Add(self.horizontal_space)
        panel_sizer.Add(
            self._recurrence_static_text, flag=wx.ALIGN_CENTER_VERTICAL
        )
        panel_sizer.Add(self.horizontal_space)
        panel_sizer.Add(
            self._recurrence_same_weekday_check_box,
            proportion=1,
            flag=wx.EXPAND,
        )
        recurrence_frequency_panel.SetSizerAndFit(panel_sizer)
        self._recurrence_sizer = panel_sizer

        # Weekday selector panel for weekly recurrence
        weekday_panel = wx.Panel(self)
        weekday_panel_sizer = wx.BoxSizer(wx.HORIZONTAL)
        weekday_panel_sizer.Add(
            wx.StaticText(weekday_panel, label=_("On days:")),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        weekday_panel_sizer.Add((6, -1))
        # Weekday names starting from Monday (0) to Sunday (6)
        weekday_names = [
            _("Mon"),
            _("Tue"),
            _("Wed"),
            _("Thu"),
            _("Fri"),
            _("Sat"),
            _("Sun"),
        ]
        self._weekday_check_boxes = []
        for i, day_name in enumerate(weekday_names):
            cb = wx.CheckBox(weekday_panel, label=day_name)
            cb.Bind(wx.EVT_CHECKBOX, self.on_recurrence_edited)
            self._weekday_check_boxes.append(cb)
            weekday_panel_sizer.Add(cb, flag=wx.ALIGN_CENTER_VERTICAL)
            if i < len(weekday_names) - 1:
                weekday_panel_sizer.Add((6, -1))
        weekday_panel.SetSizerAndFit(weekday_panel_sizer)
        self._weekday_panel = weekday_panel

        # schedulePanel created before maxPanel for correct tab order
        # (top-to-bottom)
        schedule_panel = wx.Panel(self)
        panel_sizer = wx.BoxSizer(wx.HORIZONTAL)
        label = wx.StaticText(
            schedule_panel, label=_("Schedule each next recurrence based on")
        )
        panel_sizer.Add(label, flag=wx.ALIGN_CENTER_VERTICAL)
        panel_sizer.Add((3, -1))
        self._schedule_choice = wx.Choice(
            schedule_panel,
            choices=[
                _("previous planned start and/or due date"),
                _("last completion date"),
            ],
        )
        self._schedule_choice.Bind(wx.EVT_CHOICE, self.on_recurrence_edited)
        if operating_system.is_mac():
            # On Mac OS X, the wx.Choice gets too little vertical space
            # by default
            size = self._schedule_choice.GetSize()
            self._schedule_choice.SetMinSize((size[0], size[1] + 1))
        panel_sizer.Add(self._schedule_choice, flag=wx.ALIGN_CENTER_VERTICAL)
        schedule_panel.SetSizerAndFit(panel_sizer)

        max_panel = wx.Panel(self)
        panel_sizer = wx.BoxSizer(wx.HORIZONTAL)

        self._max_recurrence_check_box = wx.CheckBox(max_panel)
        self._max_recurrence_check_box.Bind(
            wx.EVT_CHECKBOX, self.on_max_recurrence_checked
        )
        self._max_recurrence_count_entry = widgets.SpinCtrl(
            max_panel, size=(120, -1), value=1, min=1
        )
        self._max_recurrence_count_entry.Bind(
            wx.EVT_SPINCTRL, self.on_recurrence_edited
        )
        panel_sizer.Add(
            self._max_recurrence_check_box, flag=wx.ALIGN_CENTER_VERTICAL
        )
        panel_sizer.Add(self.horizontal_space)
        panel_sizer.Add(
            wx.StaticText(max_panel, label=_("Stop after")),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        panel_sizer.Add(self.horizontal_space)
        panel_sizer.Add(
            self._max_recurrence_count_entry, flag=wx.ALIGN_CENTER_VERTICAL
        )
        panel_sizer.Add(self.horizontal_space)
        panel_sizer.Add(
            wx.StaticText(max_panel, label=_("recurrences")),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        max_panel.SetSizerAndFit(panel_sizer)

        # Stop after date using DateTimeComboCtrl
        stop_panel = wx.Panel(self)
        panel_sizer = wx.BoxSizer(wx.HORIZONTAL)

        # value=None means unchecked (no stop date); when user checks
        # it, defaults to "now"
        self._recurrence_stop_date_time_combo = widgets.DateTimeComboCtrl(
            stop_panel,
            value=None,  # unchecked by default
            hour_choices=get_suggested_hour_choices,
            minute_choices=get_suggested_minute_choices,
        )
        # Bind value change - fires on checkbox toggle AND date/time
        # edits
        self._recurrence_stop_date_time_combo.Bind(
            widgets.EVT_VALUE_CHANGED, self.on_recurrence_edited
        )
        panel_sizer.Add(
            self._recurrence_stop_date_time_combo.get_check_box(),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        panel_sizer.Add(self.horizontal_space)
        panel_sizer.Add(
            wx.StaticText(stop_panel, label=_("Stop after")),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        panel_sizer.Add(self.horizontal_space)
        panel_sizer.Add(
            self._recurrence_stop_date_time_combo.get_date_ctrl(),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        panel_sizer.Add(self.horizontal_space)
        panel_sizer.Add(
            self._recurrence_stop_date_time_combo.get_time_ctrl(),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        stop_panel.SetSizerAndFit(panel_sizer)

        # Store sub-panels for external layout (DatesPage places them as
        # separate grid rows so they get the same spacing as other
        # entries).
        self._sub_panels = [
            recurrence_frequency_panel,
            self._weekday_panel,
            schedule_panel,
            max_panel,
            stop_panel,
        ]
        # RecurrenceEntry itself is invisible; sub-panels are reparented
        self.Hide()
        self.SetValue(recurrence)

    def get_sub_panels(self):
        """Return the list of sub-panels for external layout."""
        return list(self._sub_panels)

    def update_recurrence_label(self):
        recurrence_dict = {
            0: _("period,"),
            1: _("day(s),"),
            2: _("week(s),"),
            3: _("month(s),"),
            4: _("year(s),"),
        }
        recurrence_label = recurrence_dict[
            self._recurrence_period_entry.Selection
        ]
        self._recurrence_static_text.SetLabel(recurrence_label)
        self._recurrence_same_weekday_check_box.Enable(
            self._recurrence_period_entry.Selection in (3, 4)
        )
        # Enable weekday checkboxes only when weekly is selected (index
        # 2)
        weekly_selected = self._recurrence_period_entry.Selection == 2
        for cb in self._weekday_check_boxes:
            cb.Enable(weekly_selected)
        self._recurrence_sizer.Layout()

    def on_recurrence_period_edited(self, event):
        recurrence_on = event.String != _("None")
        self._max_recurrence_check_box.Enable(recurrence_on)
        if recurrence_on:
            self._recurrence_stop_date_time_combo.SetEditable()
        else:
            self._recurrence_stop_date_time_combo.deactivate_value()
            self._recurrence_stop_date_time_combo.SetReadOnly()
        self._recurrence_frequency_entry.Enable(recurrence_on)
        self._schedule_choice.Enable(recurrence_on)
        self._max_recurrence_count_entry.Enable(
            recurrence_on and self._max_recurrence_check_box.IsChecked()
        )
        self.update_recurrence_label()
        self.on_recurrence_edited()

    def on_max_recurrence_checked(self, event):
        max_recurrence_on = event.IsChecked()
        self._max_recurrence_count_entry.Enable(max_recurrence_on)
        self.on_recurrence_edited()

    def on_recurrence_edited(self, event=None):
        wx.PostEvent(self, RecurrenceEntryEvent())

    def SetValue(self, recurrence):
        # How many times the task has recurred: no field shows it, and
        # "Stop after" counts it
        self._count = recurrence.count
        index = {"": 0, "daily": 1, "weekly": 2, "monthly": 3, "yearly": 4}[
            recurrence.unit
        ]
        self._recurrence_period_entry.Selection = index
        self._max_recurrence_check_box.Enable(bool(recurrence))
        self._max_recurrence_check_box.SetValue(recurrence.max > 0)
        self._max_recurrence_count_entry.Enable(recurrence.max > 0)
        if recurrence.max > 0:
            self._max_recurrence_count_entry.Value = recurrence.max
        self._recurrence_frequency_entry.Enable(bool(recurrence))
        self._recurrence_frequency_entry.Value = recurrence.amount
        self._recurrence_same_weekday_check_box.Value = (
            recurrence.same_weekday
            if recurrence.unit in ("monthly", "yearly")
            else False
        )
        # Set weekday checkboxes
        for i, cb in enumerate(self._weekday_check_boxes):
            cb.SetValue(i in recurrence.weekdays)
        self._schedule_choice.Selection = (
            1 if recurrence.recur_based_on_completion else 0
        )
        self._schedule_choice.Enable(bool(recurrence))
        if bool(recurrence):
            self._recurrence_stop_date_time_combo.SetEditable()
            has_stop_datetime = recurrence.stop_datetime != date.DateTime()
            if has_stop_datetime:
                self._recurrence_stop_date_time_combo.SetValue(
                    recurrence.stop_datetime
                )
            else:
                self._recurrence_stop_date_time_combo.deactivate_value()
        else:
            self._recurrence_stop_date_time_combo.deactivate_value()
            self._recurrence_stop_date_time_combo.SetReadOnly()
        self.update_recurrence_label()

    def GetValue(self):
        recurrence_dict = {
            0: "",
            1: "daily",
            2: "weekly",
            3: "monthly",
            4: "yearly",
        }
        kwargs = dict(
            unit=recurrence_dict[self._recurrence_period_entry.Selection],
            count=self._count,
        )
        if self._max_recurrence_check_box.IsChecked():
            kwargs["maximum"] = self._max_recurrence_count_entry.Value
        kwargs["amount"] = self._recurrence_frequency_entry.Value
        kwargs["same_weekday"] = (
            self._recurrence_same_weekday_check_box.IsChecked()
        )
        kwargs["recur_based_on_completion"] = bool(
            self._schedule_choice.Selection
        )
        if self._recurrence_stop_date_time_combo.IsActive():
            kwargs["stop_datetime"] = (
                self._recurrence_stop_date_time_combo.GetValue()
            )
        # Get selected weekdays (0-6 for Mon-Sun)
        kwargs["weekdays"] = [
            i
            for i, cb in enumerate(self._weekday_check_boxes)
            if cb.IsChecked()
        ]
        return date.Recurrence(**kwargs)
