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

import wx
from taskcoachlib.thirdparty.wxScheduler import (
    wxScheduler,
    wxSchedule,
    EVT_SCHEDULE_ACTIVATED,
    EVT_SCHEDULE_RIGHT_CLICK,
    EVT_SCHEDULE_DCLICK,
    EVT_PERIODWIDTH_CHANGED,
    wxReportScheduler,
    wxTimeFormat,
)
from taskcoachlib.thirdparty.wxScheduler.wxSchedulerConstants import (
    wxSCHEDULER_WEEKSTART_MONDAY,
    wxSCHEDULER_WEEKSTART_SUNDAY,
)
from taskcoachlib.domain import date
from taskcoachlib.widgets import draganddrop
from taskcoachlib import command, render
from . import tooltip
from taskcoachlib import patterns


class _CalendarContent(tooltip.ToolTipMixin, wxScheduler):
    def __init__(
        self,
        parent,
        taskList,
        on_select,
        on_edit,
        on_create,
        on_change_config,
        popup_menu,
        *args,
        **kwargs
    ):
        self.getItemTooltipData = parent.getItemTooltipData

        self.__on_drop_url_callback = kwargs.pop("on_drop_url", None)
        self.__on_drop_files_callback = kwargs.pop("on_drop_files", None)
        self.__on_drop_mail_callback = kwargs.pop("on_drop_mail", None)

        self.dropTarget = draganddrop.DropTarget(
            self.on_drop_url, self.on_drop_files, self.on_drop_mail
        )

        super().__init__(parent, wx.ID_ANY, *args, **kwargs)

        self.SetDropTarget(self.dropTarget)

        self.selectCommand = on_select
        self.editCommand = on_edit
        self.createCommand = on_create
        self.changeConfigCb = on_change_config
        self.popupMenu = popup_menu

        self.__tip = tooltip.SimpleToolTip(self)
        self.__selection = []

        self.__showNoPlannedStartDate = False
        self.__showNoDueDate = False
        self.__showUnplanned = False

        self.SetShowWorkHour(False)
        self.SetResizable(True)

        self.taskList = taskList
        self.RefreshAllItems(0)

        self.Bind(EVT_SCHEDULE_ACTIVATED, self.on_activation)
        self.Bind(EVT_SCHEDULE_RIGHT_CLICK, self.on_popup)
        self.Bind(EVT_SCHEDULE_DCLICK, self.on_edit)
        self.Bind(EVT_PERIODWIDTH_CHANGED, self.on_change_config)

        wxTimeFormat.SetFormatFunction(self.__format_time)

    @staticmethod
    def __format_time(
        date_time, includeMinutes=False  # noqa: N803 (wxScheduler's)
    ):
        return render.time(
            TaskSchedule.tcDateTime(date_time), minutes=includeMinutes
        )

    def _handle_drop(self, x, y, dropped_object, cb):
        if cb is not None:
            _, _, item = self._findSchedule(wx.Point(x, y))

            if item is not None:
                if isinstance(item, TaskSchedule):
                    cb(item.task, dropped_object)
                else:
                    datetime = date.DateTime(
                        item.GetYear(), item.GetMonth() + 1, item.GetDay()
                    )
                    cb(
                        None,
                        dropped_object,
                        plannedStartDateTime=datetime,
                        dueDateTime=datetime.endOfDay(),
                    )

    def GetPrintout(self, settings):
        return wxReportScheduler(
            self.GetViewType(),
            self.GetStyle(),
            self.GetDrawer(),
            self.GetDate(),
            self.GetWeekStart(),
            self.GetPeriodCount(),
            self.GetSchedules(),
        )

    def on_drop_url(self, x, y, url):
        self._handle_drop(x, y, url, self.__on_drop_url_callback)

    def on_drop_files(self, x, y, filenames):
        self._handle_drop(x, y, filenames, self.__on_drop_files_callback)

    def on_drop_mail(self, x, y, mails):
        self._handle_drop(x, y, mails, self.__on_drop_mail_callback)

    def SetShowNoStartDate(self, do_show):
        self.__showNoPlannedStartDate = do_show
        self.RefreshAllItems(0)

    def SetShowNoDueDate(self, do_show):
        self.__showNoDueDate = do_show
        self.RefreshAllItems(0)

    def SetShowUnplanned(self, do_show):
        self.__showUnplanned = do_show
        self.RefreshAllItems(0)

    def on_change_config(self, event):  # pylint: disable=W0613
        self.changeConfigCb()

    def Select(self, schedule=None):
        if self.__selection:
            self.taskMap[self.__selection[0].id()].SetSelected(False)

        if schedule is None:
            self.__selection = []
        else:
            self.__selection = [schedule.task]
            schedule.SetSelected(True)

        patterns.later.soon(self, self.__safe_select_command)

    def __safe_select_command(self):
        """Safely call selectCommand, guarding against deleted C++ objects."""
        try:
            if self:
                self.selectCommand()
        except RuntimeError:
            # wrapped C/C++ object has been deleted
            pass

    def select_task(self, task):
        if task.id() in self.taskMap:
            self.Select(self.taskMap[task.id()])

    def on_activation(self, event):
        self.SetFocus()
        self.Select(event.schedule)

    def on_popup(self, event):
        self.on_activation(event)
        patterns.later.soon(self, self.__safe_popup_menu)

    def __safe_popup_menu(self):
        """Safely show popup menu, guarding against deleted C++ objects."""
        try:
            if self:
                self.PopupMenu(self.popupMenu)
        except RuntimeError:
            # wrapped C/C++ object has been deleted
            pass

    def on_edit(self, event):
        if event.schedule is None:
            if event.date is not None:
                self.createCommand(
                    date.DateTime(
                        event.date.GetYear(),
                        event.date.GetMonth() + 1,
                        event.date.GetDay(),
                        event.date.GetHour(),
                        event.date.GetMinute(),
                        event.date.GetSecond(),
                    )
                )
        else:
            self.editCommand(event.schedule.task)

    def RefreshAllItems(self, count):  # pylint: disable=W0613
        x, y = self.GetViewStart()
        selection_id = None
        if self.__selection:
            selection_id = self.__selection[0].id()
        self.__selection = []

        self.DeleteAll()

        schedules = []
        self.taskMap = {}  # pylint: disable=W0201
        max_date_time = date.DateTime()

        for task in self.taskList:
            if (
                task.plannedStartDateTime() == max_date_time
                or not task.completed()
            ):
                if (
                    task.plannedStartDateTime() == max_date_time
                    and not self.__showNoPlannedStartDate
                ):
                    continue

                if (
                    task.dueDateTime() == max_date_time
                    and not self.__showNoDueDate
                ):
                    continue

                if not self.__showUnplanned:
                    if (
                        task.plannedStartDateTime() == max_date_time
                        and task.dueDateTime() == max_date_time
                    ):
                        continue

            schedule = TaskSchedule(task)
            schedules.append(schedule)
            self.taskMap[task.id()] = schedule

            if task.id() == selection_id:
                self.__selection = [task]
                schedule.SetSelected(True)

        self.Add(schedules)
        patterns.later.soon(self, self.__safe_select_command)
        self.Scroll(x, y)

    def RefreshItems(self, *args):
        selection_id = None
        if self.__selection:
            selection_id = self.__selection[0].id()
        self.__selection = []

        for task in args:
            do_show = True

            if (
                task.plannedStartDateTime() == date.DateTime()
                and task.dueDateTime() == date.DateTime()
                and not self.__showUnplanned
            ):
                do_show = False

            if (
                task.plannedStartDateTime() == date.DateTime()
                and not self.__showNoPlannedStartDate
            ):
                do_show = False

            if (
                task.dueDateTime() == date.DateTime()
                and not self.__showNoDueDate
            ):
                do_show = False

            # Special case

            if (
                task.plannedStartDateTime() != date.DateTime()
                and task.completed()
            ):
                do_show = True

            if do_show:
                if task.id() in self.taskMap:
                    schedule = self.taskMap[task.id()]
                    schedule.update()
                else:
                    schedule = TaskSchedule(task)
                    self.taskMap[task.id()] = schedule
                    self.Add([schedule])

                if task.id() == selection_id:
                    self.__selection = [task]
                    schedule.SetSelected(True)
            else:
                if task.id() in self.taskMap:
                    self.Delete(self.taskMap[task.id()])
                    del self.taskMap[task.id()]
                    if (
                        self.__selection
                        and self.__selection[0].id() == task.id()
                    ):
                        self.__selection = []
                        patterns.later.soon(self, self.selectCommand)

    def GetItemCount(self):
        return len(self.GetSchedules())

    def on_before_show_tooltip(self, x, y):
        origin_x, origin_y = self.GetViewStart()
        unit_x, unit_y = self.GetScrollPixelsPerUnit()

        try:
            _, _, schedule = self._findSchedule(
                wx.Point(x + origin_x * unit_x, y + origin_y * unit_y)
            )
        except TypeError:
            return

        if schedule and isinstance(schedule, TaskSchedule):
            item = schedule.task

            tooltip_data = self.getItemTooltipData(item)
            do_show = any(data[1] for data in tooltip_data)
            if do_show:
                self.__tip.set_data(tooltip_data)
                return self.__tip
            else:
                return None

    def GetMainWindow(self):
        return self

    MainWindow = property(GetMainWindow)

    @property
    def has_selection(self):
        return len(self.__selection) > 0

    @property
    def has_single_selection(self):
        return len(self.__selection) == 1

    def curselection(self):
        return self.__selection


