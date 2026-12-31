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
from taskcoachlib import gui
from taskcoachlib.domain import task, date


class DummyViewer:
    def __init__(self, presentation):
        self._presentation = presentation
        self._selection = []

    def presentation(self):
        return self._presentation

    def curselection(self):
        return self._selection

    def nr_of_visible_tasks(self):
        return len(self._presentation)


class TaskViewerStatusMessagesTest(test.TestCase):
    def setUp(self):
        super().setUp()
        self.task_list = task.filter.ViewFilter(task.TaskList())
        self.task = task.Task("Task")
        self.viewer = DummyViewer(self.task_list)
        self.status = gui.viewer.task.TaskViewerStatusMessages(self.viewer)
        self.template1 = "Tasks: %d selected, %d visible, %d total"
        self.template2 = (
            "Status: %d overdue, %d late, %d inactive, %d completed"
        )

    # Helper methods

    def assert_messages(
        self,
        selected=0,
        visible=0,
        total=0,
        overdue=0,
        late=0,
        inactive=0,
        completed=0,
    ):
        message1 = self.template1 % (selected, visible, total)
        message2 = self.template2 % (overdue, late, inactive, completed)
        self.assertEqual((message1, message2), self.status())

    def add_active_task(self):
        self.task.set_actual_start_date_time(date.Now())
        self.task_list.append(self.task)

    def add_overdue_task(self):
        self.task.set_due_date_time(date.Now() - date.ONE_HOUR)
        self.task_list.append(self.task)

    def add_inactive_task(self):
        self.task_list.append(self.task)

    def add_completed_task(self):
        self.task.set_completion_date_time(date.Now())
        self.task_list.append(self.task)

    def add_late_task(self):
        self.task.set_planned_start_date_time(date.Yesterday())
        self.task_list.append(self.task)

    def remove_task(self):
        self.task_list.remove(self.task)

    def mark_task_completed(self):
        self.task.set_completion_date_time(date.Now())

    def mark_task_uncompleted(self):
        self.task.set_completion_date_time(date.DateTime())

    def make_task_active(self):
        self.task.set_actual_start_date_time(date.Now())

    def make_task_inactive(self):
        self.task.set_actual_start_date_time(date.DateTime())

    def select_task(self):
        self.viewer._selection = [self.task]

    def hide_completed_tasks(self):
        self.task_list.hide_task_status(task.status.completed)

    def show_completed_tasks(self):
        self.task_list.hide_task_status(task.status.completed, False)

    # Tests

    def test_default_messages(self):
        self.assert_messages()

    def test_add_active_task(self):
        self.add_active_task()
        self.assert_messages(visible=1, total=1)

    def test_add_inactive_task(self):
        self.add_inactive_task()
        self.assert_messages(visible=1, total=1, inactive=1)

    def test_add_overdue_task(self):
        self.add_overdue_task()
        self.assert_messages(visible=1, total=1, inactive=0, overdue=1)

    def test_add_completed_task(self):
        self.add_completed_task()
        self.assert_messages(visible=1, total=1, completed=1)

    def test_add_late_task(self):
        self.add_late_task()
        self.assert_messages(visible=1, late=1, total=1)

    def test_remove_active_task(self):
        self.add_active_task()
        self.remove_task()
        self.assert_messages()

    def test_remove_inactive_task(self):
        self.add_inactive_task()
        self.remove_task()
        self.assert_messages()

    def test_remove_overdue_task(self):
        self.add_overdue_task()
        self.remove_task()
        self.assert_messages()

    def test_remove_completed_task(self):
        self.add_completed_task()
        self.remove_task()
        self.assert_messages()

    def test_mark_inactive_task_completed(self):
        self.add_inactive_task()
        self.mark_task_completed()
        self.assert_messages(visible=1, total=1, completed=1)

    def test_mark_active_task_completed(self):
        self.add_completed_task()
        self.mark_task_completed()
        self.assert_messages(visible=1, total=1, completed=1)

    def test_mark_completed_task_uncompleted(self):
        self.add_completed_task()
        self.mark_task_uncompleted()
        self.assert_messages(visible=1, total=1, inactive=1)

    def test_make_inactive_task_active(self):
        self.add_inactive_task()
        self.make_task_active()
        self.assert_messages(visible=1, total=1)

    def test_make_active_task_inactive(self):
        self.add_active_task()
        self.make_task_inactive()
        self.assert_messages(visible=1, total=1, inactive=1)

    def test_make_completed_task_inactive(self):
        self.add_active_task()
        self.mark_task_completed()
        self.make_task_inactive()
        # Completed tasks are never considered to be inactive:
        self.assert_messages(visible=1, total=1, completed=1)

    def test_make_completed_task_active(self):
        self.add_inactive_task()
        self.mark_task_completed()
        self.make_task_active()
        # Completed tasks are never considered to be inactive:
        self.assert_messages(visible=1, total=1, completed=1)

    def test_total_when_hiding_completed_tasks(self):
        self.add_completed_task()
        self.hide_completed_tasks()
        self.assert_messages(total=1, completed=1)

    def test_total_when_showing_completed_tasks(self):
        self.hide_completed_tasks()
        self.add_completed_task()
        self.show_completed_tasks()
        self.assert_messages(visible=1, total=1, completed=1)

    def test_total_when_hiding_completed_tasks_with_active_task(self):
        self.task_list.append(task.Task(actual_start_date_time=date.Now()))
        self.add_completed_task()
        self.hide_completed_tasks()
        self.assert_messages(visible=1, total=2, completed=1)

    def test_selected_active_task(self):
        self.add_active_task()
        self.select_task()
        self.assert_messages(selected=1, visible=1, total=1)

    def test_selected_inactive_task(self):
        self.add_inactive_task()
        self.select_task()
        self.assert_messages(selected=1, visible=1, total=1, inactive=1)

    def test_selected_completed_task(self):
        self.add_completed_task()
        self.select_task()
        self.assert_messages(selected=1, visible=1, total=1, completed=1)

    def test_selected_overdue_task(self):
        self.add_overdue_task()
        self.select_task()
        self.assert_messages(
            selected=1, visible=1, total=1, overdue=1, inactive=0
        )
