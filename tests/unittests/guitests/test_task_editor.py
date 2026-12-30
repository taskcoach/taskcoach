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

from taskcoachlib import command, gui, operating_system
from taskcoachlib import patterns, persistence
from taskcoachlib.config import settings
from taskcoachlib.domain import task, effort, date, note, attachment
from taskcoachlib.gui import uicommand
from taskcoachlib.tools import wxhelper
from unittest import mock
from unittests import dummy
import test
import wx


class TaskEditorSetterMixin:
    def set_subject(self, new_subject):
        page = self.editor._interior[0]
        page._subject_entry.SetFocus()
        page._subject_entry.SetValue(new_subject)
        return page

    def set_description(self, new_description):
        page = self.editor._interior[0]
        page._description_entry.SetFocus()
        page._description_entry.SetValue(new_description)
        return page

    def set_planned_start_date_time(self, date_time):
        self.set_date_time("planned_start_date_time", date_time)

    def set_due_date_time(self, date_time):
        self.set_date_time("due_date_time", date_time)

    def set_actual_start_date_time(self, date_time):
        self.set_date_time("actual_start_date_time", date_time)

    def set_completion_date_time(self, date_time):
        self.set_date_time("completion_date_time", date_time)

    def set_reminder(self, date_time):
        self.set_date_time("reminder_date_time", date_time)

    def set_date_time(self, name, date_time):
        """The user's edit of a date field on the Dates page."""
        page = self.editor._interior[1]
        getattr(page, "_%s_combo" % name).SetValue(date_time)
        getattr(page, "_%s_sync" % name).on_attribute_edited(dummy.Event())

    def set_recurrence(self, new_recurrence):
        recurrence_entry = self.editor._interior[1]._recurrence_entry
        recurrence_entry.SetValue(new_recurrence)
        recurrence_entry.on_recurrence_edited()
        wx.YieldIfNeeded()


class TaskEditorBySettingFocusMixin(TaskEditorSetterMixin):
    def set_subject(self, new_subject):
        page = super().set_subject(new_subject)
        if operating_system.is_gtk():
            page._subject_sync.on_attribute_edited(dummy.Event())
        else:
            page._description_entry.SetFocus()

    def set_description(self, new_description):
        page = super().set_description(new_description)
        if operating_system.is_gtk():
            page._description_sync.on_attribute_edited(dummy.Event())
        else:
            page._subject_entry.SetFocus()


class TaskEditorTestCase(test.WxTestCase):
    editor_class = gui.dialog.editor.TaskEditor

    def setUp(self):
        super().setUp()
        self.today = date.Now()
        self.tomorrow = self.today + date.ONE_DAY
        self.yesterday = self.today - date.ONE_DAY
        self.task_file = persistence.TaskFile()
        self.task_list = self.task_file.tasks()
        self.task_list.extend(self.create_tasks())
        self.editor = self.editor_class(
            self.frame,
            self.get_items(),
            self.task_list,
            self.task_file,
        )

    def tearDown(self):
        # TaskEditor uses CallAfter for setting the focus, make sure
        # those calls are dealt with, otherwise they'll turn up in other
        # tests
        if operating_system.is_gtk():
            wx.Yield()
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()

    def create_tasks(self):
        raise NotImplementedError

    def get_items(self):
        raise NotImplementedError


class EditorDisplayTest(TaskEditorTestCase):
    """Does the editor display the task data correctly when opened?"""

    def get_items(self):
        return [self.task]

    def create_tasks(self):
        self.task = task.Task("Task to edit")
        self.stop_datetime = date.DateTime(2012, 12, 12, 12, 12)
        self.task.set_recurrence(
            date.Recurrence(
                "daily", amount=1, stop_datetime=self.stop_datetime
            )
        )
        return [self.task]

    def test_subject(self):
        self.assertEqual(
            "Task to edit", self.editor._interior[0]._subject_entry.GetValue()
        )

    def test_due_date_time(self):
        self.assertEqual(
            date.DateTime(),
            self.editor._interior[1]._due_date_time_combo.GetValue(),
        )

    def test_actual_start_date_time(self):
        self.assertEqual(
            date.DateTime(),
            self.editor._interior[1]._actual_start_date_time_combo.GetValue(),
        )

    def test_recurrence_unit(self):
        choice = self.editor._interior[
            1
        ]._recurrence_entry._recurrence_period_entry
        self.assertEqual("Daily", choice.GetString(choice.GetSelection()))

    def test_recurrence_frequency(self):
        freq = self.editor._interior[
            1
        ]._recurrence_entry._recurrence_frequency_entry
        self.assertEqual(1, freq.GetValue())

    def test_recurrence_stop_date_time(self):
        stop = self.editor._interior[
            1
        ]._recurrence_entry._recurrence_stop_date_time_combo
        self.assertEqual(self.stop_datetime, stop.GetValue())


