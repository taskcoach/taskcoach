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
import wx, datetime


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
        self.__taskList = tasks
        self.__onSelect = on_select
        self.__onEdit = on_edit
        self.__onCreate = on_create
        self.__popupMenu = popup_menu
        self.__calFormat = self.CAL_WEEKLY
        self.__hdrFormat = self.HDR_DATE
        self.__drawNow = True
        self.__adapter = parent
        self.getItemTooltipData = parent.getItemTooltipData
        super().__init__(parent, **kwargs)
        self.SetCalendarFormat(
            self.__calFormat
        )  # This calls _invalidate() so no need to call SetHeaderFormat

        self.__tip = tooltip.SimpleToolTip(self)
        self.__dropTarget = draganddrop.DropTarget(
            self.on_drop_url, self.on_drop_files, self.on_drop_mail
        )
        self.SetDropTarget(self.__dropTarget)

        self.Bind(EVT_EVENT_SELECTION_CHANGED, self._on_selection_changed)
        self.Bind(EVT_EVENT_DATES_CHANGED, self._on_dates_changed)
        self.Bind(wx.EVT_LEFT_DCLICK, self._on_left_dclick)
        self.Bind(wx.EVT_RIGHT_UP, self._on_right_up)

    def _on_selection_changed(self, event):
        self.__onSelect()

    def _on_dates_changed(self, event):
        if event.start is None or event.end is None:
            return
        task = event.event
        start = date.DateTime.fromDateTime(event.start)
        end = date.DateTime.fromDateTime(event.end)

        # One end, or both at once: each follows the task's duration
        # mode (docs/DURATION_CALCULATIONS.md, Stored Duration)
        if task.plannedStartDateTime() != start:
            other = {} if task.dueDateTime() == end else {"other_value": end}
            command.EditPlannedStartDateTimeCommand(
                items=[task], newValue=start, **other
            ).do()
        elif task.dueDateTime() != end:
            command.EditDueDateTimeCommand(items=[task], newValue=end).do()

    def _on_left_dclick(self, event):
        hit = self.HitTest(event.GetX(), event.GetY())
        if hit.event is None:
            self.__onCreate(date.DateTime.fromDateTime(hit.dateTime))
        else:
            self.__onEdit(hit.event)

    def _on_right_up(self, event):
        self.PopupMenu(self.__popupMenu)

    def on_before_show_tooltip(self, x, y):
        hit = self.HitTest(x, y)
        if hit is None or hit.event is None:
            return None

        tooltip_data = self.getItemTooltipData(hit.event)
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

    def RefreshAllItems(self, count):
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
        for task in self.__taskList:
            items.append(task)
            items.extend(task.children(recursive=True))
        self.select(items)

    # Configuration

    def SetCalendarFormat(self, fmt):
        self.__calFormat = fmt
        if self.__calFormat == self.CAL_WORKWEEKLY:
            self._start = date.Now().startOfWorkWeek()
            self._end = date.Now().endOfWorkWeek()
        elif self.__calFormat == self.CAL_WEEKLY:
            self._start = date.Now().startOfWeek()
            self._end = date.Now().endOfWeek()
        elif self.__calFormat == self.CAL_MONTHLY:
            self._start = date.Now().startOfMonth()
            self._end = date.Now().endOfMonth()
        self._invalidate()
        self.Refresh()

    def CalendarFormat(self):
        return self.__calFormat

    def SetHeaderFormat(self, fmt):
        self.__hdrFormat = fmt
        self._invalidate()
        self.Refresh()

    def SetDrawNow(self, draw_now):
        self.__drawNow = draw_now
        self.Refresh()

    def refresh_now_line(self):
        """Redraw the "now" line, if shown (called every minute)."""
        if self.__drawNow:
            self.Refresh()

    def SetTodayColor(self, xxx_todo_changeme):
        r, g, b = xxx_todo_changeme
        super().SetTodayColor(wx.Colour(r, g, b))

    def TodayColor(self):
        color = super().TodayColor()
        return color.Red(), color.Green(), color.Blue()

    # Navigation

    def Next(self):
        start, end = self.ViewSpan()
        if self.__calFormat in [self.CAL_WEEKLY, self.CAL_WORKWEEKLY]:
            ts = datetime.timedelta(days=7)
            start += ts
            end += ts
        elif self.__calFormat == self.CAL_MONTHLY:
            start = date.DateTime.fromDateTime(
                start.endOfMonth()
            ).startOfDay() + date.TimeDelta(days=1)
            end = start.endOfMonth()
        self.SetViewSpan(start, end)

    def Prev(self):
        start, end = self.ViewSpan()
        if self.__calFormat in [self.CAL_WEEKLY, self.CAL_WORKWEEKLY]:
            ts = datetime.timedelta(days=7)
            start -= ts
            end -= ts
        elif self.__calFormat == self.CAL_MONTHLY:
            start = (
                date.DateTime.fromDateTime(start) - date.TimeDelta(days=1)
            ).startOfMonth()
            end = start.endOfMonth()
        self.SetViewSpan(start, end)

    def Today(self):
        now = date.Now()
        if self.__calFormat == self.CAL_WEEKLY:
            start = now.startOfWeek()
            end = now.endOfWeek()
        elif self.__calFormat == self.CAL_WORKWEEKLY:
            start = now.startOfWorkWeek()
            end = now.endOfWorkWeek()
        else:
            start = now.startOfMonth()
            end = now.endOfMonth()
        self.SetViewSpan(start, end)

    # Overriden

    def FormatDateTime(self, dateTime):
        dateTime = date.DateTime.fromDateTime(dateTime)
        components = []
        if self.__hdrFormat & self.HDR_WEEKNUMBER:
            components.append(render.weekNumber(dateTime))
        if self.__hdrFormat & self.HDR_DATE:
            components.append(render.date(dateTime, human_readable=True))
        return " - ".join(components)

    def _draw_now(self, gc, h):
        if self.__drawNow:
            super()._draw_now(gc, h)

    def GetRootEvents(self):
        return self.__adapter.get_root_items()

    def child_events(self, task):
        return self.__adapter.children(task)

    def GetStart(self, task):
        dt = task.plannedStartDateTime()
        return None if dt == date.DateTime() else dt

    def GetEnd(self, task):
        dt = task.dueDateTime()
        return None if dt == date.DateTime() else dt

    def GetText(self, task):
        return self.__adapter.getItemText(task)

    def GetBackgroundColor(self, task):
        color = task.shown_bg_color()
        return wx.Colour(*color) if color else wx.WHITE

    def GetForegroundColor(self, task):
        color = task.shown_fg_color()
        return wx.Colour(*color) if color else wx.BLACK

    def GetProgress(self, task):
        p = task.percentageComplete(recursive=True)
        if p:
            return p / 100
        return None

    def GetIcons(self, task):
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

    def GetFont(self, task):
        return task.shown_font() or wx.NORMAL_FONT

    def on_drop_url(self, x, y, url):
        self.__Drop(x, y, url, self.__on_drop_url_callback)

    def on_drop_files(self, x, y, filenames):
        self.__Drop(x, y, filenames, self.__on_drop_files_callback)

    def on_drop_mail(self, x, y, mails):
        self.__Drop(x, y, mails, self.__on_drop_mail_callback)

    def __Drop(self, x, y, objects, callback):
        if callback is not None:
            hit = self.HitTest(x, y)
            if hit.event is not None:
                callback(hit.event, objects)
            else:
                callback(
                    None,
                    objects,
                    plannedStartDateTime=date.DateTime.fromDateTime(
                        hit.dateTime
                    ).startOfDay(),
                    dueDateTime=date.DateTime.fromDateTime(
                        hit.dateTime
                    ).endOfDay(),
                )

    def GetPrintout(self, settings):
        return CalendarPrintout(self, settings, _("Tasks"))
