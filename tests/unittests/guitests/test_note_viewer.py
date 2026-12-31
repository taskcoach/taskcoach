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
from taskcoachlib import command, gui, persistence
from taskcoachlib.gui.icons import image_list_cache
from taskcoachlib.domain import note, attachment, category
from taskcoachlib.config import settings


class NoteViewerTest(test.WxTestCase):
    def setUp(self):
        super().setUp()
        self.task_file = persistence.TaskFile()
        self.note = note.Note()
        self.task_file.notes().append(self.note)
        self.viewer = gui.viewer.NoteViewer(
            self.frame,
            self.task_file,
            notes_to_show=self.task_file.notes(),
        )

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()

    def first_item(self):
        widget = self.viewer.widget
        return widget.GetFirstChild(widget.GetRootItem())[0]

    def first_item_text(self, column=0):
        return self.viewer.widget.GetItemText(self.first_item(), column)

    def first_item_icon(self, column=0):
        return self.viewer.widget.GetItemImage(
            self.first_item(), column=column
        )

    def test_local_note_viewer_for_item_without_notes(self):
        local_viewer = gui.viewer.NoteViewer(
            self.frame,
            self.task_file,
            notes_to_show=note.NoteContainer(),
        )
        self.assertFalse(local_viewer.presentation())

    def test_the_editor_pastes_every_note(self):
        owner = category.Category("owner")
        local_viewer = gui.dialog.editor.LocalNoteViewer(
            self.frame, self.task_file, owner=owner
        )
        copied = [note.Note(subject="a"), note.Note(subject="b")]
        command.Clipboard().put(copied, self.task_file.notes())
        self.addCleanup(command.Clipboard().clear)
        local_viewer.paste_item_command().do()
        self.assertEqual(
            ["a", "b"], [each.subject() for each in owner.notes()]
        )

    def test_show_description_column(self):
        self.note.set_description("Description")
        self.viewer.show_column_by_name("description")
        self.assertEqual("Description", self.first_item_text(column=1))

    def test_show_categories_column(self):
        new_category = category.Category("Category")
        self.task_file.categories().append(new_category)
        self.note.add_category(new_category)
        self.viewer.show_column_by_name("categories")
        self.assertEqual("Category", self.first_item_text(column=3))

    def test_show_attachment_column(self):
        self.note.add_attachments(attachment.FileAttachment("whatever"))
        self.assertEqual(
            image_list_cache.get_index("nuvola_status_mail-attachment"),
            self.first_item_icon(column=2),
        )

    def test_filter_on_all_categories(self):
        cat1 = category.Category("category 1")
        cat2 = category.Category("category 2")
        self.note.add_category(cat1)
        self.task_file.categories().extend([cat1, cat2])
        cat1.set_filtered(True)
        cat2.set_filtered(True)
        self.assertEqual(1, self.viewer.size())
        settings.set("view", "categoryfiltermatchall", True)
        self.assertEqual(0, self.viewer.size())

    def test_filter_on_any_category(self):
        cat1 = category.Category("category 1")
        cat2 = category.Category("category 2")
        self.note.add_category(cat1)
        self.task_file.categories().extend([cat1, cat2])
        cat1.set_filtered(True)
        cat2.set_filtered(True)
        self.assertEqual(1, self.viewer.size())
        settings.set("view", "categoryfiltermatchall", False)
        self.assertEqual(1, self.viewer.size())