class EditorFirstSizeTest(TaskEditorTestCase):
    """The editor fits its largest page, so that each page shows whole
    when first opened, and may then shrink (P91)."""

    def get_items(self):
        return [self.task]

    def create_tasks(self):
        self.task = task.Task("Task to edit")
        return [self.task]

    def test_each_page_fits_in_the_editor(self):
        book = self.editor._interior
        client = self.editor.GetClientSize()
        for page in book:
            width, height = page.GetSizer().GetMinSize()
            self.assertGreaterEqual(client.width, width, page.page_name)
            self.assertGreaterEqual(
                client.height, height + book.GetTabCtrlHeight(), page.page_name
            )

    def test_the_editor_may_shrink_below_its_pages(self):
        self.assertEqual(wx.DefaultSize, self.editor._interior.GetMinSize())


class EditorLayoutTest(TaskEditorTestCase):
    """The tabs as the user arranged them come back in the next editor
    of the same kind (P93)."""

    def get_items(self):
        return [self.task]

    def create_tasks(self):
        self.task = task.Task("Task to edit")
        return [self.task]

    def tab_groups(self, editor):
        manager = editor._interior.GetAuiManager()
        return [pane for pane in manager.GetAllPanes() if pane.name != "dummy"]

    def test_a_split_comes_back(self):
        book = self.editor._interior
        section = book.settings_section()
        self.addCleanup(settings.set, section, "perspective", "")
        book.Split(book.get_page_index("notes"), wx.RIGHT)
        self.assertEqual(2, len(self.tab_groups(self.editor)))
        self.editor.Close()
        test.settle()
        self.editor = self.editor_class(
            self.frame, [self.task], self.task_list, self.task_file
        )
        self.assertEqual(2, len(self.tab_groups(self.editor)))

    def test_split_tabs_are_laid_out_before_the_editor_shows(self):
        # Its first frame shows both tab groups and their pages: the
        # layouts queued while it was built change nothing left
        book = self.editor._interior
        self.addCleanup(
            settings.set, book.settings_section(), "perspective", ""
        )
        book.Split(book.get_page_index("notes"), wx.RIGHT)
        self.editor.Close()
        test.settle()
        self.editor = self.editor_class(
            self.frame, [self.task], self.task_list, self.task_file
        )

        def geometry():
            return [
                (window.GetPosition(), window.GetSize(), window.IsShown())
                for window in wxhelper.descendants(self.editor._interior)
            ]

        before = geometry()
        test.settle()
        self.assertEqual(2, len(self.tab_groups(self.editor)))
        self.assertEqual(before, geometry())

    def saved_tabs(self):
        """The tabs the editor saves when closed, as they are."""
        self.section = self.editor._interior.settings_section()
        self.addCleanup(settings.set, self.section, "perspective", "")
        self.editor.Close()
        test.settle()
        return settings.get(self.section, "perspective")

    def reopen(self, saved_tabs):
        """The pages a new editor shows no tab for, the given tabs
        saved. Focus elsewhere first, as on a double click in the
        task list: AGW focuses the tab bar of a page it selects, and
        a page with none stopped the editor half built."""
        if self.editor:
            self.editor.Close()
            test.settle()
        settings.set(self.section, "perspective", saved_tabs)
        other = wx.TextCtrl(self.frame)
        self.frame.Show()
        self.addCleanup(self.frame.Hide)
        other.SetFocus()
        test.settle()
        self.editor = self.editor_class(
            self.frame, [self.task], self.task_list, self.task_file
        )
        book = self.editor._interior
        return [
            book[index].page_name
            for index in range(book.GetPageCount())
            if book.FindTab(book.GetPage(index))[0] is None
        ]

    def unreadable(self, saved):
        """Saved tabs AGW cannot read whole: it takes every tab off
        before it reads them, so these left pages with no tab."""
        tabs, frames = saved.split("@", 1)
        name, numbers = tabs.split("=", 1)
        rest = ",".join(number.lstrip("+") for number in numbers.split(","))
        rest = rest.split(",", 1)[1]
        return {
            "not tabs": "x",
            "no frames": tabs,
            "an empty tab number": "%s=+0,,%s@%s" % (name, rest, frames),
            "a page missing": "%s=+0,%s@%s"
            % (name, rest.rsplit(",", 1)[0], frames),
            "a page past the last": "%s=+0,%s,99@%s" % (name, rest, frames),
            # A settings file cut short: AGW read the last part for ever
            "cut short": saved[:-1],
        }

    def test_saved_tabs_come_back_whole(self):
        self.assertEqual([], self.reopen(self.saved_tabs()))

    def test_unreadable_saved_tabs_open_the_default_ones(self):
        for case, saved_tabs in self.unreadable(self.saved_tabs()).items():
            with self.subTest(case=case), test.TimeLimit(20):
                self.assertEqual([], self.reopen(saved_tabs))

    def test_unreadable_saved_tabs_are_forgotten(self):
        self.saved_tabs()
        self.reopen("x")
        self.assertNotEqual("x", settings.get(self.section, "perspective"))


