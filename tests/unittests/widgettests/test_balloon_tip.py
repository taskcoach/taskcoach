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
from taskcoachlib import gui, persistence
from taskcoachlib.widgets import balloontip


class Host(balloontip.BalloonTipManager, wx.Frame):
    def add_balloon_tip(self, name, target, **kwargs):
        if name == "test":  # Not the view's own
            super().add_balloon_tip(target, **kwargs)


class BalloonTipOfAClosedViewTest(test.WxTestCase):
    """A hint balloon goes with the view it points into: left on screen,
    it asked the view's emptied toolbar where to be."""

    def setUp(self):
        super().setUp()
        self.host = Host(None, size=(400, 300))
        self.addCleanup(self.host.Destroy)
        self.host.Show()
        self.task_file = persistence.TaskFile()
        self.addCleanup(self.task_file.stop)
        self.addCleanup(self.task_file.close)
        self.viewer = gui.viewer.TaskViewer(self.host, self.task_file)
        self.other = wx.Panel(self.host)

    def tips(self):
        test.settle()
        return [
            each
            for each in wx.GetTopLevelWindows()
            if isinstance(each, balloontip.BalloonTip)
            and not each.IsBeingDeleted()
        ]

    def shown(self):
        return [each.target() for each in self.tips()]

    def test_a_view_closed_at_once_asks_its_toolbar_nothing(self):
        asked = []
        self.viewer.detach()
        self.viewer.toolbar.get_tool_id_by_command = asked.append
        test.settle()
        self.assertEqual([], asked)

    def test_it_closes_and_the_next_one_shows(self):
        toolbar = self.viewer.toolbar
        self.host.add_balloon_tip("test", toolbar, message="of the view")
        self.host.add_balloon_tip("test", self.other, message="of the window")
        self.assertEqual([toolbar], self.shown())
        self.viewer.detach()
        self.assertEqual([self.other], self.shown())

    def test_one_that_waits_never_shows(self):
        self.host.add_balloon_tip("test", self.other, message="of the window")
        self.host.add_balloon_tip(
            "test", self.viewer.toolbar, message="of the view"
        )
        self.viewer.detach()
        [tip] = self.tips()
        tip.do_close(None)
        self.assertEqual([], self.shown())
