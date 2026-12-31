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

import datetime
from unittest import mock

import test
import wx
from wx import siplib
from taskcoachlib.widgets import maskedtimectrl


class DateTimeComboCtrlTest(test.WxTestCase):
    def setUp(self):
        super().setUp()
        self.panel = wx.Panel(self.frame)
        self.ctrl = maskedtimectrl.DateTimeComboCtrl(self.panel)
        self.changes = []
        self.ctrl.Bind(
            maskedtimectrl.EVT_VALUE_CHANGED,
            lambda event: self.changes.append(self.ctrl.GetValue()),
        )

    def test_a_change_is_posted(self):
        self.ctrl.activate_value(datetime.datetime(2026, 9, 30, 9, 30))
        wx.Yield()
        self.assertEqual(1, len(self.changes))

    def test_what_it_posted_goes_with_its_widgets(self):
        # Not a window, it outlives them: a change still pending when
        # its editor closes must not reach the editor
        self.ctrl.activate_value(datetime.datetime(2026, 9, 30, 9, 30))
        self.panel.Destroy()
        wx.Yield()
        self.ctrl.notify_value_changed()
        wx.Yield()
        self.assertEqual([], self.changes)

    def test_it_goes_with_its_widgets(self):
        # Not a window, and the handlers bound on it hold it: nothing
        # else would free it, nor its editor's page
        self.panel.Destroy()
        test.settle()
        self.assertTrue(siplib.isdeleted(self.ctrl))


class DateCheckBoxTest(test.WxTestCase):
    """The suggested date is for a date not set yet; a date that was
    set comes back when its check box is ticked again
    (docs/DATETIME_CONTROLS.md, Sub-Control Stash Model)."""

    own = datetime.datetime(2027, 3, 15, 10, 30)
    suggested = datetime.datetime(2026, 12, 31, 18, 0)

    def create_ctrl(self, value):
        return maskedtimectrl.DateTimeComboCtrl(
            wx.Panel(self.frame), value=value, suggested_value=self.suggested
        )

    def click_check_box(self, ctrl):
        check_box = ctrl.get_check_box()
        check_box.SetValue(not check_box.GetValue())
        event = wx.CommandEvent(wx.EVT_CHECKBOX.typeId, check_box.GetId())
        event.SetEventObject(check_box)
        check_box.ProcessEvent(event)

    def test_a_date_set_comes_back(self):
        ctrl = self.create_ctrl(self.own)
        self.click_check_box(ctrl)
        self.assertIsNone(ctrl.GetDateTime())
        self.click_check_box(ctrl)
        self.assertEqual(self.own, ctrl.GetDateTime())

    def test_a_date_not_set_gets_the_suggested_one(self):
        ctrl = self.create_ctrl(None)
        self.assertIsNone(ctrl.GetDateTime())
        self.click_check_box(ctrl)
        self.assertEqual(self.suggested, ctrl.GetDateTime())

    def test_a_suggested_date_changed_comes_back_as_changed(self):
        ctrl = self.create_ctrl(None)
        self.click_check_box(ctrl)
        ctrl.get_date_ctrl().SetDate(self.own.date())
        ctrl.get_time_ctrl().SetTime(self.own.time())
        self.click_check_box(ctrl)
        self.click_check_box(ctrl)
        self.assertEqual(self.own, ctrl.GetDateTime())

    def test_a_date_set_from_outside_comes_back(self):
        ctrl = self.create_ctrl(None)
        ctrl.SetValue(self.own)
        self.click_check_box(ctrl)
        self.click_check_box(ctrl)
        self.assertEqual(self.own, ctrl.GetDateTime())


class WindowsDateFieldTest(test.WxTestCase):
    """On Windows the date field is the native picker: it shows the
    date format of Preferences, as the lists do (docs/LOCALE.md)."""

    def format_shown(self):
        with mock.patch.object(wx, "Platform", "__WXMSW__"), mock.patch.object(
            maskedtimectrl,
            "get_date_format_from_settings",
            return_value="YMD-",
        ), mock.patch.object(
            maskedtimectrl._NativeDateCtrl, "set_date_format"
        ) as set_date_format:
            maskedtimectrl.DateTimeComboCtrl(wx.Panel(self.frame))
        return [call.args for call in set_date_format.call_args_list]

    def test_an_editor_shows_the_format_of_preferences(self):
        self.assertEqual([("YMD-",)], self.format_shown())

    def test_the_preview_shows_the_format_it_is_given(self):
        with mock.patch.object(
            maskedtimectrl._NativeDateCtrl, "set_date_format"
        ) as set_date_format:
            maskedtimectrl._NativeDateCtrl(self.frame, date_format="DMY.")
        set_date_format.assert_called_once_with("DMY.")


class DateFieldTabTest(test.WxTestCase):
    """Tab leaves the date field on macOS too. The field holds its
    own Tab key; its Navigate() went to the combo box around it, which
    is no tab container on Windows and macOS (generic navigation), so
    the focus stayed. It moves on from the combo box, as wxComboCtrl
    does with Tab (src/common/combocmn.cpp). Windows has its native
    date field instead."""

    def setUp(self):
        super().setUp()
        self.panel = wx.Panel(self.frame)
        self.combo = maskedtimectrl.DateComboCustomCtrl(self.panel)
        self.field = self.combo._date_ctrl
        self.field._focus = self.field._field_list[0]
        self.moves = []
        self.panel.Bind(
            wx.EVT_NAVIGATION_KEY,
            lambda event: self.moves.append(
                (event.GetCurrentFocus(), event.GetDirection())
            ),
        )

    def tab(self, shift=False):
        key = mock.Mock(GetKeyCode=lambda: wx.WXK_TAB, ShiftDown=lambda: shift)
        with test.NavigateAsWindowsAndMac(focus=self.field):
            self.field._on_char(key)

    def test_tab_moves_on_from_the_combo_box(self):
        self.tab()
        self.assertEqual([(self.combo, True)], self.moves)

    def test_shift_tab_moves_back_from_the_combo_box(self):
        self.tab(shift=True)
        self.assertEqual([(self.combo, False)], self.moves)