class EditorBuildFailureTest(test.WxTestCase):
    """An editor that fails while it is built closes at once and says
    so. Hidden, it stayed subscribed to its items with half-made
    pages, and the user saw nothing."""

    def setUp(self):
        super().setUp()
        self.task_file = persistence.TaskFile()
        self.task = task.Task("task")
        self.task_file.tasks().append(self.task)
        broken = mock.patch.object(
            gui.dialog.editor.TaskAppearancePage,
            "__init__",
            side_effect=RuntimeError("a page broke"),
        )
        self.message = mock.patch("wx.MessageBox").start()
        self.addCleanup(mock.patch.stopall)
        broken.start()
        self.before = set(wx.GetTopLevelWindows())
        with self.assertRaises(RuntimeError):
            gui.dialog.editor.TaskEditor(
                self.frame, [self.task], self.task_file.tasks(), self.task_file
            )
        test.settle()

    def tearDown(self):
        self.task_file.close()
        self.task_file.stop()
        super().tearDown()

    def test_the_user_is_told(self):
        self.message.assert_called_once()
        self.assertIn("a page broke", self.message.call_args[0][0])

    def test_no_editor_is_left(self):
        self.assertEqual(set(), set(wx.GetTopLevelWindows()) - self.before)

    def test_its_pages_hear_no_more_of_the_item(self):
        self.task.set_subject("changed")  # An error here fails the test
        test.settle()


