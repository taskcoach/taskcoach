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
"""

# In place editors for viewers.

import wx
from wx.lib.agw import hypertreelist
from taskcoachlib import widgets
from taskcoachlib.domain import date
from taskcoachlib.gui.dialog.entry import (
    get_suggested_hour_choices,
    get_suggested_minute_choices,
)
from taskcoachlib import patterns


class KillFocusAcceptsEditsMixin:
    """In-place editors keep the typed value however the editing stops
    (a click elsewhere, another cell's edit, a refresh), but on Escape
    or when the item edited is deleted, which call CancelEditing(). The
    tree stops the editing before the focus moves, so the focus cannot
    tell the two apart.

    The editing also stops once the focus has left the editor and its
    parts for anything else: another view, a menu, a dialog, another
    application. Its own popups and a text field's own menu keep it
    (docs/LIST_MANAGEMENT.md#in-place-editing)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.Bind(wx.EVT_CHILD_FOCUS, self.__on_focus_entered)
        self.Bind(wx.EVT_CONTEXT_MENU, self.__on_context_menu)

    @staticmethod
    def __on_context_menu(event):
        # The text field's own menu opens (Cut, Copy, Paste), not the
        # list's item menu, which took the row below for the one clicked
        event.StopPropagation()
        event.Skip()

    def StopEditing(self):
        try:
            self.AcceptChanges()
            self.Finish()
        except RuntimeError:
            pass

    def Finish(self):
        if self._finished:
            return
        focus = wx.Window.FindFocus()
        if focus is not None and not self.__holds(focus):
            # Finish() would take the focus back from where it went
            self._finished = True
            self._owner.ResetEditControl()
            return
        super().Finish()
        # Given again once the editor is destroyed: wx makes a window
        # with a focusable child unfocusable in GTK, so Finish() handed
        # the focus to the editor, which takes it along
        owner = self._owner
        patterns.later.soon(owner, owner.SetFocusIgnoringChildren)

    def has_open_popup(self):
        """Whether a popup of the editor's own is shown."""
        return False

    def __on_focus_entered(self, event):
        # The editor itself or one of its parts: a composite editor's
        # focus moves between its fields
        event.Skip()
        part = wx.Window.FindFocus()
        if part is not None:
            # On the part itself: the date's combo control forwards
            # Bind(), not Unbind(), to its date fields
            wx.EvtHandler.Unbind(
                part, wx.EVT_KILL_FOCUS, handler=self.__on_focus_left
            )
            wx.EvtHandler.Bind(part, wx.EVT_KILL_FOCUS, self.__on_focus_left)

    def __on_focus_left(self, event):
        event.Skip()
        # Once settled: Tab moves it to another part
        patterns.later.soon(self, self.__stop_unless_focused)

    def __stop_unless_focused(self):
        if self._finished or self.has_open_popup():
            return
        if not self.__holds(wx.Window.FindFocus()):
            self.StopEditing()

    def __holds(self, window):
        # A popup is a top-level window, its parent one of the parts
        while window is not None:
            if window is self:
                return True
            window = window.GetParent()
        return False


class SubjectCtrl(KillFocusAcceptsEditsMixin, hypertreelist.EditTextCtrl):
    """Single line inline control for editing item subjects."""

    pass


class DescriptionCtrl(KillFocusAcceptsEditsMixin, hypertreelist.EditTextCtrl):
    """Multiline inline text control for editing item descriptions."""

    def __init__(self, *args, **kwargs):
        kwargs["style"] = kwargs.get("style", 0) | wx.TE_MULTILINE
        super().__init__(*args, **kwargs)


class EscapeKeyMixin:
    """Mixin class for text(like) controls to properly handle the Escape
    key. The inheriting class needs to bind to the event handler. For
    example:
    self._spinCtrl.Bind(wx.EVT_KEY_DOWN, self.OnKeyDown)"""

    def OnKeyDown(self, event):
        key_code = event.GetKeyCode()
        if key_code == wx.WXK_ESCAPE:
            self.CancelEditing()
        elif (
            key_code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER)
            and not event.ShiftDown()
        ):
            # Notify the owner about the changes
            self.AcceptChanges()
            # Even if vetoed, close the control (consistent with MSW)
            patterns.later.soon(self, self.Finish)
        else:
            event.Skip()


class _SpinCtrl(
    EscapeKeyMixin,
    KillFocusAcceptsEditsMixin,
    hypertreelist.EditCtrl,
    widgets.SpinCtrl,
):
    """Base spin control class."""

    def __init__(
        self, parent, wx_id, item, column, owner, value, *args, **kwargs
    ):
        super().__init__(
            parent, wx_id, item, column, owner, str(value), *args, **kwargs
        )
        self._text_ctrl.Bind(wx.EVT_KEY_DOWN, self.OnKeyDown)


class PriorityCtrl(_SpinCtrl):
    """Spin control for priority. Since priorities can be any negative
    or positive integer we don't need to set an allowed range."""

    pass


class PercentageCtrl(_SpinCtrl):
    """Spin control for percentages."""

    def __init__(self, *args, **kwargs):
        super().__init__(min=0, max=100, *args, **kwargs)


class Panel(wx.Panel):
    """Panel class for inline controls that need to be put into a
    panel."""

    def __init__(self, parent, wx_id, value, *args, **kwargs):
        # Don't pass the value argument to the wx.Panel since it doesn't
        # take a value argument
        super().__init__(parent, wx_id, *args, **kwargs)

    def make_sizer(self, control):
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(control, flag=wx.EXPAND)
        self.SetSizerAndFit(sizer)


class BudgetCtrl(
    EscapeKeyMixin, KillFocusAcceptsEditsMixin, hypertreelist.EditCtrl, Panel
):
    """Inline control for editing budgets: the task editor's duration
    field, days, hours, minutes and seconds."""

    def __init__(self, parent, wx_id, item, column, owner, value):
        super().__init__(parent, wx_id, item, column, owner)
        self.__duration_ctrl = widgets.MaskedDurationCtrl(
            self, show_seconds=True
        )
        self.__duration_ctrl.set_duration(value)
        self.__duration_ctrl.Bind(wx.EVT_KEY_DOWN, self.OnKeyDown)
        self.make_sizer(self.__duration_ctrl)

    def GetValue(self):
        return self.__duration_ctrl.get_duration()


class AmountCtrl(
    EscapeKeyMixin, KillFocusAcceptsEditsMixin, hypertreelist.EditCtrl, Panel
):
    """Inline control for editing amounts, typed freely: the task
    editor's CurrencyCtrl (docs/MONETARY_CONTROLS.md)."""

    def __init__(self, parent, wx_id, item, column, owner, value):
        super().__init__(parent, wx_id, item, column, owner)
        self.__amount_ctrl = widgets.CurrencyCtrl(self, value)
        self.__amount_ctrl.Bind(wx.EVT_KEY_DOWN, self.OnKeyDown)
        self.make_sizer(self.__amount_ctrl)

    def GetValue(self):
        return self.__amount_ctrl.GetValue()


class DateTimeCtrl(
    EscapeKeyMixin, KillFocusAcceptsEditsMixin, hypertreelist.EditCtrl, Panel
):
    """Inline date and time picker control using DateTimeComboCtrl."""

    def __init__(self, parent, wx_id, item, column, owner, value, **kwargs):
        # Not used: DateTimeComboCtrl has no dropdown of offsets from
        # the planned start (docs/MASTER_SCHEDULER_REFACTOR.md, P109)
        kwargs.pop("relative", False)
        kwargs.pop("start_date_time", None)
        super().__init__(parent, wx_id, item, column, owner)

        # Convert empty DateTime to None for DateTimeComboCtrl
        # (unchecked state)
        combo_value = None if value == date.DateTime() else value

        self._date_time_combo = widgets.DateTimeComboCtrl(
            self,
            value=combo_value,
            hour_choices=get_suggested_hour_choices,
            minute_choices=get_suggested_minute_choices,
        )

        # Get widgets directly (they're children of self) - don't use
        # create_row_panel which creates a nested panel that breaks tab
        # sequence and focus handling
        self._checkbox = self._date_time_combo.get_check_box()
        self._date_ctrl = self._date_time_combo.get_date_ctrl()
        self._time_ctrl = self._date_time_combo.get_time_ctrl()

        # Tab order for cycling within the editor
        self._tab_order = [self._checkbox, self._date_ctrl, self._time_ctrl]

        # Arrange horizontally
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(self._checkbox, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)
        sizer.Add(self._date_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)
        sizer.Add(self._time_ctrl, 0, wx.ALIGN_CENTER_VERTICAL)
        self.SetSizerAndFit(sizer)

        # Bind key events - handle Tab ourselves to stay within the
        # editor
        self._checkbox.Bind(wx.EVT_KEY_DOWN, self._on_key_down)
        self._date_ctrl.Bind(wx.EVT_KEY_DOWN, self._on_key_down)
        self._time_ctrl.Bind(wx.EVT_KEY_DOWN, self._on_key_down)

    def _on_key_down(self, event):
        """Handle key events, including Tab for internal navigation."""
        key_code = event.GetKeyCode()
        if key_code == wx.WXK_TAB:
            # Navigate within the editor's controls, don't let it escape
            self._navigate_tab(event.ShiftDown())
        elif key_code == wx.WXK_ESCAPE:
            self.CancelEditing()
        elif (
            key_code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER)
            and not event.ShiftDown()
        ):
            self.AcceptChanges()
            patterns.later.soon(self, self.Finish)
        else:
            event.Skip()

    def _navigate_tab(self, backward=False):
        """Navigate Tab within the editor's child controls."""
        focused = wx.Window.FindFocus()
        try:
            idx = self._tab_order.index(focused)
        except ValueError:
            # Focus not on a known control, go to first
            idx = -1 if not backward else len(self._tab_order)

        if backward:
            idx -= 1
            if idx < 0:
                idx = len(self._tab_order) - 1
        else:
            idx += 1
            if idx >= len(self._tab_order):
                idx = 0

        self._tab_order[idx].SetFocus()

    def has_open_popup(self):
        return self._date_time_combo.has_open_popup()

    def GetValue(self):
        value = self._date_time_combo.GetValue()
        # Convert None back to empty DateTime for domain compatibility
        return value if value is not None else date.DateTime()
