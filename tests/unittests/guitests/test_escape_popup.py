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
from taskcoachlib.domain import task
from taskcoachlib.gui.dialog import entry


def press(window, key_code):
    """The key as a dialog sees it, before the window with the focus.
    Whether it goes on to the dialog."""
    event = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    event.SetKeyCode(key_code)
    event.SetEventObject(window)
    return not window.ProcessWindowEvent(event)


class EscapeClosesTheCalendarTest(test.WxTestCase):
    """Escape closes the open popup, and only then the dialog around it
    (docs/DATETIME_CONTROLS.md, Dropdown Behavior)."""

    def setUp(self):
        super().setUp()
        self.date = widgets.DateComboCustomCtrl(wx.Panel(self.frame))

    def press(self, key_code, popup_open):
        with mock.patch.object(
            self.date, "IsPopupShown", return_value=popup_open
        ), mock.patch.object(self.date, "Dismiss") as dismiss:
            goes_on = press(self.date.GetTextCtrl(), key_code)
        return dismiss.called, goes_on

    def test_escape_closes_the_calendar_only(self):
        self.assertEqual((True, False), self.press(wx.WXK_ESCAPE, True))

    def test_without_it_the_dialog_gets_escape(self):
        self.assertEqual((False, True), self.press(wx.WXK_ESCAPE, False))

    def test_other_keys_go_on(self):
        self.assertEqual((False, True), self.press(wx.WXK_DOWN, True))


class TaskListTest(test.WxTestCase):
    """The list of tasks of the effort editor."""

    def setUp(self):
        super().setUp()
        self.panel = wx.Panel(self.frame)
        tasks = [task.Task("First"), task.Task("Second")]
        self.entry = entry.TaskEntry(self.panel, tasks, tasks[0])
        self.box = self.entry._combo_tree_box
        self.popup = self.entry._popup_frame

    def test_escape_closes_the_list_only(self):
        self.box.Popup()
        self.assertTrue(self.popup.IsShown())
        self.assertFalse(press(self.box.GetTree(), wx.WXK_ESCAPE))
        self.assertFalse(self.popup.IsShown())

    def test_also_while_the_field_still_has_the_focus(self):
        self.box.Popup()
        self.assertFalse(press(self.box, wx.WXK_ESCAPE))
        self.assertFalse(self.popup.IsShown())

    def test_without_it_the_dialog_gets_escape(self):
        self.assertTrue(press(self.box, wx.WXK_ESCAPE))

    def test_other_keys_go_on(self):
        self.box.Popup()
        self.assertTrue(press(self.box.GetTree(), wx.WXK_DOWN))
        self.assertTrue(self.popup.IsShown())

    def test_the_first_time_it_opens_under_its_field(self):
        # What wxGTK's deferred first show leaves
        # (docs/WINDOW_GEOMETRY.md), needing a window manager
        self.popup.SetMinSize((300, 200))
        self.popup.SetPosition(wx.Point(1, 22))
        self.popup.SetClientSize(300, 173)
        event = wx.ShowEvent(self.popup.GetId(), True)
        event.SetEventObject(self.popup)
        self.popup.ProcessWindowEvent(event)
        self.assertEqual(
            self.box.ClientToScreen(0, self.box.GetSize().height),
            self.popup.GetPosition(),
        )
        self.assertEqual(wx.Size(300, 200), self.popup.GetClientSize())