class EditTaskTestMixin:
    def get_items(self):
        return [self.task]

    def create_tasks(self):
        self.task = task.Task("Task to edit")
        self.attachment = attachment.FileAttachment("some attachment")
        self.task.add_attachments(self.attachment)
        return [self.task]

    def test_edit_subject(self):
        self.set_subject("Done")
        self.assertEqual("Done", self.task.subject())

    def test_edit_description(self):
        self.set_description("Description")
        self.assertEqual("Description", self.task.description())

    def test_set_planned_start_date_time(self):
        self.set_planned_start_date_time(self.tomorrow)
        self.assertAlmostEqual(
            self.tomorrow.toordinal(),
            self.task.planned_start_date_time().toordinal(),
            places=2,
        )

    def test_set_due_date_time(self):
        self.set_due_date_time(self.tomorrow)
        self.assertAlmostEqual(
            self.tomorrow.toordinal(),
            self.task.due_date_time().toordinal(),
            places=2,
        )

    def test_set_actual_start_date_time(self):
        self.set_actual_start_date_time(self.tomorrow)
        self.assertAlmostEqual(
            self.tomorrow.toordinal(),
            self.task.actual_start_date_time().toordinal(),
            places=2,
        )

    def test_set_completion_date_time(self):
        self.set_completion_date_time(self.tomorrow)
        self.assertAlmostEqual(
            self.tomorrow.toordinal(),
            self.task.completion_date_time().toordinal(),
            places=2,
        )

    def test_set_uncompleted(self):
        self.set_completion_date_time(date.Now())
        self.set_completion_date_time(date.DateTime())
        self.assertEqual(date.DateTime(), self.task.completion_date_time())

    def test_set_reminder(self):
        reminder_date_time = date.DateTime(2005, 1, 1)
        self.set_reminder(reminder_date_time)
        self.assertEqual(reminder_date_time, self.task.reminder())

    def test_set_recurrence(self):
        self.set_recurrence(date.Recurrence("weekly"))
        self.assertEqual("weekly", self.task.recurrence().unit)

    def test_set_daily_recurrence(self):
        self.set_recurrence(date.Recurrence("daily", amount=1))
        self.assertEqual("daily", self.task.recurrence().unit)
        self.assertEqual(1, self.task.recurrence().amount)

    def test_set_yearly_recurrence(self):
        self.set_recurrence(date.Recurrence("yearly"))
        self.assertEqual("yearly", self.task.recurrence().unit)

    def test_set_max_recurrence(self):
        self.set_recurrence(date.Recurrence("weekly", maximum=10))
        self.assertEqual(10, self.task.recurrence().max)

    def test_set_recurrence_stop_date_time(self):
        stop = date.DateTime(2012, 3, 4, 10, 0)
        self.set_recurrence(date.Recurrence("weekly", stop_datetime=stop))
        self.assertEqual(stop, self.task.recurrence().stop_datetime)

    def test_set_recurrence_frequency(self):
        self.set_recurrence(date.Recurrence("weekly", amount=3))
        self.assertEqual(3, self.task.recurrence().amount)

    def test_set_recurrence_same_weekday(self):
        self.set_recurrence(date.Recurrence("monthly", same_weekday=True))
        self.assertTrue(self.task.recurrence().same_weekday)

    def test_priority(self):
        self.editor._interior[0]._priority_entry.SetValue(45)
        self.assertEqual(
            45, self.editor._interior[0]._priority_entry.GetValue()
        )

    def test_set_negative_priority(self):
        self.editor._interior[0]._priority_entry.SetValue(-1)
        self.editor._interior[0]._priority_sync.on_attribute_edited(
            dummy.Event()
        )
        self.assertEqual(-1, self.task.priority())

    def test_set_hourly_fee(self):
        self.editor._interior[5]._hourly_fee_entry.SetValue(100)
        self.editor._interior[5]._hourly_fee_sync.on_attribute_edited(
            dummy.Event()
        )
        self.assertEqual(100, self.task.hourly_fee())

    def test_set_fixed_fee(self):
        self.editor._interior[5]._fixed_fee_entry.SetValue(100.5)
        self.editor._interior[5]._fixed_fee_sync.on_attribute_edited(
            dummy.Event()
        )
        self.assertEqual(100.5, self.task.fixed_fee())

    def test_behavior_mark_completed(self):
        page = self.editor._interior[3]
        page._should_mark_completed_entry.SetStringSelection("Yes")
        page._should_mark_completed_sync.on_attribute_edited(dummy.Event())
        self.assertEqual(
            True, self.task.should_mark_completed_when_all_children_completed()
        )

    def test_add_attachment(self):
        self.editor._interior[8].viewer.on_drop_files(self.task, ["filename"])
        self.assertTrue(
            "filename" in [att.location() for att in self.task.attachments()]
        )
        self.assertTrue(
            "filename" in [att.subject() for att in self.task.attachments()]
        )

    def test_remove_attachment(self):
        self.editor._interior[8].viewer.select(self.task.attachments())
        self.editor._interior[8].viewer.delete_item_command().do()
        self.assertEqual([], self.task.attachments())

    def test_open_attachment_with_non_ascii_file_name(self):
        self.error_message = ""

        def on_error(*args, **kwargs):
            self.error_message = args[0]

        att = attachment.FileAttachment("tÃƒÂ©st.ÃƒÂ©")
        open_attachment = uicommand.AttachmentOpen(
            viewer=self.editor._interior[6].viewer,
            attachments=attachment.AttachmentList([att]),
        )
        open_attachment.do_command(None, showerror=on_error)
        self.assertFalse(self.error_message)

    def test_add_note(self):
        viewer = self.editor._interior[7].viewer
        viewer.new_item_command(viewer.presentation()).do()
        self.assertEqual(1, len(self.task.notes()))

    def test_add_note_with_subnote(self):
        parent = note.Note(subject="New note")
        child = note.Note(subject="Child")
        parent.add_child(child)
        child.set_parent(parent)
        viewer = self.editor._interior[7].viewer
        viewer.new_item_command(viewer.presentation()).do()
        viewer.new_sub_item_command_class()(
            list=viewer.presentation(), items=viewer.presentation()
        ).do()
        # Only the parent note should be added to the notes list:
        self.assertEqual(1, len(self.task.notes()))

    def test_new_note(self):
        viewer = self.editor._interior[7].viewer
        wx.GetApp().TopWindow.task_file = self.task_file
        command = gui.uicommand.NoteNew(
            notes=viewer.presentation(), viewer=viewer
        )
        dialog = command.do_command(None, show=False)
        dialog.ok()
        self.assertEqual(1, len(self.task.notes()))


