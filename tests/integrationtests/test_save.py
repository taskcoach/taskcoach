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
import test
from integrationtests import mock


class SaveTest(test.TestCase):
    def setUp(self):
        self.filename = "SaveTest.tsk"
        self.filename2 = "SaveTest2.tsk"
        self.mock_app = mock.App()
        self.mock_app.add_tasks()

    def tearDown(self):
        self.mock_app.iocontroller.save()
        self.mock_app.quit_application()
        for filename in [self.filename, self.filename2]:
            for each in [filename, filename + ".lock"]:
                if os.path.isfile(each):
                    os.remove(each)
        mock.App.delete_instance()
        super().tearDown()

    def assert_tasks_loaded(self, nr_tasks):
        self.assertEqual(nr_tasks, len(self.mock_app.task_file.tasks()))

    def test_save(self):
        self.mock_app.iocontroller.save_as(self.filename)
        self.mock_app.iocontroller.open(self.filename)
        self.assert_tasks_loaded(2)

    def test_save_selection_child(self):
        self.mock_app.iocontroller.save_as(self.filename)
        self.mock_app.iocontroller.save_selection(
            [self.mock_app.child], self.filename2
        )
        self.mock_app.iocontroller.close()
        self.mock_app.iocontroller.open(self.filename2)
        self.assert_tasks_loaded(1)

    def test_save_selection_parent(self):
        self.mock_app.iocontroller.save_as(self.filename)
        self.mock_app.iocontroller.save_selection(
            [self.mock_app.parent], self.filename2
        )
        self.mock_app.iocontroller.close()
        self.mock_app.iocontroller.open(self.filename2)
        self.assert_tasks_loaded(2)

    def test_save_and_merge(self):
        mock_app_2 = mock.App()
        mock_app_2.add_tasks()
        mock_app_2.iocontroller.save_as(self.filename2)
        self.mock_app.iocontroller.merge(self.filename2)
        self.assert_tasks_loaded(4)
        self.mock_app.iocontroller.save_as(self.filename)
        mock_app_2.quit_application()
