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
import wx
from taskcoachlib import gui, persistence, operating_system
from taskcoachlib.domain import attachment, date


class DummyEvent:
    def Skip(self):
        pass


class AttachmentEditorTest(test.WxTestCase):
    def setUp(self):
        super().setUp()
        self.task_file = persistence.TaskFile()
        self.attachment = attachment.FileAttachment("Attachment")
        self.attachments = attachment.AttachmentList()
        self.attachments.append(self.attachment)
        self.editor = gui.dialog.editor.AttachmentEditor(
            self.frame,
            self.attachments,
            self.attachments,
            self.task_file,
        )

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()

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
            "Attachment", self.editor._interior[0]._subject_entry.GetValue()
        )

    def test_edit_subject(self):
        self.set_subject("Done")
        self.assertEqual("Done", self.attachment.subject())

    def test_edit_description(self):
        self.set_description("Description")
        self.assertEqual("Description", self.attachment.description())

    def test_add_note(self):
        viewer = self.editor._interior[1].viewer
        viewer.new_item_command(viewer.presentation()).do()
        self.assertEqual(1, len(self.attachment.notes()))


class MailAttachmentEditorTest(test.WxTestCase):
    """A mail's fields show the mail as it is: only the description
    can change (docs/EMAIL_ATTACHMENTS.md)."""

    def setUp(self):
        super().setUp()
        self.task_file = persistence.TaskFile()
        self.mail = attachment.MailAttachment(
            "mid:1@example.com",
            subject="Quote",
            from_name="Alice",
            from_address="alice@example.com",
            sent_datetime=date.DateTime(2026, 9, 29, 14, 5, 0),
        )
        self.attachments = attachment.AttachmentList([self.mail])
        self.editor = gui.dialog.editor.AttachmentEditor(
            self.frame,
            self.attachments,
            self.attachments,
            self.task_file,
        )
        self.page = self.editor._interior[0]

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()

    def test_the_mail_fields_are_read_only(self):
        entries = (
            self.page._subject_entry,
            self.page._location_entry,
            self.page._from_name_entry,
            self.page._from_address_entry,
        )
        # Drawn as text, not in input boxes
        self.assertEqual(
            ["Quote", "mid:1@example.com", "Alice", "alice@example.com"],
            [entry.GetLabel() for entry in entries],
        )
        for entry in entries:
            self.assertIsInstance(entry, wx.StaticText)

    def test_the_description_can_change(self):
        entries = self.page.entries()
        for name in ("firstEntry", "subject"):
            self.assertIs(self.page._description_entry, entries[name])
        self.page._description_entry.SetValue("Call Alice back")
        self.page._description_sync.on_attribute_edited(DummyEvent())
        self.assertEqual("Call Alice back", self.mail.description())