class EditTaskTestBySettingFocus(
    TaskEditorBySettingFocusMixin, EditTaskTestMixin, TaskEditorTestCase
):
    pass


class EditTaskWithChildrenMixin:
    def get_items(self):
        return [self.parent]

    def create_tasks(self):
        self.parent = task.Task("Parent", planned_start_date_time=date.Now())
        self.child = task.Task("Child", planned_start_date_time=date.Now())
        self.parent.add_child(self.child)
        return [self.parent]  # self.child is added to tasklist automatically

    def test_edit_subject(self):
        self.set_subject("New Parent Subject")
        self.assertEqual("New Parent Subject", self.parent.subject())


class EditTaskWithChildrenTestBySettingFocus(
    TaskEditorBySettingFocusMixin,
    EditTaskWithChildrenMixin,
    TaskEditorTestCase,
):
    pass


class EditTaskWithEffortTest(TaskEditorTestCase):
    def get_items(self):
        return [self.task]

    def create_tasks(self):
        self.task = task.Task("task")
        self.task.add_effort(effort.Effort(self.task))
        return [self.task]

    def test_effort_is_shown(self):
        self.assertEqual(
            1, self.editor._interior[6].viewer.widget.GetItemCount()
        )


class FocusTest(TaskEditorTestCase):
    def create_tasks(self):
        self.task = task.Task("Task to edit", description="Some words")
        return [self.task]

    def get_items(self):
        return [self.task]

    def test_focus(self):
        self.assertEqual(
            self.editor._interior[0]._subject_entry._text_ctrl,
            wx.Window.FindFocus(),
        )

    def test_selection(self):
        subject = self.editor._interior[0]._subject_entry
        self.assertEqual(
            subject.GetValue(), subject._text_ctrl.GetSelectedText()
        )

    def test_a_field_without_text_opens_on_its_page(self):
        book = self.editor._interior
        book.set_focus("percentageComplete")
        self.assertIn(
            "percentageComplete", book[book.GetSelection()].entries()
        )

    def test_a_text_field_opens_with_its_text_selected(self):
        self.editor._interior.set_focus("description")
        description = self.editor._interior[0]._description_entry
        self.assertEqual(
            "Some words", description._text_ctrl.GetSelectedText()
        )


class OpeningChangesNothingTest(TaskEditorTestCase):
    """Dates changed outside the editor (a list cell) keep the stored
    duration right, so opening the editor writes nothing (P133)."""

    def get_items(self):
        return [self.task]

    def create_tasks(self):
        self.task = task.Task("Task")
        start = date.DateTime(2026, 9, 30, 9, 0, 0)
        self.task.set_planned_start_date_time(start)
        self.task.set_due_date_time(start + date.ONE_DAY)
        self.history = patterns.CommandHistory()
        self.history.clear()
        self.addCleanup(self.history.clear)
        return [self.task]

    def test_opening_records_no_step(self):
        wx.Yield()
        self.assertEqual([], self.history.get_history())


