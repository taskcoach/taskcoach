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

import wx
import datetime
import math

wxEVT_EVENT_SELECTION_CHANGED = wx.NewEventType()
EVT_EVENT_SELECTION_CHANGED = wx.PyEventBinder(wxEVT_EVENT_SELECTION_CHANGED)

wxEVT_EVENT_DATES_CHANGED = wx.NewEventType()
EVT_EVENT_DATES_CHANGED = wx.PyEventBinder(wxEVT_EVENT_DATES_CHANGED)


class _HitResult:
    HIT_START = 0
    HIT_IN = 1
    HIT_END = 2

    def __init__(self, x, y, event, date_time):
        self.x, self.y = x, y
        self.event = event
        self.date_time = date_time
        self.position = self.HIT_IN


class _Watermark:
    def __init__(self):
        self.__values = []

    def height(self, start, end):
        r = 0
        for ints, inte, h in self.__values:
            if not (end < ints or start >= inte):
                r = max(r, h)
        return r

    def total_height(self):
        return (
            max([h for ints, inte, h in self.__values]) if self.__values else 0
        )

    def add(self, start, end, h):
        self.__values.append((start, end, h))


def shorten_text(gc, text, max_w):
    short_text = text
    idx = len(text) // 2
    while True:
        w, h = gc.GetTextExtent(short_text)
        if w <= max_w:
            return short_text
        idx -= 1
        if idx == 0:
            return "\u2026"
        short_text = text[:idx] + "\u2026" + text[-idx:]


