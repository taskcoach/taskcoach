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

import wx
import test
from taskcoachlib import gui, persistence, operating_system, render
from taskcoachlib.domain import category, attachment


class DummyEvent:
    def Skip(self):
        pass


class CategoryEditorTest(test.WxTestCase):
    def setUp(self):
        super().setUp()
        self.task_file = persistence.TaskFile()
        self.categories = self.task_file.categories()
        self.categories.extend(self.create_categories())
        self.editor = gui.dialog.editor.CategoryEditor(
            self.frame,
            list(self.categories),
            self.categories,
            self.task_file,
        )

    def tearDown(self):
        # CategoryEditor uses CallAfter for setting the focus, make sure
        # those calls are dealt with, otherwise they'll turn up in other
        # tests
        if operating_system.is_gtk():
            wx.Yield()
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()

    def create_categories(self):
        self.category = category.Category("Category to edit")
        self.attachment = attachment.FileAttachment("some attachment")
        self.category.add_attachments(self.attachment)
        return [self.category]

    def set_subject(self, new_subject):
        page = self.editor._interior[0]
        page._subject_entry.SetFocus()
        page._subject_entry.SetValue(new_subject)
        if operating_system.is_gtk():
            page._subject_sync.on_attribute_edited(DummyEvent())
        else:
            page._description_entry.SetFocus()

    def set_description(self, new_description):
        page = self.editor._interior[0]
        page._description_entry.SetFocus()
        page._description_entry.SetValue(new_description)
        if operating_system.is_gtk():
            page._description_sync.on_attribute_edited(DummyEvent())
        else:
            page._subject_entry.SetFocus()

    def test_create(self):
        self.assertEqual(
            "Category to edit",
            self.editor._interior[0]._subject_entry.GetValue(),
        )

    def test_edit_subject(self):
        self.set_subject("Done")
        self.assertEqual("Done", self.category.subject())

    def test_edit_description(self):
        self.set_description("Description")
        self.assertEqual("Description", self.category.description())

    def test_add_attachment(self):
        self.editor._interior[2].viewer.on_drop_files(
            self.category, ["filename"]
        )
        self.assertTrue(
            "filename"
            in [att.location() for att in self.category.attachments()]
        )
        self.assertTrue(
            "filename"
            in [att.subject() for att in self.category.attachments()]
        )

    def test_remove_attachment(self):
        self.editor._interior[2].viewer.select(self.category.attachments())
        self.editor._interior[2].viewer.delete_item_command().do()
        self.assertEqual([], self.category.attachments())

    def test_edit_mutual_exclusive_subcategories(self):
        self.editor._interior[0]._exclusive_subcategories_check_box.SetValue(
            True
        )
        self.editor._interior[
            0
        ]._exclusive_subcategories_sync.on_attribute_edited(DummyEvent())
        self.assertTrue(self.category.has_exclusive_subcategories())

    def test_style_priority_edit_shows_the_new_modification_date(self):
        page = self.editor._interior[0]
        page._style_priority_entry.SetValue(3)
        page._style_priority_sync.on_attribute_edited(DummyEvent())
        self.assertEqual(3, self.category.style_priority())
        self.assertEqual(
            render.date_time(
                self.category.modification_date_time(), human_readable=True
            ),
            page._modification_text_entry.GetLabel(),
        )

    def test_add_note(self):
        viewer = self.editor._interior[1].viewer
        viewer.new_item_command(viewer.presentation()).do()
        self.assertEqual(1, len(self.category.notes()))