class OpeningRecurredTaskChangesNothingTest(OpeningChangesNothingTest):
    """A task that has recurred keeps how many times when its editor
    opens: "Stop after N recurrences" counts them (P168)."""

    def create_tasks(self):
        tasks = super().create_tasks()
        self.task.set_recurrence(
            date.Recurrence("weekly", maximum=10, count=3)
        )
        return tasks

    def test_opening_keeps_the_count(self):
        wx.Yield()
        self.assertEqual(3, self.task.recurrence().count)

    def test_changing_the_frequency_keeps_the_count(self):
        entry = self.editor._interior[1]._recurrence_entry
        entry._recurrence_frequency_entry.Value = 2
        entry.on_recurrence_edited()
        wx.Yield()
        recurrence = self.task.recurrence()
        self.assertEqual((2, 3), (recurrence.amount, recurrence.count))


class EditRecurrenceOfTwoTasksTest(TaskEditorSetterMixin, TaskEditorTestCase):
    def get_items(self):
        return self.tasks

    def create_tasks(self):
        self.tasks = [task.Task("Task A"), task.Task("Task B")]
        for each, count in zip(self.tasks, (3, 5)):
            each.set_recurrence(date.Recurrence("weekly", count=count))
        return self.tasks

    def test_each_keeps_its_count(self):
        self.set_recurrence(date.Recurrence("daily"))
        self.assertEqual(
            [("daily", 3), ("daily", 5)],
            [(t.recurrence().unit, t.recurrence().count) for t in self.tasks],
        )


class AdjustDueModeTest(TaskEditorSetterMixin, TaskEditorTestCase):
    """The duration moves the due date when the start changes: the task
    keeps the duration only in Implicit mode."""

    def get_items(self):
        return [self.task]

    def create_tasks(self):
        self.start = date.DateTime(2026, 9, 30, 9, 0, 0)
        self.task = task.Task(
            "Task",
            planned_start_date_time=self.start,
            due_date_time=self.start + date.ONE_DAY,
            planned_duration=date.ONE_DAY,
            planned_duration_mode="adjdue",
        )
        return [self.task]

    def test_a_new_start_moves_the_due_date(self):
        self.set_planned_start_date_time(self.start + date.ONE_HOUR)
        wx.Yield()  # The due field's change is posted
        self.assertEqual(
            (self.start + date.ONE_DAY + date.ONE_HOUR, date.ONE_DAY),
            (self.task.due_date_time(), self.task.planned_duration()),
        )


class ChangeFromElsewhereTest(TaskEditorTestCase):
    """A change made elsewhere (undo, another window) is shown, not
    edited: the fields write nothing back
    (docs/DURATION_CALCULATIONS.md, 0.5)."""

    def get_items(self):
        return [self.task]

    def create_tasks(self):
        self.task = task.Task("Task")
        self.start = date.DateTime(2026, 9, 30, 9, 0, 0)
        self.due = date.DateTime(2026, 10, 1, 9, 0, 0)
        self.task.set_planned_start_date_time(self.start)
        self.task.set_due_date_time(self.due)
        return [self.task]

    def setUp(self):
        super().setUp()
        self.history = patterns.CommandHistory()
        self.process_events()
        self.history.clear()
        self.addCleanup(self.history.clear)

    @staticmethod
    def process_events():
        wx.Yield()

    def steps(self):
        return [str(step) for step in self.history.get_history()]

    def test_seconds_the_fields_do_not_show_stay(self):
        reminder = date.DateTime(2026, 9, 30, 14, 2, 52)
        command.EditReminderDateTimeCommand(
            items=[self.task], new_value=reminder
        ).do()
        self.process_events()
        self.assertEqual(reminder, self.task.reminder())
        self.assertEqual(1, len(self.steps()))

    def test_undo_writes_nothing_back(self):
        command.EditPlannedStartDateTimeCommand(
            items=[self.task], new_value=self.start - date.ONE_DAY
        ).do()
        self.process_events()
        self.history.undo()
        self.process_events()
        self.assertEqual(
            (self.start, self.due),
            (self.task.planned_start_date_time(), self.task.due_date_time()),
        )
        self.assertTrue(self.history.has_future())
