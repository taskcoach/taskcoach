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

import test
import wx
from taskcoachlib.widgets import tooltip


class ToolTipUnderTest(
    tooltip.ToolTipMixin, wx.Frame
):  # pylint: disable=W0223
    def GetMainWindow(self):
        return self


class DummyToolTipWindow(object):
    def __init__(self, size=(10, 10)):
        self.size = size
        self.rect = None

    def Show(self, *args):
        self.rect = args

    def GetSize(self):
        return self.size


class ToolTipMixinTestCase(test.TestCase):
    def setUp(self):
        self.tooltip_mixin = ToolTipUnderTest(None)

    def test_show_tip(self):
        tip_window = DummyToolTipWindow()
        self.tooltip_mixin.do_show_tip(0, 0, tip_window)
        self.assertEqual((0, 0, 10, 10), tip_window.rect)

    def test_really_big_tip(self):
        width, height = wx.ClientDisplayRect()[2:]
        tip_window = DummyToolTipWindow((2 * width, 2 * height))
        self.tooltip_mixin.do_show_tip(0, 0, tip_window)
        self.assertEqual((5, 5, 2 * width, height - 10), tip_window.rect)

    def test_tip_that_falls_of_bottom_of_screen(self):
        _, display_y, _, height = wx.ClientDisplayRect()
        tip_window = DummyToolTipWindow((10, 100))
        self.tooltip_mixin.do_show_tip(0, height - 10, tip_window)
        self.assertEqual(
            (0, height - 105 + display_y, 10, 100), tip_window.rect
        )


class SimpleToolTipUnderTest(tooltip.SimpleToolTip):
    def _calculate_line_size(self, dc, line):
        """Make sure the unittest doesn't depend on the platform font
        size."""
        return 10, 20


class SimpleToolTipTestCase(test.wxTestCase):
    def setUp(self):
        self.tip = SimpleToolTipUnderTest(self.frame)

    def test_one_short_line(self):
        self.tip.set_data([(None, ["First line"])])
        self.assertEqual([(None, ["First line"])], self.tip.data)

    def test_one_long_line(self):
        self.tip.set_data([(None, ["First line " * 10])])
        self.assertEqual(
            [
                (
                    None,
                    [("First line " * 7).strip(), ("First line " * 3).strip()],
                )
            ],
            self.tip.data,
        )

    def test_calculate_size(self):
        self.tip.set_data([(None, ["First line"])])
        self.assertEqual(wx.Size(16, 27), self.tip._calculate_size())


class MacToolTipTestCase(test.wxTestCase):
    """On macOS the description popup is a borderless frame. It used to
    stay shown, parked past the displays found at startup; a later
    display configuration could move that empty frame on screen as a
    grey box."""

    def make_tooltip(self):
        return tooltip._MacToolTipBase(self.frame)

    def test_starts_hidden(self):
        self.assertFalse(self.make_tooltip().IsShown())

    def test_show_places_and_shows_the_tip(self):
        tip = self.make_tooltip()
        tip.Show(100, 200, 300, 400)
        self.assertTrue(tip.IsShown())
        self.assertEqual(wx.Rect(100, 200, 300, 400), tip.GetRect())

    def test_hide_takes_the_tip_off_the_screen(self):
        # Hidden, not moved: a display change cannot bring it back
        tip = self.make_tooltip()
        tip.Show(100, 200, 300, 400)
        tip.Hide()
        self.assertFalse(tip.IsShown())


class ToolTipAtTheScreenEdgeTest(test.TestCase):
    """A tip shows beside the pointer; near the right or bottom edge of
    the last display that point is on no display, and making
    wx.Display(-1) for it crashed the app (#487)."""

    def test_a_tip_past_the_last_display_shows_on_a_display(self):
        tool_tip = ToolTipUnderTest(None)
        self.addCleanup(tool_tip.Destroy)
        tip_window = DummyToolTipWindow()
        tool_tip.do_show_tip(10**6, 10**6, tip_window)
        x, y, width, height = tip_window.rect
        self.assertNotEqual(
            wx.NOT_FOUND, wx.Display.GetFromPoint(wx.Point(x, y))
        )
