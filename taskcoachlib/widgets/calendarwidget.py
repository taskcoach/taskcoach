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
        task_list,
        on_select,
        on_edit,
        on_create,
        on_change_config,
        popup_menu,
        *args,
        **kwargs
    ):
        self.get_item_tooltip_data = parent.get_item_tooltip_data

        self.__on_drop_url_callback = kwargs.pop("on_drop_url", None)
        self.__on_drop_files_callback = kwargs.pop("on_drop_files", None)
        self.__on_drop_mail_callback = kwargs.pop("on_drop_mail", None)

        self.drop_target = draganddrop.DropTarget(
            self.on_drop_url, self.on_drop_files, self.on_drop_mail
        )

        super().__init__(parent, wx.ID_ANY, *args, **kwargs)

        self.SetDropTarget(self.drop_target)

        self.select_command = on_select
        self.edit_command = on_edit
        self.create_command = on_create
        self.change_config_cb = on_change_config
        self.popup_menu = popup_menu

        self.__tip = tooltip.SimpleToolTip(self)
        self.__selection = []

        self.__show_no_planned_start_date = False
        self.__show_no_due_date = False
        self.__show_unplanned = False

        self.SetShowWorkHour(False)
        self.SetResizable(True)

        self.task_list = task_list
        self.refresh_all_items(0)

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
            TaskSchedule.tc_date_time(date_time), minutes=includeMinutes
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
                        planned_start_date_time=datetime,
                        due_date_time=datetime.endOfDay(),
                    )

    def get_printout(self, settings):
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

    def set_show_no_start_date(self, do_show):
        self.__show_no_planned_start_date = do_show
        self.refresh_all_items(0)

    def set_show_no_due_date(self, do_show):
        self.__show_no_due_date = do_show
        self.refresh_all_items(0)

    def set_show_unplanned(self, do_show):
        self.__show_unplanned = do_show
        self.refresh_all_items(0)

    def on_change_config(self, event):
        self.change_config_cb()

    def Select(self, schedule=None):
        if self.__selection:
            self.task_map[self.__selection[0].id()].set_selected(False)

        if schedule is None:
            self.__selection = []
        else:
            self.__selection = [schedule.task]
            schedule.set_selected(True)

        patterns.later.soon(self, self.__safe_select_command)

    def __safe_select_command(self):
        """Safely call select_command, guarding against deleted C++
        objects."""
        try:
            if self:
                self.select_command()
        except RuntimeError:
            # wrapped C/C++ object has been deleted
            pass

    def select_task(self, task):
        if task.id() in self.task_map:
            self.Select(self.task_map[task.id()])

    def on_activation(self, event):
        self.SetFocus()
        self.Select(event.schedule)

    def on_popup(self, event):
        self.on_activation(event)
        patterns.later.soon(self, self.__safe_popup_menu)

    def __safe_popup_menu(self):
        """Safely show popup menu, guarding against deleted C++
        objects."""
        try:
            if self:
                self.PopupMenu(self.popup_menu)
        except RuntimeError:
            # wrapped C/C++ object has been deleted
            pass

    def on_edit(self, event):
        if event.schedule is None:
            if event.date is not None:
                self.create_command(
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
            self.edit_command(event.schedule.task)

    def refresh_all_items(self, count):
        x, y = self.GetViewStart()
        selection_id = None
        if self.__selection:
            selection_id = self.__selection[0].id()
        self.__selection = []

        self.DeleteAll()

        schedules = []
        self.task_map = {}
        max_date_time = date.DateTime()

        for task in self.task_list:
            if (
                task.planned_start_date_time() == max_date_time
                or not task.completed()
            ):
                if (
                    task.planned_start_date_time() == max_date_time
                    and not self.__show_no_planned_start_date
                ):
                    continue

                if (
                    task.due_date_time() == max_date_time
                    and not self.__show_no_due_date
                ):
                    continue

                if not self.__show_unplanned:
                    if (
                        task.planned_start_date_time() == max_date_time
                        and task.due_date_time() == max_date_time
                    ):
                        continue

            schedule = TaskSchedule(task)
            schedules.append(schedule)
            self.task_map[task.id()] = schedule

            if task.id() == selection_id:
                self.__selection = [task]
                schedule.set_selected(True)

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
                task.planned_start_date_time() == date.DateTime()
                and task.due_date_time() == date.DateTime()
                and not self.__show_unplanned
            ):
                do_show = False

            if (
                task.planned_start_date_time() == date.DateTime()
                and not self.__show_no_planned_start_date
            ):
                do_show = False

            if (
                task.due_date_time() == date.DateTime()
                and not self.__show_no_due_date
            ):
                do_show = False

            # Special case

            if (
                task.planned_start_date_time() != date.DateTime()
                and task.completed()
            ):
                do_show = True

            if do_show:
                if task.id() in self.task_map:
                    schedule = self.task_map[task.id()]
                    schedule.update()
                else:
                    schedule = TaskSchedule(task)
                    self.task_map[task.id()] = schedule
                    self.Add([schedule])

                if task.id() == selection_id:
                    self.__selection = [task]
                    schedule.set_selected(True)
            else:
                if task.id() in self.task_map:
                    self.Delete(self.task_map[task.id()])
                    del self.task_map[task.id()]
                    if (
                        self.__selection
                        and self.__selection[0].id() == task.id()
                    ):
                        self.__selection = []
                        patterns.later.soon(self, self.select_command)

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

            tooltip_data = self.get_item_tooltip_data(item)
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
        task_list,
        on_select,
        on_edit,
        on_create,
        popup_menu,
        *args,
        **kwargs
    ):
        self.get_item_tooltip_data = parent.get_item_tooltip_data

        super().__init__(parent)

        self._headers = wx.Panel(self)
        self._content = _CalendarContent(
            self,
            task_list,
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

    def set_show_no_start_date(self, do_show):
        self._content.set_show_no_start_date(do_show)

    def set_show_no_due_date(self, do_show):
        self._content.set_show_no_due_date(do_show)

    def set_show_unplanned(self, do_show):
        self._content.set_show_unplanned(do_show)

    def set_week_start_monday(self):
        self._content.SetWeekStart(wxSCHEDULER_WEEKSTART_MONDAY)

    def set_week_start_sunday(self):
        self._content.SetWeekStart(wxSCHEDULER_WEEKSTART_SUNDAY)

    def refresh_all_items(self, count):
        self._content.refresh_all_items(count)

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

    def set_selected(self, selected):
        self.Freeze()
        try:
            if selected:
                self.color = wx.SystemSettings.GetColour(
                    wx.SYS_COLOUR_HIGHLIGHT
                )
                # On MS Windows, the selection background is very dark.
                # If the foreground color is too dark, invert it.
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
            items=[self.task], new_value=self.tc_date_time(start)
        ).do()

    def SetEnd(self, end):
        if self.task.completed():
            command.EditCompletionDateTimeCommand(
                items=[self.task], new_value=self.tc_date_time(end)
            ).do()
        else:
            command.EditDueDateTimeCommand(
                items=[self.task], new_value=self.tc_date_time(end)
            ).do()

    def Offset(self, ts):
        has_start = self.task.planned_start_date_time() != date.DateTime()
        if has_start:
            start = self.GetStart()
            start.Add(ts)
            # A move takes the due date along at once, which the task's
            # duration mode then keeps (docs/DURATION_CALCULATIONS.md,
            # Stored Duration); a completed task's end is its completion
            command.EditPlannedStartDateTimeCommand(
                items=[self.task],
                new_value=self.tc_date_time(start),
                keep_delta=not self.task.completed(),
            ).do()
        if self.task.completed():
            end = self.GetEnd()
            end.Add(ts)
            command.EditCompletionDateTimeCommand(
                items=[self.task], new_value=self.tc_date_time(end)
            ).do()
        elif not has_start and self.task.due_date_time() != date.DateTime():
            end = self.GetEnd()
            end.Add(ts)
            command.EditDueDateTimeCommand(
                items=[self.task], new_value=self.tc_date_time(end)
            ).do()

    @property
    def task(self):
        return self.clientdata

    def update(self):
        self.Freeze()
        try:
            self.description = self.task.subject()

            self.start = self.wx_date_time(
                self.task.planned_start_date_time(),
                self.tuple_from_date_time(date.Now().startOfDay()),
            )
            end = (
                self.task.completion_date_time()
                if self.task.completed()
                else self.task.due_date_time()
            )
            self.end = self.wx_date_time(
                end, self.tuple_from_date_time(date.Now().endOfDay())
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

            if self.task.percentage_complete(recursive=True):
                # If 0, just let the default None value so the progress
                # bar isn't drawn at all
                self.complete = (
                    self.task.percentage_complete(recursive=True) / 100
                )
            else:
                self.complete = None
        finally:
            self.Thaw()

    @staticmethod
    def tuple_from_date_time(date_time):
        return (
            date_time.day,
            date_time.month - 1,
            date_time.year,
            date_time.hour,
            date_time.minute,
            date_time.second,
        )

    @staticmethod
    def wx_date_time(date_time, default):
        args = (
            default
            if date_time == date.DateTime()
            else (
                date_time.day,
                date_time.month - 1,
                date_time.year,
                date_time.hour,
                date_time.minute,
                date_time.second,
            )
        )
        return wx.DateTime.FromDMY(*args)

    @staticmethod
    def tc_date_time(date_time):
        return date.DateTime(
            date_time.GetYear(),
            date_time.GetMonth() + 1,
            date_time.GetDay(),
            date_time.GetHour(),
            date_time.GetMinute(),
            date_time.GetSecond(),
        )
