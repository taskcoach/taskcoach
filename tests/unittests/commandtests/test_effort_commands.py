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

from unittests import asserts
from .command_test_case import CommandTestCase
from taskcoachlib import command
from taskcoachlib.domain import task, effort, date


class EffortCommandTestCase(CommandTestCase, asserts.CommandAssertsMixin):
    def setUp(self):
        super().setUp()
        self.task_list = self.task_file.tasks()
        self.effort_list = self.task_file.efforts()
        self.original_task = task.Task()
        self.task_list.append(self.original_task)
        self.original_stop = date.DateTime.now()
        self.original_start = self.original_stop - date.ONE_HOUR
        self.effort = effort.Effort(
            self.original_task, self.original_start, self.original_stop
        )
        self.original_task.add_effort(self.effort)


class NewEffortCommandTest(EffortCommandTestCase):
    def test_new_effort(self):
        new_effort_command = command.NewEffortCommand(
            self.effort_list, [self.original_task]
        )
        new_effort_command.do()
        new_effort = new_effort_command.efforts[0]
        self.assert_do_undo_redo(
            lambda: self.assertTrue(
                new_effort in self.original_task.efforts()
            ),
            lambda: self.assertEqual(
                [self.effort], self.original_task.efforts()
            ),
        )

    def test_adding_new_effort_sets_actual_start_date_time_of_task(self):
        new_task = task.Task()
        self.task_list.append(new_task)
        new_effort_command = command.NewEffortCommand(
            self.effort_list, [new_task]
        )
        new_effort_command.do()
        new_effort = new_effort_command.efforts[0]
        self.assert_do_undo_redo(
            lambda: self.assertEqual(
                new_effort.get_start(), new_task.actual_start_date_time()
            ),
            lambda: self.assertEqual(
                date.DateTime(), new_task.actual_start_date_time()
            ),
        )

    def test_new_effort_when_user_edits_task(self):
        second_task = task.Task()
        self.task_list.append(second_task)
        new_effort_command = command.NewEffortCommand(
            self.effort_list, [self.original_task]
        )
        new_effort_command.do()
        new_effort = new_effort_command.efforts[0]
        # The effort editor moves it: a step of its own
        command.EditTaskCommand(None, [new_effort], new_value=second_task).do()
        self.assert_do_undo_redo(
            lambda: self.assertTrue(
                new_effort in second_task.efforts()
                and new_effort not in self.original_task.efforts()
            ),
            lambda: self.assertTrue(
                new_effort in self.original_task.efforts()
                and new_effort not in second_task.efforts()
            ),
        )
        self.undo()
        self.undo()
        self.assertTrue(
            new_effort not in second_task.efforts()
            and new_effort not in self.original_task.efforts()
        )


class StartAndStopEffortCommandTest(EffortCommandTestCase):
    def setUp(self):
        super().setUp()
        self.start = command.StartEffortCommand(
            self.task_list, [self.original_task]
        )
        self.start.do()
        self.task2 = task.Task()

    def test_start(self):
        self.assert_do_undo_redo(
            lambda: self.assertTrue(self.original_task.is_being_tracked()),
            lambda: self.assertFalse(self.original_task.is_being_tracked()),
        )

    def test_stop(self):
        stop = command.StopEffortCommand(self.effort_list)
        stop.do()
        self.assert_do_undo_redo(
            lambda: self.assertFalse(self.original_task.is_being_tracked()),
            lambda: self.assertTrue(self.original_task.is_being_tracked()),
        )

    def test_start_keeps_the_others_tracked(self):
        # Several tasks track at once (docs/EFFORTS.md, Tracking)
        start = command.StartEffortCommand(self.task_list, [self.task2])
        start.do()
        self.assert_do_undo_redo(
            lambda: self.assertTrue(
                self.original_task.is_being_tracked()
                and self.task2.is_being_tracked()
            ),
            lambda: self.assertTrue(
                self.original_task.is_being_tracked()
                and not self.task2.is_being_tracked()
            ),
        )

    def test_stop_of_given_efforts_ends_only_those(self):
        command.StartEffortCommand(self.task_list, [self.task2]).do()
        stop = command.StopEffortCommand(
            self.effort_list, self.task2.active_efforts()
        )
        stop.do()
        self.assert_do_undo_redo(
            lambda: self.assertTrue(
                self.original_task.is_being_tracked()
                and not self.task2.is_being_tracked()
            ),
            lambda: self.assertTrue(self.task2.is_being_tracked()),
        )

    def test_start_tracking_inactive_task_sets_actual_start_date(self):
        start = command.StartEffortCommand(self.task_list, [self.task2])
        start.do()
        now = date.Now()
        self.assert_do_undo_redo(
            lambda: self.assertTrue(
                now - date.ONE_SECOND
                <= self.task2.actual_start_date_time()
                < now + date.ONE_SECOND
            ),
            lambda: self.assertEqual(
                date.DateTime(), self.task2.actual_start_date_time()
            ),
        )

    def test_start_tracking_inactive_task_with_future_actual_start_date(self):
        future_start_date_time = date.Tomorrow()
        self.task2.set_actual_start_date_time(future_start_date_time)
        start = command.StartEffortCommand(self.task_list, [self.task2])
        start.do()
        now = date.Now()
        self.assert_do_undo_redo(
            lambda: self.assertTrue(
                now - date.ONE_SECOND
                <= self.task2.actual_start_date_time()
                < now + date.ONE_SECOND
            ),
            lambda: self.assertEqual(
                future_start_date_time, self.task2.actual_start_date_time()
            ),
        )


class EditEffortStartDateTimeCommandTest(EffortCommandTestCase):
    def test_new_start_date_time(self):
        old_start = self.effort.get_start()
        new_start = date.DateTime(2000, 1, 1)
        edit = command.EditEffortStartDateTimeCommand(
            self.effort_list, [self.effort], new_value=new_start
        )
        edit.do()
        self.assert_do_undo_redo(
            lambda: self.assertEqual(new_start, self.effort.get_start()),
            lambda: self.assertEqual(old_start, self.effort.get_start()),
        )

    def test_new_start_date_time_sets_actual_start_of_task(self):
        old_start = self.effort.task().actual_start_date_time()
        new_start = date.DateTime(2000, 1, 1)
        edit = command.EditEffortStartDateTimeCommand(
            self.effort_list, [self.effort], new_value=new_start
        )
        edit.do()
        self.assert_do_undo_redo(
            lambda: self.assertEqual(
                new_start, self.effort.task().actual_start_date_time()
            ),
            lambda: self.assertEqual(
                old_start, self.effort.task().actual_start_date_time()
            ),
        )


class EditEffortStopDateTimeCommandTest(EffortCommandTestCase):
    def test_new_stop_date_time(self):
        old_stop = self.effort.get_stop()
        new_stop = old_stop + date.ONE_HOUR
        edit = command.EditEffortStopDateTimeCommand(
            self.effort_list, [self.effort], new_value=new_stop
        )
        edit.do()
        self.assert_do_undo_redo(
            lambda: self.assertEqual(new_stop, self.effort.get_stop()),
            lambda: self.assertEqual(old_stop, self.effort.get_stop()),
        )
