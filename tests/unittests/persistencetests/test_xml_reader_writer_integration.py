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

import io
import wx
import test
from taskcoachlib import persistence
from taskcoachlib.domain import task, category, effort, date, note, attachment


class IntegrationTestCase(test.TestCase):
    def setUp(self):
        self.fd = io.BytesIO()  # The app writes UTF-8 bytes (SafeWriteFile)
        self.fd.name = "testfile.tsk"
        self.writer = persistence.XMLWriter(self.fd)
        self.task_list = task.TaskList()
        self.categories = category.CategoryList()
        self.notes = note.NoteContainer()
        self.fill_containers()
        tasks, categories, notes = self.read_and_write()
        self.tasks_written_and_read = task.TaskList(tasks)
        self.categories_written_and_read = category.CategoryList(categories)
        self.notes_written_and_read = note.NoteContainer(notes)

    def fill_containers(self):
        pass

    def read_and_write(self):
        self.fd.seek(0)
        self.writer.write(
            self.task_list,
            self.categories,
            self.notes,
        )
        # The app reads the file back as text (TaskFile._open_for_read)
        written = io.BytesIO(self.fd.getvalue())
        written.name = self.fd.name
        return persistence.XMLReader(
            io.TextIOWrapper(written, encoding="utf-8")
        ).read()


class IntegrationTestEmptyList(IntegrationTestCase):
    def test_empty_task_list(self):
        self.assertEqual([], self.tasks_written_and_read)

    def test_no_categories(self):
        self.assertEqual([], self.categories_written_and_read)


