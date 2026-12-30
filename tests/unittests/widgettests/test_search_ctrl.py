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
from taskcoachlib import gui, persistence, widgets
from taskcoachlib.gui import viewer  # noqa: F401 - make gui.viewer accessible
from taskcoachlib.config import settings
from taskcoachlib.widgets import tooltip


def entry_of(search_box):
    """The native search field inside the box."""
    return [
        child
        for child in search_box.GetChildren()
        if isinstance(child, wx.SearchCtrl)
    ][0]


def type_and_press_enter(search_box, text):
    entry = entry_of(search_box)
    entry.ChangeValue(text)
    event = wx.CommandEvent(wx.wxEVT_TEXT_ENTER, entry.GetId())
    event.SetEventObject(entry)
    entry.GetEventHandler().ProcessEvent(event)


def pick(search_box, item, checked=-1):
    """Pick a menu item as wx does: the event goes to the menu first,
    whichever window popped it up (wxMenuBase::DoProcessEvent())."""
    menu = search_box.GetMenu()
    event = wx.CommandEvent(wx.wxEVT_MENU, item.GetId())
    event.SetInt(checked)
    event.SetEventObject(menu)
    menu.ProcessEvent(event)


def menu_options(search_box):
    """Match case, sub items, description, regular expression."""
    menu = search_box.GetMenu()
    return [menu.FindItemByPosition(index).IsChecked() for index in range(4)]


class SearchCtrlTest(test.WxTestCase):
    """The search box hands its text and options to its callback when
    Enter is pressed or an option is picked in its menu."""

    def setUp(self):
        self.searches = []

    def make_search_box(self, **options):
        return widgets.SearchCtrl(
            self.frame,
            style=wx.TE_PROCESS_ENTER,
            callback=lambda *search: self.searches.append(search),
            **options
        )

    def test_enter_searches_with_the_options_given(self):
        search_box = self.make_search_box(
            match_case=True, include_sub_items=True, regular_expression=True
        )
        type_and_press_enter(search_box, "abc")
        self.assertEqual([("abc", True, True, False, True)], self.searches)

    def test_the_menu_shows_the_options_given(self):
        search_box = self.make_search_box(
            search_description=True, regular_expression=True
        )
        self.assertEqual([False, False, True, True], menu_options(search_box))

    def test_an_option_picked_in_the_menu_searches_with_it(self):
        search_box = self.make_search_box()
        entry_of(search_box).ChangeValue("abc")
        match_case = search_box.GetMenu().FindItemByPosition(0)
        pick(search_box, match_case, checked=1)
        self.assertEqual([("abc", True, False, False, False)], self.searches)

    def test_a_recent_search_picked_in_the_menu_searches_it(self):
        search_box = self.make_search_box()
        type_and_press_enter(search_box, "one")
        type_and_press_enter(search_box, "two")
        older = search_box.GetMenu().FindItemByPosition(7)
        pick(search_box, older)
        self.assertEqual(
            ("one", False, False, False, False), self.searches[-1]
        )

    def test_recent_searches_are_listed_newest_first(self):
        search_box = self.make_search_box()
        type_and_press_enter(search_box, "one")
        type_and_press_enter(search_box, "two")
        menu = search_box.GetMenu()
        labels = [
            menu.FindItemByPosition(index).GetItemLabelText()
            for index in range(4, menu.GetMenuItemCount())
        ]
        self.assertEqual(["", "Recent searches", "two", "one"], labels)

    def test_an_invalid_expression_shows_a_tip_until_corrected(self):
        search_box = self.make_search_box(regular_expression=True)
        type_and_press_enter(search_box, "(")
        tip = [
            child
            for child in entry_of(search_box).GetChildren()
            if isinstance(child, tooltip.SimpleToolTip)
        ][0]
        self.assertTrue(tip.IsShown())
        self.assertIn("This is an invalid regular expression.", tip.data[0][1])
        type_and_press_enter(search_box, "(a)")
        self.assertFalse(tip.IsShown())


class ViewerSearchBoxTest(test.WxTestCase):
    """A viewer's search box starts with the viewer's saved options and
    filters the viewer with them."""

    def setUp(self):
        super().setUp()
        settings.set("taskviewer", "searchfiltermatchcase", True)
        settings.set("taskviewer", "regularexpression", True)
        self.task_file = persistence.TaskFile()
        self.viewer = gui.viewer.task.TaskViewer(self.frame, self.task_file)

    def tearDown(self):
        self.viewer.detach()
        self.viewer.Destroy()
        self.viewer = None
        self.task_file.close()
        self.task_file.stop()
        super().tearDown()

    def search_box(self):
        windows = list(self.viewer.GetChildren())
        while windows:
            window = windows.pop()
            if isinstance(window, widgets.SearchCtrl):
                return window
            windows.extend(window.GetChildren())
        raise AssertionError("The viewer has no search box")

    def test_the_search_box_shows_the_saved_options(self):
        self.assertEqual(
            [True, False, False, True], menu_options(self.search_box())
        )

    def test_enter_filters_the_viewer_with_the_saved_options(self):
        type_and_press_enter(self.search_box(), "task")
        self.assertEqual(
            ("task", True, False, False, True), self.viewer.get_search_filter()
        )

    def test_alt_down_pops_up_the_options_menu(self):
        search_box = self.search_box()
        text_ctrl = search_box.get_text_ctrl()
        key = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        key.SetKeyCode(wx.WXK_DOWN)
        key.SetAltDown(True)
        key.SetEventObject(text_ctrl)
        # wx's own PopupMenu would wait for the menu to close
        with mock.patch.object(search_box, "PopupMenu") as popup_menu:
            text_ctrl.GetEventHandler().ProcessEvent(key)
        popup_menu.assert_called_once_with(search_box.GetMenu())
