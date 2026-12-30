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

from taskcoachlib import (
    meta,
    patterns,
    command,
    render,
)
from taskcoachlib.config import settings
from taskcoachlib.domain import date
from taskcoachlib.gui.icons.icon_library import icon_catalog, LIST_ICON_SIZE
from taskcoachlib.i18n import _
import wx


class ReminderDialog(patterns.Observer, wx.Dialog):
    """
    Reminder dialog with proper tab navigation.

    Uses wx.GridBagSizer for layout to ensure all controls are tabbable.
    Tab order: OK, then left-to-right, top-to-bottom.
    """

    FREEZE_DURATION_MS = 2000  # Freeze duration in milliseconds

    @classmethod
    def is_open_for(cls, task):
        """Check if a reminder dialog is already open for this task.

        SSOT: Checks actual windows, not a tracking dict.
        Used by ReminderController to avoid duplicate dialogs.
        """
        for window in wx.GetTopLevelWindows():
            if isinstance(window, cls):
                if hasattr(window, "task") and window.task is task:
                    if window.IsShown():
                        return True
        return False

    def __init__(self, task, task_list, effort_list, parent, *args, **kwargs):
        kwargs["title"] = _("%(name)s reminder - %(task)s") % dict(
            name=meta.name, task=task.subject(recursive=True)
        )
        kwargs["style"] = kwargs.get("style", wx.DEFAULT_DIALOG_STYLE)
        super().__init__(parent, *args, **kwargs)
        self._is_frozen = False
        self.SetIcon(
            icon_catalog.get_wx_icon("nuvola_apps_korganizer", LIST_ICON_SIZE)
        )
        self.task = task
        self.task_list = task_list
        self.effort_list = effort_list
        # Self-heal: whatever changes the task, the file or its
        # reminder, the window checks it is still due
        # (docs/UNDO_REDO.md, Windows)
        self.register_observer(
            self.on_reminder_may_be_gone,
            event_type=self.task_list.remove_item_event_type(),
            event_source=self.task_list,
        )
        for event_type in (
            task.completion_date_time_changed_event_type(),
            task.reminder_changed_event_type(),
        ):
            self.register_observer(
                self.on_reminder_may_be_gone,
                event_type=event_type,
                event_source=task,
            )
        self.register_observer(
            self.on_reminder_may_be_gone, event_type="commandhistory.changed"
        )
        self.register_observer(
            self.on_tracking_changed,
            event_type=task.tracking_changed_event_type(),
            event_source=task,
        )
        self.open_task_after_close = self.ignore_snooze_option = False

        # Main sizer
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Grid for form layout - all controls directly on dialog for
        # proper tabbing
        grid = wx.FlexGridSizer(cols=2, vgap=8, hgap=8)
        grid.AddGrowableCol(1, 1)

        # Row 1: Task label and buttons
        grid.Add(
            wx.StaticText(self, label=_("Task") + ":"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_RIGHT,
        )

        task_button_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self.open_task = wx.Button(
            self, label=self.task.subject(recursive=True)
        )
        self.open_task.Bind(wx.EVT_BUTTON, self.on_open_task)
        task_button_sizer.Add(self.open_task, flag=wx.ALIGN_CENTER_VERTICAL)
        task_button_sizer.AddSpacer(3)
        self.tracking_button = wx.BitmapButton(self)
        self.set_tracking_icon()
        self.tracking_button.Bind(
            wx.EVT_BUTTON, self.on_start_or_stop_tracking
        )
        task_button_sizer.Add(
            self.tracking_button, flag=wx.ALIGN_CENTER_VERTICAL
        )
        grid.Add(task_button_sizer, flag=wx.EXPAND)

        # Row 2: Reminder date/time label and value
        grid.Add(
            wx.StaticText(self, label=_("Reminder date/time") + ":"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_RIGHT,
        )
        grid.Add(
            wx.StaticText(self, label=render.date_time(self.task.reminder())),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )

        # Row 3: Snooze label and dropdown
        grid.Add(
            wx.StaticText(self, label=_("Snooze") + ":"),
            flag=wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_RIGHT,
        )
        self.snooze_options = wx.Choice(self)
        snooze_times = [0] + settings.view.snoozetimes
        default_snooze_time = settings.view.defaultsnoozetime
        selection_index = 1
        for minutes, label in date.snooze_choices:
            if minutes in snooze_times:
                self.snooze_options.Append(
                    label, date.TimeDelta(minutes=minutes)
                )
                if minutes == default_snooze_time:
                    selection_index = self.snooze_options.Count - 1
        self.snooze_options.SetSelection(
            min(selection_index, self.snooze_options.Count - 1)
        )
        grid.Add(self.snooze_options, flag=wx.ALIGN_CENTER_VERTICAL)

        # Row 4: Empty label and checkbox
        grid.Add(wx.StaticText(self, label=""), flag=wx.ALIGN_RIGHT)
        self.replace_default_snooze_time = wx.CheckBox(
            self,
            label=_(
                "Also make this the default snooze time for future "
                "reminders"
            ),
        )
        self.replace_default_snooze_time.SetValue(
            settings.view.replacedefaultsnoozetime
        )
        grid.Add(self.replace_default_snooze_time, flag=wx.EXPAND)

        main_sizer.Add(grid, proportion=1, flag=wx.ALL | wx.EXPAND, border=10)

        # Button row
        button_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self.ok_button = wx.Button(self, wx.ID_OK, _("OK"))
        self.ok_button.Bind(wx.EVT_BUTTON, self.on_ok)
        self.mark_completed = wx.Button(self, label=_("Mark task completed"))
        self.mark_completed.Bind(wx.EVT_BUTTON, self.on_mark_task_completed)
        if self.task.completed():
            self.mark_completed.Disable()

        # Right-align buttons (standard UX)
        button_sizer.AddStretchSpacer()
        button_sizer.Add(self.ok_button, flag=wx.RIGHT, border=5)
        button_sizer.Add(self.mark_completed)

        main_sizer.Add(button_sizer, flag=wx.ALL | wx.EXPAND, border=10)

        self.SetSizer(main_sizer)
        self.Bind(wx.EVT_CLOSE, self.on_close)

        # Set tab order: OK first, then left-to-right, top-to-bottom
        # This ensures first Tab after unfreeze goes to OK button
        # Order: ok_button -> mark_completed -> open_task ->
        #        tracking_button -> snooze_options ->
        #        replace_default_snooze_time
        self.mark_completed.MoveAfterInTabOrder(self.ok_button)
        self.open_task.MoveAfterInTabOrder(self.mark_completed)
        self.tracking_button.MoveAfterInTabOrder(self.open_task)
        self.snooze_options.MoveAfterInTabOrder(self.tracking_button)
        self.replace_default_snooze_time.MoveAfterInTabOrder(
            self.snooze_options
        )

        self.Fit()
        self.Layout()
        # Ensure minimum size
        size = self.GetSize()
        if size.height < 200:
            self.SetSize(size.width, 200)
            self.Layout()

        self.RequestUserAttention()
        self._freeze_dialog()
        # Play reminder sound
        from taskcoachlib import sounds

        sounds.play(settings.feature.reminder_sound)

    def _freeze_dialog(self):
        """Freeze dialog to prevent accidental actions."""
        self._is_frozen = True
        self.Disable()
        patterns.later.call(
            self, self.FREEZE_DURATION_MS, self._unfreeze_dialog
        )

    def _unfreeze_dialog(self):
        """Unfreeze dialog and re-enable interaction."""
        if not self._is_frozen:
            return
        self._is_frozen = False
        self.Enable()
        # Do NOT set focus on any control - let focus remain on
        # background
        # This prevents accidental actions from keyboard input

    def on_open_task(self, event):
        self.open_task_after_close = True
        self.Close()

    def on_start_or_stop_tracking(self, event):
        if self.task.is_being_tracked():
            # This task's only: others may be tracked too
            command.StopEffortCommand(
                self.effort_list, self.task.active_efforts()
            ).do()
        else:
            command.StartEffortCommand(self.task_list, [self.task]).do()
        self.set_tracking_icon()

    def on_tracking_changed(self, event):
        self.set_tracking_icon()

    def set_tracking_icon(self):
        icon_id = (
            "taskcoach_actions_clock_stop_icon"
            if self.task.is_being_tracked()
            else "nuvola_apps_clock"
        )
        self.tracking_button.SetBitmapLabel(
            icon_catalog.get_bitmap(icon_id, LIST_ICON_SIZE)
        )

    def on_mark_task_completed(self, event):
        self.ignore_snooze_option = True
        self.Close()
        command.MarkCompletedCommand(self.task_list, [self.task]).do()

    def on_reminder_may_be_gone(self, event):
        patterns.later.soon(self, self.__close_unless_due)

    def is_due(self):
        """Whether the reminder that opened the window still stands: its
        task in the file, not completed, its reminder not moved past
        now (snoozed, changed or cleared)."""
        return (
            any(each is self.task for each in self.task_list)
            and not self.task.completed()
            and self.task.reminder() <= date.Now()
        )

    def __close_unless_due(self):
        """Close quietly, changing nothing: no snooze."""
        if self.is_due():
            return
        self.ignore_snooze_option = True
        self._is_frozen = False  # A freeze guards the user's clicks only
        self.Close()

    def on_close(self, event):
        # Block closing during freeze period to prevent accidental
        # dismissal
        if self._is_frozen:
            event.Veto()
            return

        # Stop listening, to prevent callbacks on the destroyed dialog
        self.remove_observer(self.on_reminder_may_be_gone)
        self.remove_observer(self.on_tracking_changed)

        event.Skip()
        # Safety check - verify controls exist before accessing
        if (
            not hasattr(self, "replace_default_snooze_time")
            or self.replace_default_snooze_time is None
        ):
            self.remove_instance()
            return
        replace_default_snooze_time = (
            self.replace_default_snooze_time.GetValue()
        )
        if replace_default_snooze_time:
            selection = self.snooze_options.Selection
            minutes = self.snooze_options.GetClientData(selection).minutes()
            settings.view.defaultsnoozetime = int(minutes)
        settings.view.replacedefaultsnoozetime = replace_default_snooze_time
        self.remove_instance()

    def on_ok(self, event):
        event.Skip()
        self.Close()
