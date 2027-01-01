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

from unittest import mock

import test
import wx
from taskcoachlib import widgets


class CopyFromHtmlTest(test.WxTestCase):
    """The About box, the help and the license, and the Markdown
    preview: their selected text can be copied."""

    def windows(self):
        dialog = widgets.HTMLDialog("Title", "<p>Text</p>", parent=self.frame)
        preview = widgets.textctrl.PreviewHtmlWindow(self.frame)
        preview.SetPage("<p>Text</p>")
        return dialog._interior, preview

    def press(self, window, key, control=True):
        event = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        event.SetKeyCode(key)
        event.SetControlDown(control)
        event.SetEventObject(window)
        window.ProcessWindowEvent(event)

    def set_clipboard(self, text):
        with wx.TheClipboard as clipboard:
            clipboard.SetData(wx.TextDataObject(text))

    def clipboard(self):
        data = wx.TextDataObject()
        with wx.TheClipboard as clipboard:
            clipboard.GetData(data)
        return data.GetText().strip()

    def test_pressing_copy_copies_the_selected_text(self):
        for window in self.windows():
            for key in (ord("C"), wx.WXK_INSERT):
                self.set_clipboard("Before")
                window.SelectAll()
                self.press(window, key)
                self.assertEqual("Text", self.clipboard())

    def test_other_keys_copy_nothing(self):
        for window in self.windows():
            self.set_clipboard("Before")
            window.SelectAll()
            self.press(window, ord("C"), control=False)
            self.press(window, ord("V"))
            self.assertEqual("Before", self.clipboard())

    def test_without_a_selection_the_clipboard_is_kept(self):
        for window in self.windows():
            self.set_clipboard("Before")
            self.press(window, ord("C"))
            self.assertEqual("Before", self.clipboard())

    def test_the_about_box_has_copy_on_right_click(self):
        window, _preview = self.windows()
        shown = []

        def popup(menu):
            shown.append([(i.GetId(), i.IsEnabled()) for i in menu.MenuItems])

        with mock.patch.object(window, "PopupMenu", popup):
            for select in (lambda: None, window.SelectAll):
                select()
                window.ProcessWindowEvent(
                    wx.ContextMenuEvent(wx.wxEVT_CONTEXT_MENU, window.Id)
                )
        self.assertEqual([[(wx.ID_COPY, False)], [(wx.ID_COPY, True)]], shown)
