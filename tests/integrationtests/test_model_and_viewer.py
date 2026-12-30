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
from integrationtests import mock
from taskcoachlib.domain import task, category


class TaskViewerAndCategoryFilterIntegrationTestFixture(test.WxTestCase):
    def setUp(self):
        super().setUp()
        self.app = mock.App()
        parent = task.Task("parent")
        child = task.Task("child")
        parent.add_child(child)
        self.category = category.Category("category")
        self.app.mainwindow.task_file.categories().append(self.category)
        self.app.mainwindow.task_file.tasks().extend([parent, child])
        child.add_category(self.category)
        self.category.set_filtered()
        self.task_viewer = self.app.mainwindow.viewer[0]

    def tearDown(self):
        mock.App.delete_instance()
        super().tearDown()


class TaskListViewerAndCategoryFilterIntegrationTest(
    TaskViewerAndCategoryFilterIntegrationTestFixture
):

    def test_filter_on_category_child_does_hide_parent(self):
        self.task_viewer.options.treemode = False
        self.assertEqual(1, self.task_viewer.widget.GetItemCount())


class TaskTreeViewerAndCategoryFilterIntegrationTest(
    TaskViewerAndCategoryFilterIntegrationTestFixture
):

    def test_filter_on_category_child_does_not_hide_parent(self):
        self.task_viewer.options.treemode = True
        self.task_viewer.expand_all()
        self.assertEqual(2, self.task_viewer.widget.GetItemCount())
