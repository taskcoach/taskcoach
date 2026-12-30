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

import os
import wx
import test
from integrationtests import mock


class LoadTest(test.TestCase):
    def setUp(self):
        self.filename = "LoadTest.tsk"
        taskfile = open(self.filename, "w")
        taskfile.writelines(["Line 1\n", "Line 2\n"])
        taskfile.close()
        self.error_dialog_called = False
        self.mock_app = mock.App()

        # On MacOS, wx.Yield doesn't seem to be enough, so while
        # running the tests, just short-circuit this:
        self.old_call_after = wx.CallAfter
        wx.CallAfter = lambda func, *args, **kwargs: func(*args, **kwargs)

    def tearDown(self):
        wx.CallAfter = self.old_call_after
        self.mock_app.quit_application()
        for filename in [self.filename, self.filename + ".lock"]:
            if os.path.isfile(filename):
                os.remove(filename)
        mock.App.delete_instance()
        super().tearDown()

    def mock_error_dialog(self, *args, **kwargs):
        self.error_dialog_called = True

    def test_load_invalid_file_does_not_affect_file(self):
        self.mock_app.iocontroller.open(
            self.filename, showerror=self.mock_error_dialog
        )
        lines = open(self.filename, "r").readlines()
        self.assertTrue(self.error_dialog_called)
        self.assertEqual(2, len(lines))
        self.assertEqual("Line 1\n", lines[0])
        self.assertEqual("Line 2\n", lines[1])

    def test_load_non_existing_file_gives_error_message(self):
        self.mock_app.iocontroller.open(
            "I don't exist.tsk",
            showerror=self.mock_error_dialog,
            file_exists=lambda filename: False,
        )
        wx.GetApp().Yield()  # io.open uses wx.CallAfter
        self.assertTrue(self.error_dialog_called)