class CalendarCanvas(wx.Panel):
    _grad_val = 0.2

    MS_IDLE = 0
    MS_HOVER_LEFT = 1
    MS_HOVER_RIGHT = 2
    MS_DRAG_LEFT = 3
    MS_DRAG_RIGHT = 4
    MS_DRAG_START = 5
    MS_DRAGGING = 6

    def __init__(self, parent, start=None, end=None):
        self._start = start or datetime.datetime.combine(
            datetime.datetime.now().date(), datetime.time(0, 0, 0)
        )
        self._end = end or self._start + datetime.timedelta(days=7)
        super().__init__(parent, wx.ID_ANY, style=wx.FULL_REPAINT_ON_RESIZE)

        # Event => (startIdx, endIdx, startIdxRecursive,
        # endIdxRecursive, yMin, yMax)
        self._coords = dict()
        self._max_index = 0
        self._min_size = (0, 0)

        # Drawing attributes
        self._precision = 1  # Minutes
        self._grid_size = 15  # Minutes
        self._event_height = 32
        self._event_width_min = 0.1
        self._event_width = 0.1
        self._margin = 5
        self._margin_top = 22
        self._outline_color_dark = wx.Colour(180, 180, 180)
        self._outline_color_light = wx.Colour(210, 210, 210)
        self._header_spans = []
        self._day_spans = []
        self._selection = set()
        self._mouse_state = self.MS_IDLE
        self._mouse_origin = None
        self._mouse_drag_pos = None
        self._today_color = wx.Colour(0, 0, 128)

        self._h_scroll = wx.ScrollBar(self, wx.ID_ANY, style=wx.SB_HORIZONTAL)
        self._v_scroll = wx.ScrollBar(self, wx.ID_ANY, style=wx.SB_VERTICAL)

        self._h_scroll.Hide()
        self._v_scroll.Hide()

        self._h_scroll.Bind(wx.EVT_SCROLL, self._on_scroll)
        self._v_scroll.Bind(wx.EVT_SCROLL, self._on_scroll)
        self.Bind(wx.EVT_PAINT, self._on_paint)
        self.Bind(wx.EVT_SIZE, self._on_resize)
        self.Bind(wx.EVT_LEFT_DOWN, self._on_left_down)
        self.Bind(wx.EVT_LEFT_UP, self._on_left_up)
        self.Bind(wx.EVT_RIGHT_DOWN, self._on_right_down)
        self.Bind(wx.EVT_MOTION, self._on_motion)
        self.Bind(wx.EVT_MOUSE_CAPTURE_LOST, self._on_capture_lost)
        self._invalidate()

    # Methods to override

    def is_worked(self, date):
        return not date.isoweekday() in [6, 7]

    def format_date_time(self, date_time):
        return date_time.strftime("%A")

    def get_root_events(self):
        return list()

    def get_start(self, event):
        raise NotImplementedError

    def get_end(self, event):
        raise NotImplementedError

    def get_text(self, event):
        raise NotImplementedError

    def child_events(self, event):
        # Not GetChildren: that is wx's, the window's own children,
        # and code walking a window's children calls it with no event
        raise NotImplementedError

    def get_background_color(self, event):
        raise NotImplementedError

    def get_foreground_color(self, event):
        raise NotImplementedError

    def get_progress(self, event):
        raise NotImplementedError

    def get_icons(self, event):
        raise NotImplementedError

    def get_font(self, event):
        raise NotImplementedError

    # Get/Set

    def today_color(self):
        return self._today_color

    def set_today_color(self, color):
        self._today_color = color
        self.Refresh()

    def view_span(self):
        return (self._start, self._end)

    def set_view_span(self, start, end):
        self._start = start
        self._end = end
        self._invalidate()
        self.Refresh()

    def Selection(self):
        return self._selection

    def Select(self, events):
        self._selection = set(events) & set(self._coords.keys())
        e = wx.PyCommandEvent(wxEVT_EVENT_SELECTION_CHANGED)
        e.selection = set(self._selection)
        e.SetEventObject(self)
        self.ProcessEvent(e)
        self.Refresh()

    def HitTest(self, x, y):
        w, h = self.GetClientSize()

        if y <= self._margin_top:
            return None
        if self._h_scroll.IsShown():
            h -= self._h_scroll.GetClientSize()[1]
            if y >= h:
                return None
        if self._v_scroll.IsShown():
            w -= self._v_scroll.GetClientSize()[0]
            if x >= w:
                return None

        if self._h_scroll.IsShown():
            x += self._h_scroll.GetThumbPosition()
        if self._v_scroll.IsShown():
            y += self._v_scroll.GetThumbPosition()

        x_index = int(x / self._event_width)
        y_index = int(
            (y - self._margin_top) / (self._event_height + self._margin)
        )
        date_time = self._start + datetime.timedelta(
            minutes=self._precision * x_index
        )

        for event, (
            start_index,
            end_index,
            start_index_recursive,
            end_index_recursive,
            y_min,
            y_max,
        ) in self._coords.items():
            if (
                x_index >= start_index_recursive
                and x_index < end_index_recursive
                and y_index >= y_min
                and y_index < y_max
            ):
                # May be a child
                children = []
                self._flatten(event, children)
                for candidate in reversed(children):
                    if candidate in self._coords:
                        si, ei, sir, eir, ymin, ymax = self._coords[candidate]
                        if (
                            si is not None
                            and abs(x - si * self._event_width) <= self._margin
                            and y_index >= ymin
                            and y_index < ymax
                        ):
                            result = _HitResult(x, y, candidate, date_time)
                            result.position = result.HIT_START
                            return result
                        if (
                            ei is not None
                            and abs(x - ei * self._event_width) <= self._margin
                            and y_index >= ymin
                            and y_index < ymax
                        ):
                            result = _HitResult(x, y, candidate, date_time)
                            result.position = result.HIT_END
                            return result
                        if (
                            x_index >= sir
                            and x_index < eir
                            and y_index >= ymin
                            and y_index < ymax
                        ):
                            result = _HitResult(x, y, candidate, date_time)
                            result.position = result.HIT_IN
                            return result
                # Since the list contains at least 'event'...
                assert 0

        # We didn't hit any event.
        result = _HitResult(x, y, None, date_time)
        return result

    def _flatten(self, event, result):
        result.append(event)
        for child in self.child_events(event):
            self._flatten(child, result)

    def _draw_event(self, gc, event):
        if event in self._coords:
            (
                start_index,
                end_index,
                start_index_recursive,
                end_index_recursive,
                y_min,
                y_max,
            ) = self._coords[event]
            if self.child_events(event):
                self._draw_parent(
                    gc,
                    start_index,
                    end_index,
                    start_index_recursive,
                    end_index_recursive,
                    y_min,
                    y_max,
                    event,
                    self._event_width,
                )
            else:
                self._draw_leaf(
                    gc,
                    start_index,
                    end_index,
                    y_min,
                    y_max,
                    event,
                    self._event_width,
                )
        for child in self.child_events(event):
            self._draw_event(gc, child)

    def _on_paint(self, event):
        dc = wx.PaintDC(self)
        w, h = self.GetClientSize()
        vw = max(w, self._min_size[0])
        vh = max(h, self._min_size[1])
        dx = dy = 0
        if self._h_scroll.IsShown():
            vh -= self._h_scroll.GetClientSize()[1]
            dx = self._h_scroll.GetThumbPosition()
        if self._v_scroll.IsShown():
            vw -= self._v_scroll.GetClientSize()[0]
            dy = self._v_scroll.GetThumbPosition()
        if vw <= 0 or vh <= 0:
            return  # No room, as when laid out in a crowded column

        bmp = wx.Bitmap(vw, vh)
        mem_dc = wx.MemoryDC()
        mem_dc.SelectObject(bmp)
        try:
            mem_dc.SetBackground(wx.WHITE_BRUSH)
            mem_dc.Clear()
            gc = wx.GraphicsContext.Create(mem_dc)
            self._draw(gc, vw, vh, dx, dy)
            dc.Blit(0, 0, vw, vh, mem_dc, 0, 0)
        finally:
            mem_dc.SelectObject(wx.NullBitmap)

    def _draw(self, gc, vw, vh, dx, dy):
        gc.PushState()
        try:
            gc.Translate(-dx, 0.0)
            self._draw_header(gc, vw, vh)
        finally:
            gc.PopState()

        gc.PushState()
        try:
            gc.Translate(-dx, -dy)
            gc.Clip(0, self._margin_top + dy, vw, vh)
            for event in self.get_root_events():
                self._draw_event(gc, event)
            self._draw_now(gc, vh + dy)
            self._draw_drag_image(gc)
        finally:
            gc.PopState()

    def _draw_header(self, gc, w, h):
        gc.SetPen(wx.Pen(self._outline_color_dark))
        for start_index, end_index in self._day_spans:
            date = (
                self._start
                + datetime.timedelta(minutes=self._precision * start_index)
            ).date()
            x0 = start_index * self._event_width
            x1 = end_index * self._event_width
            if date == datetime.datetime.now().date():
                gc.SetBrush(
                    self._gradient(
                        gc, self._today_color, x0, self._margin_top, x1 - x0, h
                    )
                )
            elif self.is_worked(date):
                gc.SetBrush(wx.WHITE_BRUSH)
            else:
                gc.SetBrush(
                    self._gradient(
                        gc,
                        self._outline_color_dark,
                        x0,
                        self._margin_top,
                        x1 - x0,
                        h,
                    )
                )
            gc.DrawRectangle(x0, self._margin_top, x1 - x0, h)

        gc.SetFont(wx.NORMAL_FONT, wx.BLACK)
        gc.SetPen(wx.Pen(self._outline_color_dark))
        for start_index, end_index in self._header_spans:
            x0 = start_index * self._event_width
            x1 = end_index * self._event_width
            gc.SetBrush(
                self._gradient(
                    gc,
                    self._outline_color_light,
                    x0,
                    0,
                    x1 - x0,
                    self._margin_top - 2,
                )
            )
            gc.DrawRectangle(x0, 0, x1 - x0, self._margin_top - 2)
            text = shorten_text(
                gc,
                self.format_date_time(
                    self._start
                    + datetime.timedelta(minutes=self._precision * start_index)
                ),
                x1 - x0,
            )
            tw, th = gc.GetTextExtent(text)
            gc.DrawText(
                text,
                x0 + (x1 - x0 - tw) // 2,
                (self._margin_top - 2 - th) // 2,
            )

    def _draw_now(self, gc, h):
        now = datetime.datetime.now()
        x = int(
            (now - self._start).total_seconds()
            / 60.0
            / self._precision
            * self._event_width
            - 0.5
        )

        gc.SetPen(wx.Pen(wx.Colour(0, 128, 0)))
        gc.SetBrush(wx.Brush(wx.Colour(0, 128, 0)))

        path = gc.CreatePath()
        path.MoveToPoint(x - 4, self._margin_top)
        path.AddLineToPoint(x + 4, self._margin_top)
        path.AddLineToPoint(x, self._margin_top + 4)
        path.AddLineToPoint(x, h + self._margin_top)
        path.AddLineToPoint(x, self._margin_top + 4)
        path.CloseSubpath()
        gc.DrawPath(path)

    def _draw_drag_image(self, gc):
        if self._mouse_drag_pos is not None:
            if self._mouse_state in [self.MS_DRAG_LEFT, self.MS_DRAG_RIGHT]:
                d1 = self._mouse_drag_pos
                d2 = (
                    self.get_end(self._mouse_origin.event)
                    if self._mouse_state == self.MS_DRAG_LEFT
                    else self.get_start(self._mouse_origin.event)
                )
                d1, d2 = min(d1, d2), max(d1, d2)

                x0 = (
                    int(
                        (d1 - self._start).total_seconds()
                        / 60
                        / self._precision
                    )
                    * self._event_width
                )
                x1 = (
                    int(
                        (d2 - self._start).total_seconds()
                        / 60
                        / self._precision
                    )
                    * self._event_width
                )
                y0 = (
                    self._coords[self._mouse_origin.event][4]
                    * (self._event_height + self._margin)
                    + self._margin_top
                )
                y1 = (
                    self._coords[self._mouse_origin.event][5]
                    * (self._event_height + self._margin)
                    + self._margin_top
                    - self._margin
                )

                gc.SetBrush(wx.Brush(wx.Colour(0, 0, 128, 128)))
                gc.DrawRoundedRectangle(x0, y0, x1 - x0, y1 - y0, 5.0)

                gc.SetFont(wx.NORMAL_FONT, wx.RED)
                text = self._mouse_drag_pos.strftime("%c")
                tw, th = gc.GetTextExtent(text)
                if self._mouse_state == self.MS_DRAG_LEFT:
                    tx = x0 + self._margin
                elif self._mouse_state == self.MS_DRAG_RIGHT:
                    tx = x1 - self._margin - tw
                ty = y0 + (y1 - y0 - th) / 2
                gc.DrawText(text, tx, ty)
            elif self._mouse_state == self.MS_DRAGGING:
                x0 = (
                    int(
                        (self._mouse_drag_pos - self._start).total_seconds()
                        / 60
                        / self._precision
                    )
                    * self._event_width
                )
                x1 = (
                    int(
                        (
                            self._mouse_drag_pos
                            + (
                                self.get_end(self._mouse_origin.event)
                                - self.get_start(self._mouse_origin.event)
                            )
                            - self._start
                        ).total_seconds()
                        / 60
                        / self._precision
                    )
                    * self._event_width
                )
                y0 = (
                    self._coords[self._mouse_origin.event][4]
                    * (self._event_height + self._margin)
                    + self._margin_top
                )
                y1 = (
                    self._coords[self._mouse_origin.event][5]
                    * (self._event_height + self._margin)
                    + self._margin_top
                    - self._margin
                )

                gc.SetBrush(wx.Brush(wx.Colour(0, 0, 128, 128)))
                gc.DrawRoundedRectangle(x0, y0, x1 - x0, y1 - y0, 5.0)

                gc.SetFont(wx.NORMAL_FONT, wx.RED)
                text = "%s -> %s" % (
                    self._mouse_drag_pos.strftime("%c"),
                    (
                        self._mouse_drag_pos
                        + (
                            self.get_end(self._mouse_origin.event)
                            - self.get_start(self._mouse_origin.event)
                        )
                    ).strftime("%c"),
                )
                tw, th = gc.GetTextExtent(text)
                gc.DrawText(
                    text, x0 + (x1 - x0 - tw) / 2, y0 + (y1 - y0 - th) / 2
                )

    def _get_cursor_date(self):
        x, y = self.ScreenToClientXY(*wx.GetMousePosition())
        if self._h_scroll.IsShown():
            x += self._h_scroll.GetThumbPosition()
        return self._start + datetime.timedelta(
            minutes=int(self._precision * x / self._event_width)
        )

    def _on_resize(self, event=None):
        if event is None:
            w, h = self.GetClientSize()
        else:
            w, h = event.GetSize()

        _, hh = self._h_scroll.GetClientSize()
        vw, _ = self._v_scroll.GetClientSize()

        self._h_scroll.SetSize(0, h - hh, w - vw, hh)
        self._v_scroll.SetSize(
            w - vw, self._margin_top, vw, h - hh - self._margin_top
        )

        min_w, min_h = self._min_size

        # Not perfect, but it will do.
        if w - vw < min_w:
            self._h_scroll.SetScrollbar(
                self._h_scroll.GetThumbPosition(), w - vw, min_w, w - vw, True
            )
            self._h_scroll.Show()
            h -= hh
        else:
            self._h_scroll.Hide()

        if h - hh - self._margin_top < min_h:
            self._v_scroll.SetScrollbar(
                self._v_scroll.GetThumbPosition(),
                h - hh - self._margin_top,
                min_h,
                h - hh - self._margin_top,
                True,
            )
            self._v_scroll.Show()
            w -= vw
        else:
            self._v_scroll.Hide()

        self._event_width = max(
            self._event_width_min, max(w, min_w) / self._max_index
        )

        if event is not None:
            event.Skip()

    def _on_left_down(self, event):
        result = self.HitTest(event.GetX(), event.GetY())
        if result is None:
            return

        if self._mouse_state == self.MS_IDLE:
            changed = False
            if result.event is None:
                if self._selection:
                    changed = True
                    self._selection = set()
                    self.Refresh()
            else:
                if event.ShiftDown():
                    events = []
                    self._flatten(result.event, events)
                else:
                    events = [result.event]
                events = set(events) & set(self._coords.keys())

                if event.CmdDown():
                    for e in events:
                        if e in self._selection:
                            self._selection.remove(e)
                            changed = True
                        else:
                            self._selection.add(e)
                            changed = True
                else:
                    if self._selection != events:
                        changed = True
                        self._selection = events

                if result.position == result.HIT_IN:
                    self._mouse_origin = result
                    self._mouse_state = self.MS_DRAG_START
                self.Refresh()

            if changed:
                e = wx.PyCommandEvent(wxEVT_EVENT_SELECTION_CHANGED)
                e.selection = set(self._selection)
                e.SetEventObject(self)
                self.ProcessEvent(e)
        elif self._mouse_state in [self.MS_HOVER_LEFT, self.MS_HOVER_RIGHT]:
            self.CaptureMouse()
            self._mouse_state += self.MS_DRAG_LEFT - self.MS_HOVER_LEFT

    def _on_left_up(self, event):
        if self._mouse_state in [self.MS_DRAG_LEFT, self.MS_DRAG_RIGHT]:
            self._release_mouse()
            wx.SetCursor(wx.NullCursor)

            e = wx.PyCommandEvent(wxEVT_EVENT_DATES_CHANGED)
            e.event = self._mouse_origin.event
            e.start = (
                self._mouse_drag_pos
                if self._mouse_state == self.MS_DRAG_LEFT
                else self.get_start(self._mouse_origin.event)
            )
            e.end = (
                self._mouse_drag_pos
                if self._mouse_state == self.MS_DRAG_RIGHT
                else self.get_end(self._mouse_origin.event)
            )
            e.SetEventObject(self)
            self.ProcessEvent(e)
        elif self._mouse_state == self.MS_DRAGGING:
            self._release_mouse()
            wx.SetCursor(wx.NullCursor)

            e = wx.PyCommandEvent(wxEVT_EVENT_DATES_CHANGED)
            e.event = self._mouse_origin.event
            e.start = self._mouse_drag_pos
            e.end = e.start + (
                self.get_end(self._mouse_origin.event)
                - self.get_start(self._mouse_origin.event)
            )
            e.SetEventObject(self)
            self.ProcessEvent(e)

        self._mouse_state = self.MS_IDLE
        self._mouse_origin = None
        self._mouse_drag_pos = None
        self.Refresh()

    def _on_capture_lost(self, event):
        """The mouse taken away mid-drag (Alt+Tab, a reminder shown):
        the drag ends, the event's dates as they were. Unhandled, wx
        raised; the next release then raised before the drag ended, so
        the canvas went on dragging."""
        if self._mouse_state in (
            self.MS_DRAG_LEFT,
            self.MS_DRAG_RIGHT,
            self.MS_DRAGGING,
        ):
            wx.SetCursor(wx.NullCursor)
            self._mouse_state = self.MS_IDLE
            self._mouse_origin = None
            self._mouse_drag_pos = None
            self.Refresh()

    def _release_mouse(self):
        # Gone already if the capture was taken away unannounced
        if self.HasCapture():
            self.ReleaseMouse()

    def _on_right_down(self, event):
        result = self.HitTest(event.GetX(), event.GetY())
        if result is None:
            return

        changed = False
        if result.event is None:
            if self._selection:
                self._selection = set()
                changed = True
                self.Refresh()
        else:
            if result.event not in self._selection:
                self._selection = set([result.event])
                changed = True
                self.Refresh()

        if changed:
            e = wx.PyCommandEvent(wxEVT_EVENT_SELECTION_CHANGED)
            e.selection = set(self._selection)
            e.SetEventObject(self)
            self.ProcessEvent(e)

    def _on_motion(self, event):
        result = self.HitTest(event.GetX(), event.GetY())

        if result is not None:
            if self._mouse_state == self.MS_IDLE:
                if result.event is not None and result.position in [
                    result.HIT_START,
                    result.HIT_END,
                ]:
                    self._mouse_origin = result
                    self._mouse_state = (
                        self.MS_HOVER_LEFT
                        if result.position == result.HIT_START
                        else self.MS_HOVER_RIGHT
                    )
                    wx.SetCursor(wx.Cursor(wx.CURSOR_SIZEWE))
            elif self._mouse_state in [
                self.MS_HOVER_LEFT,
                self.MS_HOVER_RIGHT,
            ]:
                if result.event is None or result.position not in [
                    result.HIT_START,
                    result.HIT_END,
                ]:
                    self._mouse_origin = None
                    self._mouse_drag_pos = None
                    self._mouse_state = self.MS_IDLE
                    wx.SetCursor(wx.NullCursor)

        if self._mouse_state in [self.MS_DRAG_LEFT, self.MS_DRAG_RIGHT]:
            date_time = self._get_cursor_date()
            precision = (
                self._grid_size if event.ShiftDown() else self._precision
            )
            if self._mouse_state == self.MS_DRAG_LEFT:
                date_time = self._start + datetime.timedelta(
                    seconds=math.floor(
                        (date_time - self._start).total_seconds()
                        / 60
                        / precision
                    )
                    * precision
                    * 60
                )
                date_time = min(
                    self.get_end(self._mouse_origin.event)
                    - datetime.timedelta(minutes=precision),
                    date_time,
                )
            if self._mouse_state == self.MS_DRAG_RIGHT:
                date_time = self._start + datetime.timedelta(
                    seconds=math.ceil(
                        (date_time - self._start).total_seconds()
                        / 60
                        / precision
                    )
                    * precision
                    * 60
                )
                date_time = max(
                    self.get_start(self._mouse_origin.event)
                    + datetime.timedelta(minutes=precision),
                    date_time,
                )
            self._mouse_drag_pos = date_time

            self.Refresh()
        elif self._mouse_state == self.MS_DRAG_START:
            if (
                self.get_start(self._mouse_origin.event) is not None
                and self.get_end(self._mouse_origin.event) is not None
            ):
                dx = abs(event.GetX() - self._mouse_origin.x)
                dy = abs(event.GetY() - self._mouse_origin.y)
                if (
                    dx > wx.SystemSettings.GetMetric(wx.SYS_DRAG_X) / 2
                    or dy > wx.SystemSettings.GetMetric(wx.SYS_DRAG_Y) / 2
                ):
                    self.CaptureMouse()
                    wx.SetCursor(wx.Cursor(wx.CURSOR_HAND))
                    self._mouse_state = self.MS_DRAGGING
                    self.Refresh()
        elif self._mouse_state == self.MS_DRAGGING:
            dx = event.GetX() - self._mouse_origin.x
            precision = (
                self._grid_size if event.ShiftDown() else self._precision
            )
            delta = datetime.timedelta(
                minutes=math.floor(
                    dx / self._event_width * self._precision / precision
                )
                * precision
            )
            self._mouse_drag_pos = (
                self.get_start(self._mouse_origin.event) + delta
            )
            self.Refresh()

    def _on_scroll(self, event):
        self.Refresh()
        event.Skip()

    def _gradient(self, gc, color, x, y, w, h):
        r = color.Red()
        g = color.Green()
        b = color.Blue()
        return gc.CreateLinearGradientBrush(
            x,
            y,
            x + w,
            y + h,
            color,
            wx.Colour(
                int(self._grad_val * r + (1.0 - self._grad_val) * 255),
                int(self._grad_val * g + (1.0 - self._grad_val) * 255),
                int(self._grad_val * b + (1.0 - self._grad_val) * 255),
            ),
        )

    def _draw_parent(
        self,
        gc,
        start_index,
        end_index,
        start_index_recursive,
        end_index_recursive,
        y,
        y_max,
        event,
        w,
    ):
        x0 = start_index_recursive * w
        x1 = end_index_recursive * w - 1.0
        y0 = y * (self._event_height + self._margin) + self._margin_top
        y1 = y0 + self._event_height
        y2 = (
            y_max * (self._event_height + self._margin)
            + self._margin_top
            - self._margin
        )
        color = self.get_background_color(event)

        # Overall box
        self._draw_box(
            gc,
            event,
            x0 - self._margin / 3,
            y0 - self._margin / 3,
            x1 + self._margin / 3,
            y2 + self._margin / 3,
            wx.Colour(
                int((color.Red() + self._outline_color_light[0]) / 2),
                int((color.Green() + self._outline_color_light[1]) / 2),
                int((color.Blue() + self._outline_color_light[2]) / 2),
            ),
        )

        if start_index is not None:
            x0 = start_index * w
        if end_index is not None:
            x1 = end_index * w - 1.0

        # Span
        path = gc.CreatePath()
        delta = self._event_height / 4
        path.MoveToPoint(x0, y0)
        path.AddLineToPoint(x1, y0)
        path.AddLineToPoint(x1, y1 - delta)
        path.AddLineToPoint(x1 - delta, y1)
        path.AddLineToPoint(x1 - 2 * delta, y1 - delta)
        path.AddLineToPoint(x0 + 2 * delta, y1 - delta)
        path.AddLineToPoint(x0 + delta, y1)
        path.AddLineToPoint(x0, y1 - delta)
        path.CloseSubpath()

        gc.SetBrush(self._gradient(gc, color, x0, y0, x1 - x0, y1 - y0))
        gc.FillPath(path)

        gc.SetPen(wx.Pen(wx.Colour(*self._outline_color_dark)))
        gc.DrawPath(path)

        x0 = max(0.0, x0)
        x1 = min(self._max_index * self._event_width, x1)

        # Progress
        x0, y0, x1, y1 = self._draw_progress(gc, event, x0, y0, x1, y1)

        y1 -= delta

        # Text & icons
        x0, y0, x1, y1 = self._draw_icons(gc, event, x0, y0, x1, y1)
        self._draw_text(gc, event, x0, y0, x1, y1)

    def _draw_leaf(self, gc, start_index, end_index, y_min, y_max, event, w):
        x0 = start_index * w
        x1 = end_index * w - 1.0
        y0 = y_min * (self._event_height + self._margin) + self._margin_top
        y1 = (
            y_max * (self._event_height + self._margin)
            + self._margin_top
            - self._margin
        )

        # Box
        self._draw_box(
            gc, event, x0, y0, x1, y1, self.get_background_color(event)
        )

        x0 = max(0.0, x0)
        x1 = min(self._max_index * self._event_width, x1)

        # Progress
        x0, y0, x1, y1 = self._draw_progress(gc, event, x0, y0, x1, y1)

        # Text & icons
        x0, y0, x1, y1 = self._draw_icons(gc, event, x0, y0, x1, y1)
        self._draw_text(gc, event, x0, y0, x1, y1)

    def _draw_box(self, gc, event, x0, y0, x1, y1, color):
        outline = wx.Colour(*self._outline_color_light)

        if event in self._selection:
            outline = wx.BLUE
            color = wx.SystemSettings.GetColour(wx.SYS_COLOUR_HIGHLIGHT)

        path = gc.CreatePath()
        path.AddRoundedRectangle(x0, y0, x1 - x0, y1 - y0, 5.0)
        gc.SetBrush(self._gradient(gc, color, x0, y0, x1, y1))
        gc.FillPath(path)

        gc.SetPen(wx.Pen(outline))
        gc.DrawPath(path)

    def _draw_progress(self, gc, event, x0, y0, x1, y1):
        p = self.get_progress(event)
        if p is not None:
            px0 = x0 + self._event_height / 2
            px1 = x1 - self._event_height / 2
            py0 = y0 + (self._event_height / 4 - self._event_height / 8) / 2
            py1 = py0 + self._event_height / 8

            gc.SetBrush(wx.Brush(self._outline_color_dark))
            gc.DrawRectangle(px0, py0, px1 - px0, py1 - py0)

            gc.SetBrush(
                self._gradient(
                    gc, wx.BLUE, px0, py0, px0 + (px1 - px0) * p, py1
                )
            )
            gc.DrawRectangle(px0, py0, (px1 - px0) * p, py1 - py0)

            y0 = py1
        return x0, y0, x1, y1

    def _draw_text(self, gc, event, x0, y0, x1, y1):
        gc.SetFont(
            self.get_font(event),
            (
                wx.SystemSettings.GetColour(wx.SYS_COLOUR_HIGHLIGHTTEXT)
                if event in self._selection
                else self.get_foreground_color(event)
            ),
        )
        text = shorten_text(
            gc, self.get_text(event), x1 - x0 - self._margin * 2
        )
        w, h = gc.GetTextExtent(text)
        gc.DrawText(
            text,
            x0 + self._margin,
            y0
            + self._event_height / 3
            + (y1 - y0 - h - 2 * self._event_height / 3) / 2,
        )

    def _draw_icons(self, gc, event, x0, y0, x1, y1):
        cx = x0
        wx_icons = self.get_icons(event)
        if wx_icons:
            cx += self._margin
            for wx_icon in wx_icons:
                w = wx_icon.GetWidth()
                h = wx_icon.GetHeight()
                gc.DrawIcon(wx_icon, cx, y0 + (y1 - y0 - h) / 2, w, h)
                cx += w + self._margin
        return cx, y0, x1, y1

    def _get_start_recursive(self, event):
        dt = self.get_start(event)
        ls = [] if dt is None else [dt]
        for child in self.child_events(event):
            dt = self._get_start_recursive(child)
            if dt is not None:
                ls.append(dt)
        return min(ls) if ls else None

    def _get_end_recursive(self, event):
        dt = self.get_end(event)
        ls = [] if dt is None else [dt]
        for child in self.child_events(event):
            dt = self._get_end_recursive(child)
            if dt is not None:
                ls.append(dt)
        return max(ls) if ls else None

    def _invalidate(self):
        self._coords = dict()
        watermark = _Watermark()
        self._max_index = int(
            (self._end - self._start).total_seconds() / self._precision / 60
        )

        def compute_event(event):
            event_start = self.get_start(event)
            event_end = self.get_end(event)
            event_r_start = self._get_start_recursive(event)
            event_r_end = self._get_end_recursive(event)

            if (
                event_r_start is not None
                and event_r_end is not None
                and not (
                    event_r_start >= self._end or event_r_end < self._start
                )
            ):
                rstart = int(
                    math.floor(
                        (event_r_start - self._start).total_seconds()
                        / self._precision
                        / 60
                    )
                )
                start = (
                    None
                    if event_start is None
                    else int(
                        math.floor(
                            (event_start - self._start).total_seconds()
                            / self._precision
                            / 60
                        )
                    )
                )
                rend = int(
                    math.floor(
                        (event_r_end - self._start).total_seconds()
                        / self._precision
                        / 60
                    )
                )
                end = (
                    None
                    if event_end is None
                    else int(
                        math.floor(
                            (event_end - self._start).total_seconds()
                            / self._precision
                            / 60
                        )
                    )
                )
                if rend > rstart:
                    y = watermark.height(rstart, rend)
                    watermark.add(rstart, rend, y + 1)
                    y_max = y + 1
                    for child in self.child_events(event):
                        child_max = compute_event(child)
                        if child_max is not None:
                            y_max = max(y_max, child_max)
                    self._coords[event] = (start, end, rstart, rend, y, y_max)
                    return y_max

        for root_event in self.get_root_events():
            compute_event(root_event)

        bmp = wx.Bitmap(10, 10)  # Don't care
        mem_dc = wx.MemoryDC()
        mem_dc.SelectObject(bmp)
        try:
            gc = wx.GraphicsContext.Create(mem_dc)
            gc.SetFont(wx.NORMAL_FONT, wx.BLACK)

            self._header_spans = []
            self._day_spans = []
            start_idx_header = 0
            start_idx_day = 0
            current_fmt = self.format_date_time(self._start)
            current_day = self._start.date()
            header_width = gc.GetTextExtent(current_fmt)[0]
            for idx in range(1, self._max_index):
                date_time = self._start + datetime.timedelta(
                    minutes=self._precision * idx
                )
                fmt = self.format_date_time(date_time)
                if fmt != current_fmt:
                    header_width += gc.GetTextExtent(fmt)[0]
                    self._header_spans.append((start_idx_header, idx))
                    start_idx_header = idx
                    current_fmt = fmt
                if date_time.date() != current_day:
                    self._day_spans.append((start_idx_day, idx))
                    start_idx_day = idx
                    current_day = date_time.date()
            self._header_spans.append((start_idx_header, self._max_index))
            self._day_spans.append((start_idx_day, self._max_index))
            header_width += self._margin * 2 * len(self._header_spans)

            self._min_size = (
                int(
                    max(header_width, self._event_width_min * self._max_index)
                ),
                self._margin_top
                + (watermark.total_height() - 1)
                * (self._event_height + self._margin),
            )
            self._on_resize()
        finally:
            mem_dc.SelectObject(wx.NullBitmap)