class Calendar(wx.Panel):
    def __init__(
        self,
        parent,
        taskList,
        on_select,
        on_edit,
        on_create,
        popup_menu,
        *args,
        **kwargs
    ):
        self.getItemTooltipData = parent.getItemTooltipData

        super().__init__(parent)

        self._headers = wx.Panel(self)
        self._content = _CalendarContent(
            self,
            taskList,
            on_select,
            on_edit,
            on_create,
            popup_menu,
            *args,
            **kwargs
        )

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(self._headers, 0, wx.EXPAND)
        sizer.Add(self._content, 1, wx.EXPAND)
        self.SetSizer(sizer)

        # Later, because SetDrawerClass is called this way
        patterns.later.soon(
            self._content, self._content.SetHeaderPanel, self._headers
        )

    def Draw(self, dc):
        self._content.Draw(dc)

    def SetShowNoStartDate(self, do_show):
        self._content.SetShowNoStartDate(do_show)

    def SetShowNoDueDate(self, do_show):
        self._content.SetShowNoDueDate(do_show)

    def SetShowUnplanned(self, do_show):
        self._content.SetShowUnplanned(do_show)

    def SetWeekStartMonday(self):
        self._content.SetWeekStart(wxSCHEDULER_WEEKSTART_MONDAY)

    def SetWeekStartSunday(self):
        self._content.SetWeekStart(wxSCHEDULER_WEEKSTART_SUNDAY)

    def RefreshAllItems(self, count):
        self._content.RefreshAllItems(count)

    def RefreshItems(self, *args):
        self._content.RefreshItems(*args)

    def refresh_now_line(self):
        """Redraw the "now" line, if shown (called every minute)."""
        if self._content.GetShowNow():
            self._content.Refresh()

    def GetItemCount(self):
        return self._content.GetItemCount()

    def curselection(self):
        return self._content.curselection()

    def select(self, tasks):
        if len(tasks) == 1:
            self._content.select_task(tasks[0])
        else:
            self._content.Select(None)

    def __getattr__(self, name):
        return getattr(self._content, name)


