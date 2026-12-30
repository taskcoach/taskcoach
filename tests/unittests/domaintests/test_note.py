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
from taskcoachlib.domain import note, base


class NoteTest(test.TestCase):
    def setUp(self):
        self.note = note.Note()
        self.child = note.Note()
        self.events = []

    def on_event(self, event):
        self.events.append(event)

    def test_default_subject(self):
        self.assertEqual("", self.note.subject())

    def test_given_subject(self):
        a_note = note.Note(subject="Note")
        self.assertEqual("Note", a_note.subject())

    def test_set_subject(self):
        self.note.set_subject("Note")
        self.assertEqual("Note", self.note.subject())

    def test_subject_change_notification(self):
        patterns.Publisher().register_observer(
            self.on_event, self.note.subject_changed_event_type()
        )
        self.note.set_subject("Note")
        self.assertEqual(
            patterns.Event(
                self.note.subject_changed_event_type(), self.note, "Note"
            ),
            self.events[0],
        )

    def test_default_description(self):
        self.assertEqual("", self.note.description())

    def test_given_description(self):
        a_note = note.Note(description="Description")
        self.assertEqual("Description", a_note.description())

    def test_set_description(self):
        self.note.set_description("Description")
        self.assertEqual("Description", self.note.description())

    def test_description_change_notification(self):
        patterns.Publisher().register_observer(
            self.on_event, self.note.description_changed_event_type()
        )
        self.note.set_description("Description")
        self.assertEqual(
            patterns.Event(
                self.note.description_changed_event_type(),
                self.note,
                "Description",
            ),
            self.events[0],
        )

    def test_add_child(self):
        self.note.add_child(self.child)
        self.assertEqual([self.child], self.note.children())

    def test_remove_child(self):
        self.note.add_child(self.child)
        self.note.remove_child(self.child)
        self.assertEqual([], self.note.children())

    def test_add_child_notification(self):
        patterns.Publisher().register_observer(
            self.on_event, note.Note.add_child_event_type()
        )
        self.note.add_child(self.child)
        self.assertEqual(
            patterns.Event(
                note.Note.add_child_event_type(), self.note, self.child
            ),
            self.events[0],
        )

    def test_remove_child_notification(self):
        patterns.Publisher().register_observer(
            self.on_event, note.Note.remove_child_event_type()
        )
        self.note.add_child(self.child)
        self.note.remove_child(self.child)
        self.assertEqual(
            patterns.Event(
                note.Note.remove_child_event_type(), self.note, self.child
            ),
            self.events[0],
        )

    def test_new_child(self):
        child = self.note.new_child(subject="child")
        self.assertEqual("child", child.subject())


class NoteOwnerUnderTest(note.NoteOwner, base.Object):
    pass


class NoteOwnerTest(test.TestCase):
    def setUp(self):
        self.note = note.Note(subject="Note")
        self.note_owner = NoteOwnerUnderTest()
        self.events = []

    def on_event(self, event):
        self.events.append(event)

    def register_observer(self):
        patterns.Publisher().register_observer(
            self.on_event, NoteOwnerUnderTest.notes_changed_event_type()
        )

    def test_add_note(self):
        self.note_owner.add_note(self.note)
        self.assertEqual([self.note], self.note_owner.notes())

    def test_add_notes(self):
        self.note_owner.add_notes(self.note)
        self.assertEqual([self.note], self.note_owner.notes())

    def test_add_note_notification(self):
        self.register_observer()
        self.note_owner.add_note(self.note)
        self.assertEqual(
            patterns.Event(
                NoteOwnerUnderTest.notes_changed_event_type(),
                self.note_owner,
                self.note,
            ),
            self.events[0],
        )

    def test_remove_note(self):
        self.note_owner.add_note(self.note)
        self.note_owner.remove_note(self.note)
        self.assertFalse(self.note_owner.notes())

    def test_remove_notes(self):
        self.note_owner.add_note(self.note)
        self.note_owner.remove_notes(self.note)
        self.assertFalse(self.note_owner.notes())

    def test_remove_note_notification(self):
        self.note_owner.add_note(self.note)
        self.register_observer()
        self.note_owner.remove_note(self.note)
        self.assertEqual(
            [
                patterns.Event(
                    NoteOwnerUnderTest.notes_changed_event_type(),
                    self.note_owner,
                    self.note,
                )
            ],
            self.events,
        )

    def test_initialize_notes_via_constructor(self):
        note_owner = NoteOwnerUnderTest(notes=[self.note])
        self.assertEqual([self.note], note_owner.notes())

    def test_copy(self):
        self.note_owner.add_note(self.note)
        copy = NoteOwnerUnderTest(**self.note_owner.__getcopystate__())
        self.assertNotEqual(copy.notes()[0].id(), self.note.id())
        self.assertEqual(copy.notes()[0].subject(), self.note.subject())

    def test_copy_note_owner_with_note_with_sub_note(self):
        child = note.Note(subject="child")
        self.note.add_child(child)
        self.note_owner.add_note(self.note)
        copy = NoteOwnerUnderTest(**self.note_owner.__getcopystate__())
        child_copy = copy.notes()[0].children()[0]
        self.assertNotEqual(child_copy.id(), child.id())
        self.assertEqual(child_copy.subject(), child.subject())