class IntegrationTest(IntegrationTestCase):
    def fill_containers(self):
        self.description = "Description\nLine 2"
        self.task = task.Task(
            subject="Subject",
            description=self.description,
            planned_start_date_time=date.Yesterday(),
            due_date_time=date.Tomorrow(),
            actual_start_date_time=date.Now() - date.TimeDelta(hours=4),
            completion_date_time=date.Yesterday(),
            budget=date.ONE_HOUR,
            priority=4,
            hourly_fee=100.5,
            fixed_fee=1000,
            recurrence=date.Recurrence(
                "weekly",
                maximum=10,
                count=5,
                amount=2,
                stop_datetime=date.Now(),
            ),
            reminder=date.DateTime(2004, 1, 1),
            fg_color=wx.BLUE,
            bg_color=wx.RED,
            font=wx.NORMAL_FONT,
            expanded_contexts=["viewer1"],
            icon="icon",
            percentage_complete=67,
            should_mark_completed_when_all_children_completed=True,
        )
        self.child = task.Task()
        self.task.add_child(self.child)
        self.grand_child = task.Task()
        self.child.add_child(self.grand_child)
        self.task.add_effort(
            effort.Effort(
                self.task,
                start=date.DateTime(2004, 1, 1),
                stop=date.DateTime(2004, 1, 2),
                description=self.description,
            )
        )
        self.category = category.Category(
            "test",
            [self.task],
            filtered=True,
            description="Description",
            exclusive_subcategories=True,
        )
        self.categories.append(self.category)
        self.task.add_attachments(
            attachment.FileAttachment("/home/frank/whatever.txt")
        )
        self.task.add_note(note.Note(subject="Task note"))
        self.task2 = task.Task("Task 2", priority=-1954)
        self.task_list.extend([self.task, self.task2])
        self.note = note.Note(
            subject="Note",
            description="Description",
            children=[note.Note(subject="Child")],
        )
        self.notes.append(self.note)
        self.note.add_category(self.category)
        self.task.set_modification_datetime(
            date.DateTime(2012, 1, 1, 10, 9, 8)
        )

    def get_task_written_and_read(self, target_id):
        return [
            task
            for task in self.tasks_written_and_read
            if task.id() == target_id
        ][0]

    def assert_attribute_written_and_read(self, a_task, attribute):
        task_written_and_read = self.get_task_written_and_read(a_task.id())
        self.assertEqual(
            getattr(a_task, attribute)(),
            getattr(task_written_and_read, attribute)(),
        )

    def assert_contained_domain_objects_written_and_read(
        self, a_task, attribute
    ):
        task_written_and_read = self.get_task_written_and_read(a_task.id())
        self.assertEqual(
            [obj.id() for obj in getattr(a_task, attribute)()],
            [obj.id() for obj in getattr(task_written_and_read, attribute)()],
        )

    def test_creation_date_time(self):
        self.assert_attribute_written_and_read(self.task, "creation_date_time")

    def test_modification_date_time(self):
        self.assert_attribute_written_and_read(
            self.task, "modification_date_time"
        )

    def test_subject(self):
        self.assert_attribute_written_and_read(self.task, "subject")

    def test_description(self):
        self.assert_attribute_written_and_read(self.task, "description")

    def test_foreground_color(self):
        self.assert_attribute_written_and_read(self.task, "foreground_color")

    def test_background_color(self):
        self.assert_attribute_written_and_read(self.task, "background_color")

    def test_font(self):
        self.assert_attribute_written_and_read(self.task, "font")

    def test_icon(self):
        self.assert_attribute_written_and_read(self.task, "icon_id")

    def test_expansion_state(self):
        self.assert_attribute_written_and_read(self.task, "is_expanded")

    def test_planned_start_date_time(self):
        self.assert_attribute_written_and_read(
            self.task, "planned_start_date_time"
        )

    def test_due_date_time(self):
        self.assert_attribute_written_and_read(self.task, "due_date_time")

    def test_actual_start_date_time(self):
        self.assert_attribute_written_and_read(
            self.task, "actual_start_date_time"
        )

    def test_completion_date_time(self):
        self.assert_attribute_written_and_read(
            self.task, "completion_date_time"
        )

    def test_percentage_complete(self):
        self.assert_attribute_written_and_read(
            self.task, "percentage_complete"
        )

    def test_budget(self):
        self.assert_attribute_written_and_read(self.task, "budget")

    def test_budget_more_than_24_hour(self):
        self.task.set_budget(date.TimeDelta(hours=25))
        self.tasks_written_and_read = task.TaskList(self.read_and_write()[0])
        self.assert_attribute_written_and_read(self.task, "budget")

    def test_effort(self):
        self.assert_attribute_written_and_read(self.task, "time_spent")

    def test_effort_description(self):
        self.assertEqual(
            self.task.efforts()[0].description(),
            self.get_task_written_and_read(self.task.id())
            .efforts()[0]
            .description(),
        )

    def test_children(self):
        self.assertEqual(
            len(self.task.children()),
            len(self.get_task_written_and_read(self.task.id()).children()),
        )

    def test_grand_children(self):
        self.assertEqual(
            len(self.task.children(recursive=True)),
            len(
                self.get_task_written_and_read(self.task.id()).children(
                    recursive=True
                )
            ),
        )

    def test_category(self):
        categorizables = list(self.categories_written_and_read)[0].members()
        categorizable_ids = set([item.id() for item in categorizables])
        self.assertEqual(
            set([self.task.id(), self.note.id()]), categorizable_ids
        )

    def test_filtered_category(self):
        self.assertTrue(
            list(self.categories_written_and_read)[0].is_filtered()
        )

    def test_exclusive_subcategories(self):
        self.assertTrue(
            list(self.categories_written_and_read)[
                0
            ].has_exclusive_subcategories()
        )

    def test_priority(self):
        self.assert_attribute_written_and_read(self.task, "priority")

    def test_negative_priority(self):
        self.assert_attribute_written_and_read(self.task2, "priority")

    def test_hourly_fee(self):
        self.assert_attribute_written_and_read(self.task, "hourly_fee")

    def test_fixed_fee(self):
        self.assert_attribute_written_and_read(self.task, "fixed_fee")

    def test_reminder(self):
        self.assert_attribute_written_and_read(self.task, "reminder")

    def test_no_reminder(self):
        self.assert_attribute_written_and_read(self.task2, "reminder")

    def test_mark_completed_when_all_children_completed_setting_true(self):
        self.assert_attribute_written_and_read(
            self.task, "should_mark_completed_when_all_children_completed"
        )

    def test_mark_completed_when_all_children_completed_setting_none(self):
        self.assert_attribute_written_and_read(
            self.task2, "should_mark_completed_when_all_children_completed"
        )

    def test_attachment(self):
        self.assert_attribute_written_and_read(self.task, "attachments")

    def test_recurrence(self):
        self.assert_attribute_written_and_read(self.task, "recurrence")

    def test_note(self):
        self.assertEqual(len(self.notes), len(self.notes_written_and_read))

    def test_root_note(self):
        self.assertEqual(
            self.notes.root_items()[0].subject(),
            self.notes_written_and_read.root_items()[0].subject(),
        )

    def test_child_note(self):
        self.assertEqual(
            self.notes.root_items()[0].children()[0].subject(),
            self.notes_written_and_read.root_items()[0]
            .children()[0]
            .subject(),
        )

    def test_category_description(self):
        self.assertEqual(
            list(self.categories)[0].description(),
            list(self.categories_written_and_read)[0].description(),
        )

    def test_note_id(self):
        self.assertEqual(
            self.notes.root_items()[0].id(),
            self.notes_written_and_read.root_items()[0].id(),
        )

    def test_category_id(self):
        self.assertEqual(
            self.category.id(), list(self.categories_written_and_read)[0].id()
        )

    def test_note_with_category(self):
        self.assertTrue(
            self.notes_written_and_read.root_items()[0]
            in list(self.categories_written_and_read)[0].members()
        )

    def test_task_note(self):
        self.assert_contained_domain_objects_written_and_read(
            self.task, "notes"
        )
