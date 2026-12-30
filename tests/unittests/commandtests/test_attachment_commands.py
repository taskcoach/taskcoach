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
from taskcoachlib.domain import attachment, task, note, category
from .command_test_case import CommandTestCase


class AddAttachmentTestsMixin:
    def add_attachment(self, selected_items=None):
        self.attachment = attachment.FileAttachment("attachment")
        add_attachment_command = command.AddAttachmentCommand(
            self.container, selected_items or [], attachments=[self.attachment]
        )
        add_attachment_command.do()

    def test_add_one_attachment_to_one_item(self):
        self.add_attachment([self.item1])
        self.assert_do_undo_redo(
            lambda: self.assertEqual(
                [self.attachment], self.item1.attachments()
            ),
            lambda: self.assertEqual([], self.item1.attachments()),
        )

    def test_add_one_attachment_to_two_items(self):
        self.add_attachment([self.item1, self.item2])
        self.assert_do_undo_redo(
            lambda: self.assertTrue(
                [self.attachment]
                == self.item1.attachments()
                == self.item2.attachments()
            ),
            lambda: self.assertTrue(
                [] == self.item1.attachments() == self.item2.attachments()
            ),
        )


class AddAttachmentTestCase(CommandTestCase):
    ItemClass = ContainerClass = lambda subject: "Subclass responsibility"

    def setUp(self):
        super().setUp()
        self.item1 = self.ItemClass(subject="item1")
        self.item2 = self.ItemClass(subject="item2")
        self.container = self.ContainerClass([self.item1, self.item2])


class AddAttachmentCommandWithTasksTest(
    AddAttachmentTestCase, AddAttachmentTestsMixin
):
    ItemClass = task.Task
    ContainerClass = task.TaskList


class AddAttachmentCommandWithNotesTest(
    AddAttachmentTestCase, AddAttachmentTestsMixin
):
    ItemClass = note.Note
    ContainerClass = note.NoteContainer


class AddAttachmentCommandWithCategoriesTest(
    AddAttachmentTestCase, AddAttachmentTestsMixin
):
    ItemClass = category.Category
    ContainerClass = category.CategoryList
