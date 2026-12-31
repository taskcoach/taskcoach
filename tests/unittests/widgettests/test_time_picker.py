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
from taskcoachlib.config import settings
from taskcoachlib.tools import working_day
from taskcoachlib.widgets import maskedtimectrl


class TimePickerTestCase(test.WxTestCase):
    def setUp(self):
        super().setUp()
        settings.view.efforthourstart = 8
        settings.view.efforthourend = 18
        settings.view.efforthourend_endofday = False

    def ctrl(self, time_format="24", seconds=None):
        ctrl = maskedtimectrl.TimeComboCtrl(
            self.frame,
            hours=14,
            minutes=37,
            seconds=seconds,
            time_format=time_format,
        )
        # As opening it does, without its window
        ctrl._popup.OnPopup()
        return ctrl

    @staticmethod
    def press(window, key_code):
        window._on_char(
            mock.Mock(GetKeyCode=lambda: key_code, ShiftDown=lambda: False)
        )


class TimePickerTest(TimePickerTestCase):
    """One list of whole times for the time field, AM and PM in it
    (docs/DATETIME_CONTROLS.md, The Time Picker)."""

    def texts(self, ctrl):
        return [ctrl.fields().text_of(each) for each in ctrl._popup._times]

    def test_it_has_the_whole_day_in_half_hours(self):
        texts = self.texts(self.ctrl("24"))
        self.assertEqual(48, len(texts))
        self.assertEqual(["00:00", "00:30", "01:00"], texts[:3])
        self.assertEqual("23:30", texts[-1])

    def test_the_12_hour_format_has_am_and_pm_in_each_time(self):
        texts = self.texts(self.ctrl("12"))
        self.assertEqual(
            ["12:00 AM", "8:00 AM", "12:00 PM", "6:00 PM", "11:30 PM"],
            [texts[index] for index in (0, 16, 24, 36, 47)],
        )

    def test_it_opens_on_the_last_half_hour_before_the_time(self):
        popup = self.ctrl()._popup
        self.assertEqual(
            datetime.time(14, 30), popup._times[popup._highlighted]
        )

    def test_a_choice_sets_the_whole_time(self):
        for time_format in ("24", "12"):
            for seconds in (None, 25):
                ctrl = self.ctrl(time_format, seconds)
                self.press(ctrl._popup, wx.WXK_DOWN)
                self.press(ctrl._popup, wx.WXK_RETURN)
                self.assertEqual(datetime.time(15, 0), ctrl.GetTime())

    def test_a_click_chooses_the_time_under_it(self):
        ctrl = self.ctrl()
        popup = ctrl._popup
        cell = popup._cell(19, popup._cell_size(wx.ClientDC(popup._panel)))
        popup._on_left_up(
            mock.Mock(GetPosition=lambda: cell.Position + wx.Point(3, 3))
        )
        self.assertEqual(datetime.time(9, 30), ctrl.GetTime())

    def test_the_arrows_stop_at_the_ends_of_the_day(self):
        popup = self.ctrl()._popup
        for key_code, times, index in (
            (wx.WXK_UP, 60, 0),
            (wx.WXK_LEFT, 1, 0),
            (wx.WXK_DOWN, 60, 47),
            (wx.WXK_RIGHT, 1, 47),
        ):
            for _ in range(times):
                self.press(popup, key_code)
            self.assertEqual(index, popup._highlighted)

    def test_typing_goes_on_in_the_field(self):
        ctrl = self.ctrl()
        ctrl.fields()._focus = ctrl.fields()._field_list[0]
        self.press(ctrl._popup, ord("9"))
        self.assertEqual(datetime.time(9, 37), ctrl.GetTime())

    def test_escape_keeps_the_time(self):
        ctrl = self.ctrl()
        self.press(ctrl._popup, wx.WXK_DOWN)
        self.press(ctrl._popup, wx.WXK_ESCAPE)
        self.assertEqual(datetime.time(14, 37), ctrl.GetTime())

    def test_the_date_and_time_control_has_it(self):
        ctrl = maskedtimectrl.DateTimeComboCtrl(
            wx.Panel(self.frame), show_seconds=True
        )
        time_ctrl = ctrl.get_time_ctrl()
        self.assertIsInstance(time_ctrl, maskedtimectrl.TimeComboCtrl)
        self.assertIn("second", time_ctrl.fields()._fields)
        self.assertFalse(ctrl.has_open_popup())
        with mock.patch.object(time_ctrl, "IsPopupShown", return_value=True):
            self.assertTrue(ctrl.has_open_popup())


class WorkingDayTest(TimePickerTestCase):
    """Home and End in a time field enter the working day's start and
    end (Preferences > Features)."""

    def test_home_and_end_enter_them(self):
        for time_format in ("24", "12"):
            ctrl = self.ctrl(time_format)
            self.press(ctrl.fields(), wx.WXK_HOME)
            self.assertEqual(datetime.time(8), ctrl.GetTime())
            self.press(ctrl.fields(), wx.WXK_END)
            self.assertEqual(datetime.time(18), ctrl.GetTime())

    def test_not_in_a_field_that_cannot_be_changed(self):
        ctrl = self.ctrl()
        ctrl.SetReadOnly()
        self.press(ctrl.fields(), wx.WXK_HOME)
        self.assertEqual(datetime.time(14, 37), ctrl.GetTime())

    def test_they_go_to_them_in_the_picker(self):
        ctrl = self.ctrl()
        for key_code, hour in ((wx.WXK_HOME, 8), (wx.WXK_END, 18)):
            self.press(ctrl._popup, key_code)
            self.assertEqual(
                datetime.time(hour),
                ctrl._popup._times[ctrl._popup._highlighted],
            )
        self.assertEqual(datetime.time(14, 37), ctrl.GetTime())

    def test_a_day_that_ends_at_the_end_of_day(self):
        settings.view.efforthourend_endofday = True
        self.assertEqual(datetime.time(23, 59, 59), working_day.end())
        ctrl = self.ctrl(seconds=0)
        self.press(ctrl.fields(), wx.WXK_END)
        self.assertEqual(datetime.time(23, 59, 59), ctrl.GetTime())

    def test_24_is_how_older_versions_said_end_of_day(self):
        settings.view.efforthourend = 24
        self.assertEqual(datetime.time(23, 59, 59), working_day.end())
