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
import wx.html


class HtmlWindow(wx.html.HtmlWindow):
    """A wx.html page whose selected text can be copied.

    wx.html copies only when the C of Ctrl+C is released with Ctrl still
    down. Here the press copies, as in any text field. On macOS the main
    menu gets Cmd+C before the page: its Copy command calls
    copy_selection() (docs/MENUS.md, Keyboard Shortcuts).
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.Bind(wx.EVT_KEY_DOWN, self.__on_key_down)

    def copy_selection(self):
        """Copy the selected text, if any, by wx.html's own handler."""
        self.ProcessWindowEvent(wx.CommandEvent(wx.wxEVT_MENU, wx.ID_COPY))

    def __on_key_down(self, event):
        if event.GetModifiers() == wx.MOD_CONTROL and event.GetKeyCode() in (
            ord("C"),
            wx.WXK_INSERT,
        ):
            self.copy_selection()
        else:
            event.Skip()
