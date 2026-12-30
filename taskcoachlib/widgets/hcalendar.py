"""
Task Coach - Your friendly task manager
Copyright (C) 2014 Task Coach developers <developers@taskcoach.org>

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

from .wxevents import (
    CalendarCanvas,
    CalendarPrintout,
    EVT_EVENT_SELECTION_CHANGED,
    EVT_EVENT_DATES_CHANGED,
)
from taskcoachlib.domain import date
from taskcoachlib.gui.icons.icon_library import icon_catalog, LIST_ICON_SIZE
from taskcoachlib.widgets import draganddrop
from taskcoachlib import command, render
from . import tooltip
import wx
import datetime


class HierarchicalCalendar(tooltip.ToolTipMixin, CalendarCanvas):
    # Header formats (bitmask)
    HDR_WEEKNUMBER = 1
    HDR_DATE = 2

    # Calendar formats
    CAL_WEEKLY = 0
    CAL_WORKWEEKLY = 1
    CAL_MONTHLY = 2

    def __init__(
        self,
        parent,
        tasks,
        on_select,
        on_edit,
        on_create,
        popup_menu,
        **kwargs
    ):
        self.__on_drop_url_callback = kwargs.pop("on_drop_url", None)
        self.__on_drop_files_callback = kwargs.pop("on_drop_files", None)
        self.__on_drop_mail_callback = kwargs.pop("on_drop_mail", None)
        self.__task_list = tasks
        self.__on_select = on_select
        self.__on_edit = on_edit
        self.__on_create = on_create
        self.__popup_menu = popup_menu
        self.__cal_format = self.CAL_WEEKLY
        self.__hdr_format = self.HDR_DATE
        self.__draw_now = True
        self.__adapter = parent
        self.get_item_tooltip_data = parent.get_item_tooltip_data
        super().__init__(parent, **kwargs)
        self.set_calendar_format(
            self.__cal_format
        )  # This calls _invalidate() so no need to call set_header_format

        self.__tip = tooltip.SimpleToolTip(self)
        self.__drop_target = draganddrop.DropTarget(
            self.on_drop_url, self.on_drop_files, self.on_drop_mail
        )
        self.SetDropTarget(self.__drop_target)

        self.Bind(EVT_EVENT_SELECTION_CHANGED, self._on_selection_changed)
        self.Bind(EVT_EVENT_DATES_CHANGED, self._on_dates_changed)
        self.Bind(wx.EVT_LEFT_DCLICK, self._on_left_dclick)
        self.Bind(wx.EVT_RIGHT_UP, self._on_right_up)

    def _on_selection_changed(self, event):
        self.__on_select()

    def _on_dates_changed(self, event):
        if event.start is None or event.end is None:
            return
        task = event.event
        start = date.DateTime.fromDateTime(event.start)
        end = date.DateTime.fromDateTime(event.end)

        # One end, or both at once: each follows the task's duration
        # mode (docs/DURATION_CALCULATIONS.md, Stored Duration)
        if task.planned_start_date_time() != start:
            other = {} if task.due_date_time() == end else {"other_value": end}
            command.EditPlannedStartDateTimeCommand(
                items=[task], new_value=start, **other
            ).do()
        elif task.due_date_time() != end:
            command.EditDueDateTimeCommand(items=[task], new_value=end).do()

    def _on_left_dclick(self, event):
        hit = self.HitTest(event.GetX(), event.GetY())
        if hit.event is None:
            self.__on_create(date.DateTime.fromDateTime(hit.date_time))
        else:
            self.__on_edit(hit.event)

    def _on_right_up(self, event):
        self.PopupMenu(self.__popup_menu)

    def on_before_show_tooltip(self, x, y):
        hit = self.HitTest(x, y)
        if hit is None or hit.event is None:
            return None

        tooltip_data = self.get_item_tooltip_data(hit.event)
        do_show = any(data[1] for data in tooltip_data)
        if do_show:
            self.__tip.set_data(tooltip_data)
            return self.__tip
        else:
            return None

    def GetMainWindow(self):
        return self

    def GetItemCount(self):
        return len(self._coords)

    def refresh_all_items(self, count):
        self._invalidate()
        self.Refresh()

    def RefreshItems(self, *items):
        self.Refresh()

    @property
    def has_selection(self):
        return bool(self.Selection())

    @property
    def has_single_selection(self):
        return len(list(self.Selection())) == 1

    def curselection(self):
        return list(self.Selection())

    def clear_selection(self):
        self.Select([])

    def select(self, items):
        self.Select(items)

    def select_all(self):
        items = list()
        for task in self.__task_list:
            items.append(task)
            items.extend(task.children(recursive=True))
        self.select(items)

    # Configuration

    def set_calendar_format(self, fmt):
        self.__cal_format = fmt
        if self.__cal_format == self.CAL_WORKWEEKLY:
            self._start = date.Now().startOfWorkWeek()
            self._end = date.Now().endOfWorkWeek()
        elif self.__cal_format == self.CAL_WEEKLY:
            self._start = date.Now().startOfWeek()
            self._end = date.Now().endOfWeek()
        elif self.__cal_format == self.CAL_MONTHLY:
            self._start = date.Now().startOfMonth()
            self._end = date.Now().endOfMonth()
        self._invalidate()
        self.Refresh()

    def calendar_format(self):
        return self.__cal_format

    def set_header_format(self, fmt):
        self.__hdr_format = fmt
        self._invalidate()
        self.Refresh()

    def set_draw_now(self, draw_now):
        self.__draw_now = draw_now
        self.Refresh()

    def refresh_now_line(self):
        """Redraw the "now" line, if shown (called every minute)."""
        if self.__draw_now:
            self.Refresh()

    def set_today_color(self, color):
        r, g, b = color
        super().set_today_color(wx.Colour(r, g, b))

    def today_color(self):
        color = super().today_color()
        return color.Red(), color.Green(), color.Blue()

    # Navigation

    def next(self):
        start, end = self.view_span()
        if self.__cal_format in [self.CAL_WEEKLY, self.CAL_WORKWEEKLY]:
            ts = datetime.timedelta(days=7)
            start += ts
            end += ts
        elif self.__cal_format == self.CAL_MONTHLY:
            start = date.DateTime.fromDateTime(
                start.endOfMonth()
            ).startOfDay() + date.TimeDelta(days=1)
            end = start.endOfMonth()
        self.set_view_span(start, end)

    def prev(self):
        start, end = self.view_span()
        if self.__cal_format in [self.CAL_WEEKLY, self.CAL_WORKWEEKLY]:
            ts = datetime.timedelta(days=7)
            start -= ts
            end -= ts
        elif self.__cal_format == self.CAL_MONTHLY:
            start = (
                date.DateTime.fromDateTime(start) - date.TimeDelta(days=1)
            ).startOfMonth()
            end = start.endOfMonth()
        self.set_view_span(start, end)

    def today(self):
        now = date.Now()
        if self.__cal_format == self.CAL_WEEKLY:
            start = now.startOfWeek()
            end = now.endOfWeek()
        elif self.__cal_format == self.CAL_WORKWEEKLY:
            start = now.startOfWorkWeek()
            end = now.endOfWorkWeek()
        else:
            start = now.startOfMonth()
            end = now.endOfMonth()
        self.set_view_span(start, end)

    # Overriden

    def format_date_time(self, date_time):
        date_time = date.DateTime.fromDateTime(date_time)
        components = []
        if self.__hdr_format & self.HDR_WEEKNUMBER:
            components.append(render.week_number(date_time))
        if self.__hdr_format & self.HDR_DATE:
            components.append(render.date(date_time, human_readable=True))
        return " - ".join(components)

    def _draw_now(self, gc, h):
        if self.__draw_now:
            super()._draw_now(gc, h)

    def get_root_events(self):
        return self.__adapter.get_root_items()

    def child_events(self, task):
        return self.__adapter.children(task)

    def get_start(self, task):
        dt = task.planned_start_date_time()
        return None if dt == date.DateTime() else dt

    def get_end(self, task):
        dt = task.due_date_time()
        return None if dt == date.DateTime() else dt

    def get_text(self, task):
        return self.__adapter.get_item_text(task)

    def get_background_color(self, task):
        color = task.shown_bg_color()
        return wx.Colour(*color) if color else wx.WHITE

    def get_foreground_color(self, task):
        color = task.shown_fg_color()
        return wx.Colour(*color) if color else wx.BLACK

    def get_progress(self, task):
        p = task.percentage_complete(recursive=True)
        if p:
            return p / 100
        return None

    def get_icons(self, task):
        # Empty until the master loop's first pass styles the task
        icon_id = task.shown_icon_id()
        icon_ids = [icon_id] if icon_id else []
        if task.attachments():
            icon_ids.append("nuvola_status_mail-attachment")
        if task.notes():
            icon_ids.append("nuvola_apps_knotes")
        return [
            icon_catalog.get_wx_icon(icon_id, LIST_ICON_SIZE)
            for icon_id in icon_ids
        ]

    def get_font(self, task):
        return task.shown_font() or wx.NORMAL_FONT

    def on_drop_url(self, x, y, url):
        self.__drop(x, y, url, self.__on_drop_url_callback)

    def on_drop_files(self, x, y, filenames):
        self.__drop(x, y, filenames, self.__on_drop_files_callback)

    def on_drop_mail(self, x, y, mails):
        self.__drop(x, y, mails, self.__on_drop_mail_callback)

    def __drop(self, x, y, objects, callback):
        if callback is not None:
            hit = self.HitTest(x, y)
            if hit.event is not None:
                callback(hit.event, objects)
            else:
                callback(
                    None,
                    objects,
                    planned_start_date_time=date.DateTime.fromDateTime(
                        hit.date_time
                    ).startOfDay(),
                    due_date_time=date.DateTime.fromDateTime(
                        hit.date_time
                    ).endOfDay(),
                )

    def get_printout(self, settings):
        return CalendarPrintout(self, settings, _("Tasks"))
