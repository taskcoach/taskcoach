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
from taskcoachlib import patterns
from taskcoachlib.config import settings
from taskcoachlib.domain import task, effort, date


class EffortListTest(test.TestCase):
    def setUp(self):
        self.events = []
        self.task = task.Task()
        self.task_list = task.TaskList()
        self.effort_list = effort.EffortList(self.task_list)
        self.task_list.append(self.task)
        patterns.Publisher().register_observer(
            self.on_event,
            event_type=self.effort_list.add_item_event_type(),
            event_source=self.effort_list,
        )
        patterns.Publisher().register_observer(
            self.on_event,
            event_type=self.effort_list.remove_item_event_type(),
            event_source=self.effort_list,
        )
        self.effort = effort.Effort(
            self.task, date.DateTime(2004, 1, 1), date.DateTime(2004, 1, 2)
        )

    def test_create(self):
        self.assertEqual(0, len(self.effort_list))

    def on_event(self, event):
        self.events.append(event)

    def test_notification_after_append(self):
        self.task.add_effort(self.effort)
        self.assertEqual(self.effort, self.events[0].value())

    def test_append(self):
        self.task.add_effort(self.effort)
        self.assertEqual(1, len(self.effort_list))
        self.assertTrue(self.effort in self.effort_list)

    def test_efforts_of_a_copy_of_a_task_stay_out(self):
        # A copy (same id), such as a merged file's, is another list's
        copy = task.Task(id=self.task.id())
        copy.add_effort(effort.Effort(copy, date.DateTime(2004, 1, 1)))
        self.assertEqual(0, len(self.effort_list))

    def test_notification_after_remove(self):
        self.task.add_effort(self.effort)
        self.task.remove_effort(self.effort)
        self.assertEqual(self.effort, self.events[0].value())

    def test_remove(self):
        self.task.add_effort(self.effort)
        self.task.remove_effort(self.effort)
        self.assertEqual(0, len(self.effort_list))

    def test_append_task_with_effort(self):
        new_task = task.Task()
        new_task.add_effort(effort.Effort(new_task))
        self.task_list.append(new_task)
        self.assertEqual(1, len(self.effort_list))

    def test_create_when_task_list_is_filled(self):
        self.task.add_effort(self.effort)
        effort_list = effort.EffortList(task.TaskList([self.task]))
        self.assertEqual(1, len(effort_list))

    def test_add_effort_to_child(self):
        child = task.Task(parent=self.task)
        self.task_list.append(child)
        child.add_effort(effort.Effort(child))
        self.assertEqual(1, len(self.effort_list))

    def test_max_date_time(self):
        self.assertEqual(None, self.effort_list.max_date_time())

    def test_max_date_time_one_effort(self):
        self.task.add_effort(self.effort)
        self.assertEqual(
            self.effort.get_stop(), self.effort_list.max_date_time()
        )

    def test_max_date_time_one_tracking_effort(self):
        self.task.add_effort(effort.Effort(self.task))
        self.assertEqual(None, self.effort_list.max_date_time())

    def test_max_date_time_two_efforts(self):
        self.task.add_effort(self.effort)
        now = date.DateTime.now()
        self.task.add_effort(effort.Effort(self.task, None, now))
        self.assertEqual(now, self.effort_list.max_date_time())

    def add_stopped(self, subject, stop):
        a_task = task.Task(subject=subject)
        self.task_list.append(a_task)
        a_task.add_effort(
            effort.Effort(a_task, date.DateTime(2004, 1, 1), stop)
        )
        return a_task

    def test_resume_takes_the_tasks_stopped_at_the_last_second(self):
        # As one Stop ends them (docs/EFFORTS.md, Tracking)
        settings.feature.track_several_tasks = True
        last = date.DateTime(2004, 1, 3, 10, 0, 0)
        b = self.add_stopped("B", last)
        a = self.add_stopped("A", last)
        self.add_stopped("C", date.DateTime(2004, 1, 3, 9, 59, 59))
        self.assertEqual([a, b], self.effort_list.tasks_to_resume())

    def test_resume_takes_one_task_with_one_tracked_at_a_time(self):
        # The one started last of those stopped at the last second
        last = date.DateTime(2004, 1, 3, 10, 0, 0)
        for subject, hour in ("A", 8), ("B", 9), ("C", 7):
            each = task.Task(subject)
            self.task_list.append(each)
            each.add_effort(
                effort.Effort(each, date.DateTime(2004, 1, 3, hour), last)
            )
        self.assertEqual(
            ["B"],
            [each.subject() for each in self.effort_list.tasks_to_resume()],
        )

    def test_resume_without_stopped_efforts(self):
        self.task.add_effort(effort.Effort(self.task))
        self.assertEqual([], self.effort_list.tasks_to_resume())

    def test_nr_tracking(self):
        self.assertEqual(0, self.effort_list.nr_being_tracked())

    def test_original_length(self):
        self.assertEqual(0, self.effort_list.original_length())

    def test_remove_items(self):
        self.task.add_effort(self.effort)
        self.effort_list.remove_items([self.effort])
        self.assertEqual(0, len(self.effort_list))
        self.assertEqual(0, len(self.task.efforts()))

    def test_remove_all_items(self):
        self.task.add_effort(self.effort)
        effort2 = effort.Effort(
            self.task, date.DateTime(2005, 1, 1), date.DateTime(2005, 1, 2)
        )
        self.task.add_effort(effort2)
        self.effort_list.remove_items([effort2, self.effort])
        self.assertEqual(0, len(self.effort_list))
        self.assertEqual(0, len(self.task.efforts()))

    def test_extend(self):
        self.effort_list.extend([self.effort])
        self.assertEqual(1, len(self.effort_list))
        self.assertTrue(self.effort in self.effort_list)
        self.assertEqual(1, len(self.task.efforts()))
        self.assertEqual(self.effort, self.task.efforts()[0])

    def test_remove_task_with_effort(self):
        self.task.add_effort(self.effort)
        another_task = task.Task("Another task without effort")
        self.task_list.append(another_task)
        self.assertEqual(1, len(self.effort_list))
        self.task_list.remove(self.task)
        self.assertEqual(0, len(self.effort_list))

    def test_remove_task_without_effort(self):
        self.task.add_effort(self.effort)
        another_task = task.Task("Another task without effort")
        self.task_list.append(another_task)
        self.assertEqual(1, len(self.effort_list))
        self.task_list.remove(another_task)
        self.assertEqual(1, len(self.effort_list))

    def test_change_task(self):
        self.task.add_effort(self.effort)
        another_task = task.Task("Another task without effort")
        self.task_list.append(another_task)
        self.assertEqual(1, len(self.effort_list))
        self.effort.set_task(another_task)
        self.assertEqual(1, len(self.effort_list))
