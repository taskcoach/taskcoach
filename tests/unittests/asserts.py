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

import re

_START_TAG = re.compile(r'<([\w:]+)((?:\s+[\w:]+="[^"]*")+)(\s*/?)>')


def sorted_attributes(xml):
    """Sort each start tag's attributes: the expected fragments were
    written for Python 2, whose ElementTree sorted them."""

    def sort(match):
        attributes = re.findall(r'\s+[\w:]+="[^"]*"', match.group(2))
        return "<%s%s%s>" % (
            match.group(1),
            "".join(sorted(attributes)),
            match.group(3),
        )

    return _START_TAG.sub(sort, xml)


class TaskListAssertsMixin:
    def assert_task_list(self, expected):
        self.assert_equal_lists(expected, self.task_list)
        self.assert_all_children_in_task_list()

    def assert_all_children_in_task_list(self):
        for task in self.task_list:
            for child in task.children():
                self.assertTrue(child in self.task_list)

    def assert_empty_task_list(self):
        self.assertFalse(self.task_list)


class EffortListAssertsMixin:
    def assert_effort_list(self, expected):
        self.assert_equal_lists(expected, self.effort_list)


class NoteContainerAssertsMixin:
    def assert_note_container(self, expected):
        for note in expected:
            self.assertTrue(note in self.note_container)
        for note in self.note_container:
            self.assertTrue(note in expected)


def assert_copied_stop(test_case, stop1, stop2):
    """The same stop, or one tracked and its copy stopped: a copy never
    tracks (docs/EFFORTS.md, Tracking)."""
    if stop1 is None or stop2 is None:
        test_case.assertNotEqual(stop1 is None, stop2 is None)
    else:
        test_case.assertEqual(stop1, stop2)


class EffortAssertsMixin:
    def assert_equal_efforts(self, effort1, effort2):
        """An effort and its copy."""
        self.assertEqual(effort1.task(), effort2.task())
        self.assertEqual(effort1.get_start(), effort2.get_start())
        assert_copied_stop(self, effort1.get_stop(), effort2.get_stop())
        self.assertEqual(effort1.description(), effort2.description())


class TaskAssertsMixin:
    def fail_unless_parent_and_child(self, parent, child):
        self.assertTrue(child in parent.children())
        self.assertTrue(child.parent() == parent)

    def assert_task_copy(self, orig, copy):
        self.assertFalse(orig == copy)
        self.assertEqual(orig.subject(), copy.subject())
        self.assertEqual(orig.description(), copy.description())
        self.assertEqual(
            orig.planned_start_date_time(), copy.planned_start_date_time()
        )
        self.assertEqual(orig.due_date_time(), copy.due_date_time())
        self.assertEqual(
            orig.actual_start_date_time(), copy.actual_start_date_time()
        )
        self.assertEqual(
            orig.completion_date_time(), copy.completion_date_time()
        )
        self.assertEqual(orig.recurrence(), copy.recurrence())
        self.assertEqual(orig.budget(), copy.budget())
        if orig.parent():
            self.assertFalse(copy in orig.parent().children())
        self.assertFalse(orig.id() == copy.id())
        self.assertEqual(orig.categories(), copy.categories())
        self.assertEqual(orig.priority(), copy.priority())
        self.assertEqual(orig.fixed_fee(), copy.fixed_fee())
        self.assertEqual(orig.hourly_fee(), copy.hourly_fee())
        # Copies are new attachments (equality is by id): compare
        # locations
        self.assertEqual(
            [each.location() for each in orig.attachments()],
            [each.location() for each in copy.attachments()],
        )
        self.assertEqual(orig.reminder(), copy.reminder())
        self.assertEqual(
            orig.should_mark_completed_when_all_children_completed(),
            copy.should_mark_completed_when_all_children_completed(),
        )
        self.assertEqual(len(orig.children()), len(copy.children()))
        for orig_child, copy_child in zip(orig.children(), copy.children()):
            self.assert_task_copy(orig_child, copy_child)
        for orig_effort, copy_effort in zip(orig.efforts(), copy.efforts()):
            self.assert_effort_copy(orig_effort, copy_effort)

    def assert_effort_copy(self, orig, copy):
        self.assertFalse(orig.id() == copy.id())
        self.assertFalse(orig.task() == copy.task())
        self.assertEqual(orig.get_start(), copy.get_start())
        assert_copied_stop(self, orig.get_stop(), copy.get_stop())
        self.assertEqual(orig.description(), copy.description())


class CommandAssertsMixin:
    def assert_history_and_future(self, expected_history, expected_future):
        from taskcoachlib import patterns

        # A step is named after the command that started it
        commands = patterns.CommandHistory()
        self.assertEqual(
            [str(each) for each in expected_history],
            [str(step) for step in commands.get_history()],
        )
        self.assertEqual(
            [str(each) for each in expected_future],
            [str(step) for step in commands.get_future()],
        )

    def assert_do_undo_redo(self, assert_done, assert_undone=None):
        if not assert_undone:
            assert_undone = assert_done
        assert_done()
        self.undo()
        assert_undone()
        self.redo()
        assert_done()


class Mixin(
    CommandAssertsMixin,
    TaskAssertsMixin,
    EffortAssertsMixin,
    TaskListAssertsMixin,
    EffortListAssertsMixin,
    NoteContainerAssertsMixin,
):
    pass