class CalendarPrintout(wx.Printout):
    def __init__(self, calendar, settings, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._calendar = calendar
        self._count = None

    def _page_count(self):
        if self._count is None:
            min_w, min_h = self._calendar._min_size
            dc = self.GetDC()
            dcw, dch = dc.GetSize()
            ch = min_w * dch // dcw
            cells = int(
                math.ceil(
                    1.0
                    * (ch - self._calendar._margin_top)
                    / (self._calendar._event_height + self._calendar._margin)
                )
            )
            total = (
                int(
                    math.ceil(
                        1.0
                        * (min_h - self._calendar._margin_top)
                        / (
                            self._calendar._event_height
                            + self._calendar._margin
                        )
                    )
                )
                + 1
            )
            self._count = int(math.ceil(total / cells))
        return self._count

    def GetPageInfo(self):
        return 1, self._page_count(), 1, 1

    def HasPage(self, page):
        return page <= self._page_count()

    def OnPrintPage(self, page):
        # Cannot print with a GraphicsContext...
        min_w, min_h = self._calendar._min_size
        dc = self.GetDC()
        dcw, dch = dc.GetSize()
        cw = min_w
        ch = min_w * dch // dcw
        cells = int(
            math.ceil(
                1.0
                * (ch - self._calendar._margin_top)
                / (self._calendar._event_height + self._calendar._margin)
            )
        )
        dy = (
            1.0
            * cells
            * (self._calendar._event_height + self._calendar._margin)
            * (page - 1)
        )

        bmp = wx.Bitmap(cw, ch)
        mem_dc = wx.MemoryDC()
        mem_dc.SelectObject(bmp)
        try:
            mem_dc.SetBackground(wx.WHITE_BRUSH)
            mem_dc.Clear()

            old_width = self._calendar._event_width
            self._calendar._event_width = self._calendar._event_width_min
            try:
                gc = wx.GraphicsContext.Create(mem_dc)
                self._calendar._draw(gc, cw, ch, 0, dy)
            finally:
                self._calendar._event_width = old_width
            dc.SetUserScale(dcw / cw, dch / ch)
            dc.Blit(0, 0, cw, ch, mem_dc, 0, 0)
        finally:
            mem_dc.SelectObject(wx.NullBitmap)
