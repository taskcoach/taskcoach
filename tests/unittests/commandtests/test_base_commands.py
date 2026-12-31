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

from taskcoachlib import command
from taskcoachlib.domain import task
from .command_test_case import CommandTestCase


class DeleteCommandTest(CommandTestCase):
    def setUp(self):
        super().setUp()
        self.item = task.Task()
        self.items = self.task_file.tasks()
        self.items.append(self.item)

    def delete_item(self, items=None):
        delete = command.DeleteCommand(self.items, items or [])
        delete.do()

    def test_delete_item_without_selection(self):
        self.delete_item()
        self.assert_do_undo_redo(
            lambda: self.assertEqual([self.item], self.items)
        )

    def test_delete_item_with_selection(self):
        self.delete_item([self.item])
        self.assert_do_undo_redo(
            lambda: self.assertEqual([], self.items),
            lambda: self.assertEqual([self.item], self.items),
        )

    def test_items_are_not_new(self):
        self.assertFalse(command.DeleteCommand(self.items, []).items_are_new())


class EditSubjectTestCase(CommandTestCase):
    ItemClass = task.Task
    ContainerClass = task.TaskList

    def setUp(self):
        super().setUp()
        self.item1 = self.ItemClass(subject="item1")
        self.item2 = self.ItemClass(subject="item2")
        self.container = self.ContainerClass([self.item1, self.item2])

    def edit_subject(self, new_subject, *items):
        edit_subject_command = command.EditSubjectCommand(
            self.container, items, new_value=new_subject
        )
        edit_subject_command.do()

    def test_edit_subject(self):
        self.edit_subject("new", self.item1)
        self.assert_do_undo_redo(
            lambda: self.assertEqual("new", self.item1.subject()),
            lambda: self.assertEqual("item1", self.item1.subject()),
        )

    def test_edit_multiple_subjects(self):
        self.edit_subject("new", self.item1, self.item2)
        self.assert_do_undo_redo(
            lambda: self.assertEqual(
                "newnew", self.item1.subject() + self.item2.subject()
            ),
            lambda: self.assertEqual(
                "item1item2", self.item1.subject() + self.item2.subject()
            ),
        )

    def test_items_are_not_new(self):
        self.assertFalse(
            command.EditSubjectCommand(
                self.container, [], new_value="New subject"
            ).items_are_new()
        )

    def test_modification_date_time(self):
        original = self.item1.modification_date_time()
        self.edit_subject("new", self.item1)
        changed = self.item1.modification_date_time()
        self.assertTrue(original < changed)
        self.assert_do_undo_redo(
            lambda: self.assertEqual(
                changed, self.item1.modification_date_time()
            ),
            lambda: self.assertEqual(
                original, self.item1.modification_date_time()
            ),
        )


class EditDescriptionTestCase(CommandTestCase):
    ItemClass = task.Task
    ContainerClass = task.TaskList

    def setUp(self):
        super().setUp()
        self.item1 = self.ItemClass(description="item1")
        self.item2 = self.ItemClass(description="item2")
        self.container = self.ContainerClass([self.item1, self.item2])

    def edit_description(self, new_description, *items):
        edit_subject = command.EditDescriptionCommand(
            self.container, items, new_value=new_description
        )
        edit_subject.do()

    def test_edit_subject(self):
        self.edit_description("new", self.item1)
        self.assert_do_undo_redo(
            lambda: self.assertEqual("new", self.item1.description()),
            lambda: self.assertEqual("item1", self.item1.description()),
        )

    def test_edit_multiple_descriptions(self):
        self.edit_description("new", self.item1, self.item2)
        self.assert_do_undo_redo(
            lambda: self.assertEqual(
                "newnew", self.item1.description() + self.item2.description()
            ),
            lambda: self.assertEqual(
                "item1item2",
                self.item1.description() + self.item2.description(),
            ),
        )

    def test_items_are_not_new(self):
        self.assertFalse(
            command.EditDescriptionCommand(
                self.container, [], new_value="New description"
            ).items_are_new()
        )

    def test_modification_date_time(self):
        original = self.item1.modification_date_time()
        self.edit_description("new", self.item1)
        changed = self.item1.modification_date_time()
        self.assertTrue(original < changed)
        self.assert_do_undo_redo(
            lambda: self.assertEqual(
                changed, self.item1.modification_date_time()
            ),
            lambda: self.assertEqual(
                original, self.item1.modification_date_time()
            ),
        )
