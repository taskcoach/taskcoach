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

from taskcoachlib import operating_system, patterns
from taskcoachlib.config import settings
from taskcoachlib.tools import wxhelper
from taskcoachlib.gui.icons.icon_library import icon_catalog, LIST_ICON_SIZE
import wx
import textwrap


class ToolTipMixin(object):
    """Subclass this and override on_before_show_tooltip to provide
    dynamic tooltip over a control."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.__tip_later = patterns.later.debounced(
            self, 200, self.__show_pending_tip
        )

        self.__tip = None
        self.__position = (0, 0)
        self.__pending_xy = (0, 0)
        self.__frozen = True

        self.GetMainWindow().Bind(wx.EVT_MOTION, self.__on_motion)
        self.GetMainWindow().Bind(wx.EVT_LEAVE_WINDOW, self.__on_leave)

    def PopupMenu(self, menu):
        self.__frozen = False
        # Hide any visible tooltip first to avoid Wayland popup parent
        # conflict (GTK bug #1785: popup menus fail when tooltip is
        # visible)
        self.hide_tip()
        super().PopupMenu(menu)
        self.__frozen = True

    def show_tip(self, x, y):
        # Ensure we're not too big (in the Y direction anyway) for the
        # desktop display area. This doesn't work on Linux because
        # ClientDisplayRect() returns the whole display size, not
        # taking the taskbar into account...

        if self.__frozen:
            # Beside the pointer, which near the right or bottom
            # edge of the last display is on no display
            display_x, display_y, display_width, display_height = (
                wxhelper.work_area(wxhelper.display_index(point=(x, y)))
            )
            tip_width, tip_height = self.__tip.GetSize()

            if tip_height > display_height:
                # Too big. Take as much space as possible.
                y = 5
                tip_height = display_height - 10
            elif y + tip_height > display_y + display_height:
                # Adjust y so that the whole tip is visible.
                y = display_y + display_height - tip_height - 5

            if tip_width > display_width:
                x = 5
            elif x + tip_width > display_x + display_width:
                x = display_x + display_width - tip_width - 5

            self.__tip.Show(x, y, tip_width, tip_height)

    def do_show_tip(self, x, y, tip):
        self.__tip = tip
        self.show_tip(x, y)

    def hide_tip(self):
        if self.__tip:
            self.__tip.Hide()

    def cancel_tip(self):
        """Hide the tip and drop a pending one: the mouse moved on, or
        a window (an editor) opened over the control."""
        self.__tip_later.cancel()
        if self.__tip is not None:
            self.hide_tip()
            self.__tip = None

    def on_before_show_tooltip(self, x, y):
        """Should return a wx.Frame instance that will be displayed as
        the tooltip, or None."""
        raise NotImplementedError  # pragma: no cover

    def __on_motion(self, event):
        x, y = event.GetPosition()
        self.cancel_tip()
        if settings.view.descriptionpopups:
            self.__position = (x + 20, y + 10)
            self.__pending_xy = (x, y)
            self.__tip_later()

        event.Skip()

    def __on_tip_motion(self, event):  # pylint: disable=W0613
        self.hide_tip()

    def __on_leave(self, event):
        self.cancel_tip()
        event.Skip()

    def __show_pending_tip(self):
        x, y = self.__pending_xy
        new_tip = self.on_before_show_tooltip(x, y)
        if new_tip is not None:
            self.__tip = new_tip
            self.__tip.Bind(wx.EVT_MOTION, self.__on_tip_motion)
            self.show_tip(
                *self.GetMainWindow().ClientToScreen(*self.__position)
            )


class _WindowsToolTipBase(wx.MiniFrame):
    def __init__(self, parent):
        style = wx.FRAME_NO_TASKBAR | wx.FRAME_FLOAT_ON_PARENT | wx.NO_BORDER
        super().__init__(parent, wx.ID_ANY, "Tooltip", style=style)

    def Show(self, x, y, w, h):  # pylint: disable=W0221
        self.SetSize(x, y, w, h)
        super().Show()


class _MacToolTipBase(wx.Frame):
    """A tooltip shown without activation and hidden as a window.

    A frame kept shown and parked past the displays came back on
    screen as an empty grey box after a display change, and Show()
    makes a frame the key window (docs/MACOS.md#tooltip-windows)."""

    def __init__(self, parent):  # pylint: disable=E1003
        style = wx.FRAME_NO_TASKBAR | wx.FRAME_FLOAT_ON_PARENT | wx.NO_BORDER
        super().__init__(parent, wx.ID_ANY, "ToolTip", style=style)

    def Show(self, x, y, width, height):  # pylint: disable=W0221
        self.SetSize(x, y, width, height)
        self.ShowWithoutActivating()


class _PopupToolTipBase(wx.PopupWindow):
    def Show(self, x, y, width, height):  # pylint: disable=E1003,W0221
        self.SetSize(x, y, width, height)
        super().Show()


if operating_system.isMac():
    ToolTipBase = _MacToolTipBase
elif operating_system.isWindows():
    ToolTipBase = _WindowsToolTipBase
else:
    ToolTipBase = _PopupToolTipBase


class SimpleToolTip(ToolTipBase):
    def __init__(self, parent):
        super().__init__(parent)
        self.data = []
        self.Bind(wx.EVT_PAINT, self.on_paint)

    def set_data(self, data):
        self.data = self._wrap_long_lines(data)
        self.SetSize(self._calculate_size())
        self.Refresh()  # Needed on Mac OS X

    def _wrap_long_lines(self, data):
        wrapped_data = []
        wrapper = textwrap.TextWrapper(width=78)
        for icon_id, lines in data:
            wrapped_lines = []
            for line in lines:
                wrapped_lines.extend(wrapper.fill(line).split("\n"))
            wrapped_data.append((icon_id, wrapped_lines))
        return wrapped_data

    def _calculate_size(self):
        dc = wx.ClientDC(self)
        self._set_font_brush_and_pen(dc)
        width, height = 0, 0
        for section_index in range(len(self.data)):
            section_width, section_height = self._calculate_section_size(
                dc, section_index
            )
            width = max(width, section_width)
            height += section_height
        return wx.Size(width + 6, height + 6)

    def _calculate_section_size(self, dc, section_index):
        icon_id, lines = self.data[section_index]
        section_width, section_height = 0, 0
        for line in lines:
            line_width, line_height = self._calculate_line_size(dc, line)
            section_height += line_height + 1
            section_width = max(section_width, line_width)
        if 0 < section_index < len(self.data) - 1:
            section_height += 3  # Horizontal space between sections
        if icon_id:
            section_width += 24  # Reserve width for icon(s)
        return section_width, section_height

    def _calculate_line_size(self, dc, line):
        return dc.GetTextExtent(line)

    def on_paint(self, event):  # pylint: disable=W0613
        dc = wx.PaintDC(self)
        self._set_font_brush_and_pen(dc)
        self._draw_border(dc)
        self._draw_sections(dc)

    def _set_font_brush_and_pen(self, dc):
        font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
        text_colour = wx.SystemSettings.GetColour(wx.SYS_COLOUR_INFOTEXT)
        background_colour = wx.SystemSettings.GetColour(wx.SYS_COLOUR_INFOBK)
        dc.SetFont(font)
        dc.SetTextForeground(text_colour)
        dc.SetBrush(wx.Brush(background_colour))
        dc.SetPen(wx.Pen(text_colour))

    def _draw_border(self, dc):
        width, height = self.GetClientSize()
        dc.DrawRectangle(0, 0, width, height)

    def _draw_sections(self, dc):
        y = 3
        for section_index in range(len(self.data)):
            y = self._draw_section(dc, y, section_index)

    def _draw_section(self, dc, y, section_index):
        icon_id, lines = self.data[section_index]
        if not lines:
            return y
        x = 3
        if section_index != 0:
            y = self._draw_section_separator(dc, x, y)
        if icon_id:
            x = self._draw_icon(dc, icon_id, x, y)
        top_of_section = y
        bottom_of_section = self._draw_text_lines(dc, lines, x, y)
        if icon_id:
            self._draw_icon_separator(
                dc, x - 2, top_of_section, bottom_of_section
            )
        return bottom_of_section

    def _draw_section_separator(self, dc, x, y):
        y += 1
        width = self.GetClientSize()[0]
        dc.DrawLine(x, y, width - x, y)
        return y + 2

    def _draw_icon(self, dc, icon_id, x, y):
        bitmap = icon_catalog.get_bitmap(icon_id, LIST_ICON_SIZE)
        dc.DrawBitmap(bitmap, x, y, True)
        return 23  # New x

    def _draw_text_lines(self, dc, text_lines, x, y):
        for text_line in text_lines:
            y = self._draw_text_line(dc, text_line, x, y)
        return y

    def _draw_text_line(self, dc, text_line, x, y):
        try:
            dc.DrawText(text_line, x, y)
        except Exception:
            raise RuntimeError("Could not draw text %s" % repr(text_line))
        text_height = dc.GetTextExtent(text_line)[1]
        return y + text_height + 1

    def _draw_icon_separator(self, dc, x, top, bottom):
        """Draw a vertical line between the icon and the text."""
        dc.DrawLine(x, top, x, bottom)
