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
import operator
from squaremap import squaremap
from . import tooltip
from functools import reduce
from taskcoachlib import patterns


class TcSquareMap(tooltip.ToolTipMixin, squaremap.SquareMap):
    def __init__(self, parent, root_node, on_select, on_edit, popup_menu):
        self.__selection = []
        self.get_item_tooltip_data = parent.get_item_tooltip_data
        super().__init__(
            parent, model=root_node, adapter=parent, highlight=False
        )

        self.__tip = tooltip.SimpleToolTip(self)
        self.select_command = on_select
        self.Bind(squaremap.EVT_SQUARE_SELECTED, self.on_select)
        self.edit_command = on_edit
        self.Bind(squaremap.EVT_SQUARE_ACTIVATED, self.on_edit)
        self.popup_menu = popup_menu
        self.Bind(wx.EVT_RIGHT_DOWN, self.on_popup)

    def FontForLabels(self, dc):
        """Return the default GUI font, scaled for printing if
        necessary.

        Override to fix PyPI squaremap bug: SetPointSize requires int,
        not float."""
        font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
        scale = dc.GetPPI()[0] / wx.ScreenDC().GetPPI()[0]
        font.SetPointSize(int(scale * font.GetPointSize()))
        return font

    def DrawIconAndLabel(self, dc, node, x, y, w, h, depth):
        """Override to fix squaremap bug: SetClippingRegion requires int
        args."""
        super().DrawIconAndLabel(
            dc, node, int(x), int(y), int(w), int(h), depth
        )

    def refresh_all_items(self, count):
        self.UpdateDrawing()

    def RefreshItems(self, *args):
        self.UpdateDrawing()

    def on_select(self, event):
        if event.node == self.model:
            self.__selection = []
        else:
            self.__selection = [event.node]
        patterns.later.soon(self, self.__safe_select_command)
        event.Skip()

    def __safe_select_command(self):
        """Safely call select_command, guarding against deleted C++
        objects."""
        try:
            if self:
                self.select_command()
        except RuntimeError:
            # wrapped C/C++ object has been deleted
            pass

    def select(self, items):
        pass

    def on_edit(self, event):
        self.edit_command(event)
        event.Skip()

    def on_before_show_tooltip(self, x, y):
        item = squaremap.HotMapNavigator.findNodeAtPosition(
            self.hot_map, (x, y)
        )
        if item is None or item == self.model:
            return None
        tooltip_data = self.get_item_tooltip_data(item)
        do_show = reduce(
            operator.__or__,
            list(map(bool, [data[1] for data in tooltip_data])),
            False,
        )
        if do_show:
            self.__tip.set_data(tooltip_data)
            return self.__tip
        else:
            return None

    def on_popup(self, event):
        self.OnClickRelease(event)  # Make sure the node is selected
        self.SetFocus()
        self.PopupMenu(self.popup_menu)

    @property
    def has_selection(self):
        return len(self.__selection) > 0

    @property
    def has_single_selection(self):
        return len(self.__selection) == 1

    def curselection(self):
        return self.__selection

    def GetItemCount(self):
        return 0

    def GetMainWindow(self):
        return self

    MainWindow = property(GetMainWindow)
