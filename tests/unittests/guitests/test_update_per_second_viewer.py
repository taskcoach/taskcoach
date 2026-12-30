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

from taskcoachlib import gui, persistence
from taskcoachlib.domain import base, task, effort, category
from taskcoachlib.config import settings
import test


class MockWidget:
    def __init__(self):
        self.refreshed_items = set()

    def RefreshItems(self, *items):
        self.refreshed_items.update(set(items))

    def toggle_auto_resizing(self, *args, **kwargs):
        pass

    def curselection(self):
        return []


class UpdatePerSecondViewerTestsMixin:
    def setUp(self):
        super().setUp()
        settings.set("taskviewer", "columns", ["timeSpent"])
        self.task_file = persistence.TaskFile()
        self.task_list = task.sorter.Sorter(
            self.task_file.tasks(), sort_by="dueDateTime"
        )
        self.update_viewer = self.create_update_viewer()
        self.tracked_task = task.Task(subject="tracked")
        self.tracked_effort = effort.Effort(self.tracked_task)
        self.tracked_task.add_effort(self.tracked_effort)
        self.task_list.append(self.tracked_task)

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()

    def create_update_viewer(self):
        return self.ListViewerClass(self.frame, self.task_file)

    def test_clock_notification_results_in_refreshed_item(self):
        self.update_viewer.widget = MockWidget()
        self.update_viewer.second_refresher.refresh_items(
            self.update_viewer.second_refresher.currently_tracked_items()
        )
        using_task_viewer = self.ListViewerClass != gui.viewer.EffortViewer
        expected = (
            self.tracked_task if using_task_viewer else self.tracked_effort
        )
        self.assertEqual(
            set([expected]), self.update_viewer.widget.refreshed_items
        )

    def test_clock_notification_refreshes_only_tracked_items(
        self,
    ):
        self.task_list.append(task.Task("not tracked"))
        self.update_viewer.widget = MockWidget()
        self.update_viewer.second_refresher.refresh_items(
            self.update_viewer.second_refresher.currently_tracked_items()
        )
        self.assertEqual(1, len(self.update_viewer.widget.refreshed_items))

    def test_stop_tracking_removes_viewer_from_clock_observers(self):
        self.tracked_task.stop_tracking()
        self.assertFalse(
            self.update_viewer.second_refresher.is_clock_started()
        )

    def test_stop_tracking_refreshes_tracked_items(self):
        self.update_viewer.widget = MockWidget()
        self.tracked_task.stop_tracking()
        self.assertEqual(1, len(self.update_viewer.widget.refreshed_items))

    def test_removing_tracked_child_and_parent_stops_clock_observing(
        self,
    ):
        parent = task.Task()
        self.task_list.append(parent)
        parent.add_child(self.tracked_task)
        self.task_list.remove(parent)
        self.assertFalse(
            self.update_viewer.second_refresher.is_clock_started()
        )

    def test_create_viewer_with_tracked_items_starts_the_clock(self):
        self.create_update_viewer()
        self.assertTrue(self.update_viewer.second_refresher.is_clock_started())

    def test_viewer_does_not_react_to_add_events_from_other_containers(self):
        categories = base.filter.SearchFilter(category.CategoryList())
        try:
            categories.append(category.Category("Test"))
        except AttributeError:
            self.fail(
                "Adding a category shouldn't affect the UpdatePerSecondViewer."
            )

    def test_viewer_does_not_react_to_remove_events_from_other_containers(
        self,
    ):
        categories = base.filter.SearchFilter(category.CategoryList())
        categories.append(category.Category("Test"))
        try:
            categories.clear()
        except AttributeError:
            self.fail(
                "Removing a category shouldn't affect the "
                "UpdatePerSecondViewer."
            )


class TaskListViewerUpdatePerSecondViewerTest(
    UpdatePerSecondViewerTestsMixin, test.WxTestCase
):
    ListViewerClass = gui.viewer.TaskViewer


class SquareTaskViewerUpdatePerSecondViewerTest(
    UpdatePerSecondViewerTestsMixin, test.WxTestCase
):
    ListViewerClass = gui.viewer.SquareTaskViewer


class EffortListViewerUpdatePerSecondTest(
    UpdatePerSecondViewerTestsMixin, test.WxTestCase
):
    ListViewerClass = gui.viewer.EffortViewer