class TaskSchedule(wxSchedule):
    def __init__(self, task):
        super().__init__()

        self.clientdata = task
        self.update()

    def SetSelected(self, selected):
        self.Freeze()
        try:
            if selected:
                self.color = wx.SystemSettings.GetColour(
                    wx.SYS_COLOUR_HIGHLIGHT
                )
                # On MS Windows, the selection background is very dark. If
                # the foreground color is too dark, invert it.
                color = self.task.shown_fg_color() or (0, 0, 0)
                if len(color) == 3:
                    r, g, b = color
                else:
                    r, g, b, a = color
                if r + g + b < 128 * 3:
                    self.foreground = wx.Colour(255 - r, 255 - g, 255 - b)
            else:
                self.color = wx.Colour(
                    *(self.task.shown_bg_color() or (255, 255, 255))
                )
                self.foreground = wx.Colour(
                    *(self.task.shown_fg_color() or (0, 0, 0))
                )
        finally:
            self.Thaw()

    def SetStart(self, start):
        command.EditPlannedStartDateTimeCommand(
            items=[self.task], newValue=self.tcDateTime(start)
        ).do()

    def SetEnd(self, end):
        if self.task.completed():
            command.EditCompletionDateTimeCommand(
                items=[self.task], newValue=self.tcDateTime(end)
            ).do()
        else:
            command.EditDueDateTimeCommand(
                items=[self.task], newValue=self.tcDateTime(end)
            ).do()

    def Offset(self, ts):
        has_start = self.task.plannedStartDateTime() != date.DateTime()
        if has_start:
            start = self.GetStart()
            start.Add(ts)
            # A move takes the due date along at once, which the task's
            # duration mode then keeps (docs/DURATION_CALCULATIONS.md,
            # Stored Duration); a completed task's end is its completion
            command.EditPlannedStartDateTimeCommand(
                items=[self.task],
                newValue=self.tcDateTime(start),
                keep_delta=not self.task.completed(),
            ).do()
        if self.task.completed():
            end = self.GetEnd()
            end.Add(ts)
            command.EditCompletionDateTimeCommand(
                items=[self.task], newValue=self.tcDateTime(end)
            ).do()
        elif not has_start and self.task.dueDateTime() != date.DateTime():
            end = self.GetEnd()
            end.Add(ts)
            command.EditDueDateTimeCommand(
                items=[self.task], newValue=self.tcDateTime(end)
            ).do()

    @property
    def task(self):
        return self.clientdata

    def update(self):
        self.Freeze()
        try:
            self.description = self.task.subject()

            self.start = self.wxDateTime(
                self.task.plannedStartDateTime(),
                self.tupleFromDateTime(date.Now().startOfDay()),
            )
            end = (
                self.task.completionDateTime()
                if self.task.completed()
                else self.task.dueDateTime()
            )
            self.end = self.wxDateTime(
                end, self.tupleFromDateTime(date.Now().endOfDay())
            )

            if self.task.completed():
                self.done = True

            self.color = wx.Colour(
                *(self.task.shown_bg_color() or (255, 255, 255))
            )
            self.foreground = wx.Colour(
                *(self.task.shown_fg_color() or (0, 0, 0))
            )
            self.font = self.task.shown_font()

            # Empty until the master loop's first pass styles the task
            icon_id = self.task.shown_icon_id()
            self.icon_ids = [icon_id] if icon_id else []
            if self.task.attachments():
                self.icon_ids.append("nuvola_status_mail-attachment")
            if self.task.notes():
                self.icon_ids.append("nuvola_apps_knotes")

            if self.task.percentageComplete(recursive=True):
                # If 0, just let the default None value so the progress bar isn't drawn
                # at all
                self.complete = (
                    self.task.percentageComplete(recursive=True) / 100
                )
            else:
                self.complete = None
        finally:
            self.Thaw()

    @staticmethod
    def tupleFromDateTime(dateTime):
        return (
            dateTime.day,
            dateTime.month - 1,
            dateTime.year,
            dateTime.hour,
            dateTime.minute,
            dateTime.second,
        )

    @staticmethod
    def wxDateTime(dateTime, default):
        args = (
            default
            if dateTime == date.DateTime()
            else (
                dateTime.day,
                dateTime.month - 1,
                dateTime.year,
                dateTime.hour,
                dateTime.minute,
                dateTime.second,
            )
        )
        return wx.DateTime.FromDMY(*args)  # pylint: disable=W0142

    @staticmethod
    def tcDateTime(dateTime):
        return date.DateTime(
            dateTime.GetYear(),
            dateTime.GetMonth() + 1,
            dateTime.GetDay(),
            dateTime.GetHour(),
            dateTime.GetMinute(),
            dateTime.GetSecond(),
        )
