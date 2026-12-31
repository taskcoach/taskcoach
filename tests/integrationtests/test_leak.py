"""
Task Coach - Your friendly task manager
Copyright (C) 2013 Task Coach developers <developers@taskcoach.org>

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
from integrationtests import mock
from taskcoachlib.domain import date
import gc
import os
import weakref


class LeakTest(test.TestCase):
    def setUp(self):
        self.mock_app = mock.App()
        self.mock_app.add_task()

    def tearDown(self):
        self.mock_app.iocontroller.save_as("Test.tsk")
        os.remove("Test.tsk")
        self.mock_app.quit_application()
        if os.path.isfile("Test.tsk.lock"):
            os.remove("Test.tsk.lock")
        mock.App.delete_instance()
        super().tearDown()

    def test_clear_frees_the_task(self):
        task_ref = weakref.ref(self.mock_app.task)
        del self.mock_app.task
        self.mock_app.task_file.clear()
        # The master loop keeps what changed until its next pass
        self.mock_app.mainwindow._master_scheduler._run_pass(date.Now())
        gc.collect()
        self.assertIsNone(task_ref())
