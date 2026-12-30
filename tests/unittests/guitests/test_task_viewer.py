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

from taskcoachlib import (
    gui,
    persistence,
    command,
    mailer,
    patterns,
    render,
    operating_system,
    widgets,
)
from taskcoachlib.gui import viewer  # noqa: F401 - make gui.viewer accessible
from taskcoachlib.gui.icons import image_list_cache
from taskcoachlib.domain import task, date, effort, category, attachment
from taskcoachlib.domain.date import dateandtime
from taskcoachlib.i18n import _
from taskcoachlib.thirdparty import wxScheduler
from taskcoachlib.config import settings
from unittest import mock
import locale
import os
import test
import wx


class TaskViewerUnderTest(gui.viewer.task.TaskViewer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.events = []

    def on_attribute_changed(self, event):
        super().on_attribute_changed(event)
        self.events.append(event)


class TaskViewerTestCase(test.WxTestCase):
    tree_mode = "Subclass responsibility"

    def setUp(self):
        super().setUp()
        # Late: planned a second ago, dates being whole seconds
        started = date.Now() - date.ONE_SECOND
        self.task = task.Task(subject="task", planned_start_date_time=started)
        self.child = task.Task(
            subject="child", planned_start_date_time=started
        )
        self.child.set_parent(self.task)
        self.task_file = persistence.TaskFile()
        self.task_list = self.task_file.tasks()
        self.parent_frame = wx.Frame(self.frame, wx.ID_ANY, "")
        self.viewer = TaskViewerUnderTest(self.parent_frame, self.task_file)
        self.viewer.sort_by("subject")
        self.viewer.set_sort_order_ascending()
        self.viewer.set_sort_by_task_status_first(True)
        self.viewer.set_tree_mode(self.tree_mode)
        self.new_color = (100, 200, 100, 255)
        attachment.Attachment.attdir = os.getcwd()
        if not operating_system.is_gtk():
            self.original_locale = locale.getlocale(locale.LC_ALL)
            tmp_locale = (
                os.environ["LC_ALL"]
                if "LC_ALL" in os.environ
                else ("en_US" if operating_system.is_mac() else "")
            )
            locale.setlocale(locale.LC_ALL, tmp_locale)

    def tearDown(self):
        # As when its pane closes, and before super() destroys the
        # frames: a viewer being destroyed tests false, and a frame is
        # deleted only at idle time, which never comes here. A viewer
        # left attached keeps its menu ids, and they run out.
        self.viewer.detach()
        self.viewer.Destroy()
        self.viewer = None
        super().tearDown()
        if not operating_system.is_gtk():
            locale.setlocale(locale.LC_ALL, self.original_locale)
        attachment.Attachment.attdir = None
        self.task_file.close()
        self.task_file.stop()

        for name in os.listdir("."):
            if os.path.isdir(name) and name.endswith("_attachments"):
                os.rmdir(name)

        if self.parent_frame:
            self.parent_frame.Close()
            wx.Yield()

    def assert_items(self, *tasks):
        self.viewer.expand_all()
        self.assertEqual(self.viewer.size(), len(tasks))
        for index, each_task in enumerate(tasks):
            self.assert_item(index, each_task)

    def assert_item(self, index, a_task):
        if isinstance(a_task, tuple):
            a_task, nr_children = a_task
        else:
            nr_children = 0
        subject = a_task.subject(recursive=not self.viewer.is_tree_viewer())
        widget = self.viewer.widget
        tree_item = widget.get_item_children(recursively=True)[index]
        self.assertEqual(subject, widget.GetItemText(tree_item))
        self.assertEqual(
            nr_children, widget.GetChildrenCount(tree_item, recursively=False)
        )

    def first_item(self):
        widget = self.viewer.widget
        return widget.GetFirstChild(widget.GetRootItem())[0]

    def get_item_text(self, row, column):
        assert row == 0
        return self.viewer.widget.GetItemText(self.first_item(), column)

    def get_first_item_text_color(self):
        return self.viewer.widget.GetItemTextColour(self.first_item())

    def get_first_item_background_color(self):
        return self.viewer.widget.GetItemBackgroundColour(self.first_item())

    def get_first_item_font(self):
        return self.viewer.widget.GetItemFont(self.first_item())

    def get_first_item_icon(self, column=0):
        return self.viewer.widget.GetItemImage(
            self.first_item(), column=column
        )

    def show_column(self, column_name, show=True):
        self.viewer.show_column_by_name(column_name, show)

    def set_color(self, setting):
        settings.set("fgcolor", setting, self.new_color)

    def run_style_pass(self):
        # Rows show the styles of the master loop's pass
        for each in self.task_list:
            test.styled(each)

    def assert_color(self, expected_color=None):
        expected_color = expected_color or wx.Colour(*self.new_color)
        self.run_style_pass()
        self.assertEqual(expected_color, self.get_first_item_text_color())

    def assert_background_color(self):
        self.run_style_pass()
        self.assertEqual(
            wx.Colour(*self.new_color), self.get_first_item_background_color()
        )

    def assert_icon(self, icon, column=0):
        self.run_style_pass()
        self.assertEqual(
            image_list_cache.get_index(icon), self.get_first_item_icon(column)
        )


class EscapeKey:
    """A key event for Escape."""

    code = wx.WXK_ESCAPE

    def GetKeyCode(self):
        return self.code

    @staticmethod
    def ShiftDown():
        return False

    def Skip(self):
        pass


class EnterKey(EscapeKey):
    """A key event for Enter."""

    code = wx.WXK_RETURN


class CommonTestsMixin:
    def fix_the_clock(self):
        """Noon today, for the test and the rendering alike: neither a
        run crossing midnight nor a test at 00:00 or 23:59, which render
        without the time, changes what "Today" shows (P115)."""
        noon = date.DateTime.now().replace(
            hour=12, minute=0, second=0, microsecond=0
        )
        for module in (date, dateandtime):
            patcher = mock.patch.object(module, "Now", lambda: noon)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_create(self):
        self.assert_items()

    def test_add_task(self):
        self.task_list.append(self.task)
        self.assert_items(self.task)

    def test_remove_task(self):
        self.task_list.append(self.task)
        self.task_list.remove(self.task)
        self.assert_items()

    def test_undo_remove_task_with_subtask(self):
        self.task.add_child(self.child)
        self.task_list.append(self.task)
        self.viewer.select([self.task])
        self.viewer.delete_item_command().do()
        patterns.CommandHistory().undo()
        if self.viewer.is_tree_viewer():
            self.assert_items((self.task, 1), self.child)
        else:
            self.assert_items(self.child, self.task)

    def test_delete_selected_task(self):
        self.task_list.append(self.task)
        self.viewer.widget.select_all()
        self.task_list.remove_items(self.viewer.curselection())
        self.assert_items()

    def test_selected_task_stays_selected_when_starting_effort_tracking(self):
        self.task_list.append(self.task)
        self.viewer.select([self.task])
        self.assertEqual([self.task], self.viewer.curselection())
        self.task.add_effort(effort.Effort(self.task))
        self.assertEqual([self.task], self.viewer.curselection())

    def test_child_order(self):
        child1 = task.Task(
            subject="1", planned_start_date_time=date.Now() - date.ONE_SECOND
        )
        self.task.add_child(child1)
        child2 = task.Task(
            subject="2", planned_start_date_time=date.Now() - date.ONE_SECOND
        )
        self.task.add_child(child2)
        self.task_list.append(self.task)
        if self.viewer.is_tree_viewer():
            self.assert_items((self.task, 2), child1, child2)
        else:
            self.assert_items(child1, child2, self.task)

    def test_child_subject_rendering(self):
        self.task.add_child(self.child)
        self.task_list.append(self.task)
        if self.viewer.is_tree_viewer():
            self.assert_items((self.task, 1), self.child)
        else:
            self.assert_items(self.child, self.task)

    def test_sort_order(self):
        self.task.add_child(self.child)
        task2 = task.Task(subject="zzz")
        self.task_list.extend([self.task, task2])
        if self.viewer.is_tree_viewer():
            self.assert_items((self.task, 1), self.child, task2)
        else:
            self.assert_items(self.child, self.task, task2)

    def test_mark_completed(self):
        task2 = task.Task(subject="task2")
        self.task_list.extend([self.task, task2])
        self.assert_items(self.task, task2)
        self.task.set_completion_date_time()
        self.assert_items(task2, self.task)

    def test_make_inactive(self):
        task2 = task.Task(
            subject="task2",
            planned_start_date_time=date.Now() - date.ONE_SECOND,
        )
        self.task_list.extend([self.task, task2])
        self.assert_items(self.task, task2)
        self.task.set_planned_start_date_time(date.Tomorrow())
        self.assert_items(task2, self.task)

    def test_filter_completed_tasks(self):
        self.viewer.hide_task_status(task.status.completed)
        completed_child = task.Task(
            completion_date_time=date.Now() - date.ONE_HOUR
        )
        not_completed_child = task.Task(
            planned_start_date_time=date.Now() - date.ONE_SECOND
        )
        self.task.add_child(not_completed_child)
        self.task.add_child(completed_child)
        self.task_list.append(self.task)
        if self.viewer.is_tree_viewer():
            self.assert_items((self.task, 1), not_completed_child)
        else:
            self.assert_items(not_completed_child, self.task)

    def test_undo_mark_completed_when_filtering_completed_tasks(self):
        settings.set(
            "behavior", "markparentcompletedwhenallchildrencompleted", True
        )
        self.viewer.hide_task_status(task.status.completed)
        child1 = task.Task("child1")
        child2 = task.Task("child2")
        grand_child = task.Task("grandChild")
        self.task.add_child(child1)
        self.task.add_child(child2)
        child2.add_child(grand_child)
        self.task_list.append(self.task)
        self.viewer.expand_all()
        self.assertEqual(4, self.viewer.size())
        mark_completed_command = command.MarkCompletedCommand(
            self.task_list, [grand_child]
        )
        mark_completed_command.do()
        self.assertEqual(2, self.viewer.size())
        patterns.CommandHistory().undo()
        self.assertEqual(4, self.viewer.size())

    def test_filter_on_all_categories(self):
        settings.set("view", "categoryfiltermatchall", False)
        self.task_list.append(self.task)
        cat1 = category.Category("category 1")
        cat2 = category.Category("category 2")
        self.task.add_category(cat1)
        self.task_file.categories().extend([cat1, cat2])
        cat1.set_filtered(True)
        cat2.set_filtered(True)
        self.assertEqual(1, self.viewer.size())
        settings.set("view", "categoryfiltermatchall", True)
        self.assertEqual(0, self.viewer.size())

    def test_filter_on_any_category(self):
        settings.set("view", "categoryfiltermatchall", True)
        self.task_list.append(self.task)
        cat1 = category.Category("category 1")
        cat2 = category.Category("category 2")
        self.task.add_category(cat1)
        self.task_file.categories().extend([cat1, cat2])
        cat1.set_filtered(True)
        cat2.set_filtered(True)
        self.assertEqual(0, self.viewer.size())
        settings.set("view", "categoryfiltermatchall", False)
        self.assertEqual(1, self.viewer.size())

    def test_default_visible_columns(self):
        self.assertEqual(
            _("Subject"), self.viewer.widget.GetColumn(0).GetText()
        )
        self.assertEqual(
            _("Planned start date"), self.viewer.widget.GetColumn(1).GetText()
        )
        self.assertEqual(
            _("Due date"), self.viewer.widget.GetColumn(2).GetText()
        )
        self.assertEqual(3, self.viewer.widget.GetColumnCount())

    def test_turn_off_planned_start_date_column(self):
        self.show_column("plannedStartDateTime", False)
        self.assertEqual(
            _("Due date"), self.viewer.widget.GetColumn(1).GetText()
        )
        self.assertEqual(2, self.viewer.widget.GetColumnCount())

    def test_show_sort_subject(self):
        self.assertNotEqual(-1, self.viewer.widget.GetColumn(0).GetImage())
        self.assertEqual(-1, self.viewer.widget.GetColumn(1).GetImage())

    def test_foreground_color_when_task_is_completed(self):
        self.task_list.append(self.task)
        self.task.set_completion_date_time()
        new_color = self.task.status_fg_color()
        new_color = wx.Colour(
            new_color.Red(), new_color.Green(), new_color.Blue()
        )
        self.assert_color(new_color)

    def test_turn_columns_on_and_off(self):
        columns = {
            "actualStartDateTime": (3, _("Actual start date")),
            "hourlyFee": (3, _("Hourly fee")),
            "fixedFee": (3, _("Fixed fee")),
            "revenue": (3, _("Revenue")),
            "priority": (3, _("Priority")),
            "prerequisites": (1, _("Prerequisites")),
            "dependencies": (1, _("Dependents")),
            "categories": (1, _("Categories")),
            "percentageComplete": (3, _("% complete")),
            "recurrence": (3, _("Recurrence")),
            "notes": (1, ""),
            "attachments": (1, ""),
        }
        for column in columns:
            column_index, expected_header = columns[column]
            self.show_column(column)
            actual_header = self.viewer.widget.GetColumn(
                column_index
            ).GetText()
            self.assertEqual(expected_header, actual_header)
            self.show_column(column, False)
            self.assertEqual(3, self.viewer.widget.GetColumnCount())

    def test_render_fixed_fee(self):
        task_with_fixed_fee = task.Task(fixed_fee=100)
        self.task_list.append(task_with_fixed_fee)
        self.show_column("fixedFee")
        self.assertEqual(locale.currency(100, False), self.get_item_text(0, 3))
        self.assertEqual(
            _("Fixed fee"), self.viewer.widget.GetColumn(3).GetText()
        )

    def test_render_percentage_complete_0(self):
        uncompleted_task = task.Task()
        self.task_list.append(uncompleted_task)
        self.show_column("percentageComplete")
        self.assertEqual("", self.get_item_text(0, 3))

    def test_render_percentage_complete_100(self):
        completed_task = task.Task(
            completion_date_time=date.Now() - date.ONE_HOUR
        )
        self.task_list.append(completed_task)
        self.show_column("percentageComplete")
        self.assertEqual("100%", self.get_item_text(0, 3))

    def test_render_single_category(self):
        cat = category.Category(subject="Category")
        self.task.add_category(cat)
        self.assertEqual("Category", self.viewer.render_categories(self.task))

    def test_render_multiple_categories(self):
        for index in range(1, 3):
            cat = category.Category(subject="Category %d" % index)
            self.task.add_category(cat)
        self.assertEqual(
            "Category 1, Category 2", self.viewer.render_categories(self.task)
        )

    def test_render_single_child_category(self):
        self.task.add_child(self.child)
        self.task_list.append(self.task)
        cat = category.Category(subject="Category")
        self.child.add_category(cat)
        expected_category = (
            "(Category)" if self.viewer.is_tree_viewer() else ""
        )
        self.assertEqual(
            expected_category, self.viewer.render_categories(self.task)
        )

    def test_render_multiple_child_categories(self):
        self.task.add_child(self.child)
        self.task_list.append(self.task)
        for index in range(1, 3):
            cat = category.Category(subject="Category %d" % index)
            self.child.add_category(cat)
        expected_category = (
            "(Category 1, Category 2)" if self.viewer.is_tree_viewer() else ""
        )
        self.assertEqual(
            expected_category, self.viewer.render_categories(self.task)
        )

    def test_render_different_parent_and_child_categories(self):
        self.task.add_child(self.child)
        self.task_list.append(self.task)
        for index, each_task in enumerate([self.task, self.child]):
            cat = category.Category(subject="Category %d" % index)
            each_task.add_category(cat)
        expected_category = (
            "Category 0 (Category 1)"
            if self.viewer.is_tree_viewer()
            else "Category 0"
        )
        self.assertEqual(
            expected_category, self.viewer.render_categories(self.task)
        )

    def test_render_same_parent_and_child_category(self):
        self.task.add_child(self.child)
        self.task_list.append(self.task)
        cat = category.Category(subject="Category")
        for each_task in (self.task, self.child):
            each_task.add_category(cat)
        expected_category = "Category"
        self.assertEqual(
            expected_category, self.viewer.render_categories(self.task)
        )

    def test_render_recurrence(self):
        task_with_recurrence = task.Task(
            recurrence=date.Recurrence("weekly", amount=2)
        )
        self.show_column("recurrence")
        self.task_list.append(task_with_recurrence)
        self.assertEqual("Every other week", self.get_item_text(0, 3))

    def test_render_attachment(self):
        att = attachment.FileAttachment("whatever")
        self.task.add_attachment(att)
        self.task_list.append(self.task)
        self.show_column("attachments")
        names = [column.name() for column in self.viewer.visible_columns()]
        self.assert_icon(
            "nuvola_status_mail-attachment", column=names.index("attachments")
        )

    def test_one_day_left(self):
        self.show_column("timeLeft")
        time_left = date.TimeDelta(hours=25, seconds=30)
        self.task_list.append(self.task)
        self.task.set_due_date_time(date.Now() + time_left)
        self.assertEqual(
            render.time_left(time_left, False), self.get_item_text(0, 3)
        )

    def test_reverse_sort_order_with_grandchildren(self):
        self.task.add_child(self.child)
        grandchild = task.Task(
            subject="grandchild",
            planned_start_date_time=date.Now() - date.ONE_SECOND,
        )
        self.child.add_child(grandchild)
        task2 = task.Task(
            subject="zzz", planned_start_date_time=date.Now() - date.ONE_SECOND
        )
        self.task_list.extend([self.task, task2])
        self.viewer.set_sort_order_ascending(False)
        if self.viewer.is_tree_viewer():
            self.assert_items(
                task2, (self.task, 1), (self.child, 1), grandchild
            )
        else:
            self.assert_items(task2, self.task, grandchild, self.child)

    def test_reverse_sort_order(self):
        self.task.add_child(self.child)
        task2 = task.Task(
            subject="zzz", planned_start_date_time=date.Now() - date.ONE_SECOND
        )
        self.task_list.extend([self.task, task2])
        self.viewer.set_sort_order_ascending(False)
        if self.viewer.is_tree_viewer():
            self.assert_items(task2, (self.task, 1), self.child)
        else:
            self.assert_items(task2, self.task, self.child)

    def test_a_new_sort_order_moves_the_rows(self):
        # The same rows, put in order: a large list does not freeze for
        # its rebuild (docs/LIST_MANAGEMENT.md)
        task2 = task.Task(
            subject="zzz", planned_start_date_time=date.Now() - date.ONE_SECOND
        )
        self.task_list.extend([self.task, task2])
        rows = self.viewer.widget.get_item_children()
        self.viewer.set_sort_order_ascending(False)
        self.assertEqual(rows[::-1], self.viewer.widget.get_item_children())

    def test_sort_by_due_date(self):
        self.task.add_child(self.child)
        task2 = task.Task(
            subject="zzz", planned_start_date_time=date.Now() - date.ONE_SECOND
        )
        child2 = task.Task(
            subject="child 2",
            planned_start_date_time=date.Now() - date.ONE_SECOND,
        )
        task2.add_child(child2)
        child2.set_parent(task2)
        self.task_list.extend([self.task, task2])
        if self.viewer.is_tree_viewer():
            self.assert_items((self.task, 1), self.child, (task2, 1), child2)
        else:
            self.assert_items(self.child, child2, self.task, task2)
        child2.set_due_date_time(date.Now().endOfDay())
        self.viewer.sort_by("dueDateTime")
        if self.viewer.is_tree_viewer():
            self.assert_items((task2, 1), child2, (self.task, 1), self.child)
        else:
            self.assert_items(child2, self.child, self.task, task2)

    def test_sort_by_prerequisite_one_prerequisite(self):
        self.viewer.sort_by("prerequisites")
        prerequisite = task.Task()
        self.task.add_prerequisites([prerequisite])
        self.task_list.extend([prerequisite, self.task])
        self.assert_items(prerequisite, self.task)

    def test_sort_by_prerequisite_two_prerequisites(self):
        self.viewer.sort_by("prerequisites")
        prerequisite1 = task.Task(subject="1")
        prerequisite2 = task.Task(subject="2")
        self.task.add_prerequisites([prerequisite1, prerequisite2])
        self.task_list.extend([prerequisite1, prerequisite2, self.task])
        try:
            self.assert_items(prerequisite1, prerequisite2, self.task)
        except AssertionError:
            self.assert_items(prerequisite2, prerequisite1, self.task)

    def test_sort_by_prerequisite_chained_prerequisites(self):
        self.viewer.sort_by("prerequisites")
        task0 = task.Task(subject="0")
        task1 = task.Task(subject="1")
        task2 = task.Task(subject="2")
        task2.add_prerequisites([task1])
        task1.add_prerequisites([task0])
        self.task_list.extend([task0, task1, task2])
        self.assert_items(task0, task1, task2)  # Prerequisites = '', '0', '1'
        self.viewer.set_sort_order_ascending(False)
        self.assert_items(task2, task1, task0)  # Prerequisites = '1', '0', ''

    def test_sort_by_subject_add_prerequisite(self):
        task0 = task.Task(
            subject="0", planned_start_date_time=date.DateTime(2000, 1, 1)
        )
        task1 = task.Task(
            subject="1", planned_start_date_time=date.DateTime(2000, 1, 1)
        )
        self.task_list.extend([task0, task1])
        self.assert_items(task0, task1)
        task0.add_prerequisites([task1])
        self.assert_items(task1, task0)

    def test_sort_by_categories(self):
        cat0 = category.Category(subject="Category 0")
        cat1 = category.Category(subject="Category 1")
        task0 = task.Task(subject="0")
        task1 = task.Task(subject="1")
        task0.add_category(cat1)
        task1.add_category(cat0)
        self.task_list.extend([task0, task1])
        self.assert_items(task0, task1)
        self.viewer.sort_by("categories")
        self.assert_items(task1, task0)

    def test_sort_by_child_categories(self):
        cat0 = category.Category(subject="Category 0")
        cat1 = category.Category(subject="Category 1")
        task0 = task.Task(subject="0")
        task1 = task.Task(subject="1")
        task1_1 = task.Task(subject="1.1")
        task1.add_child(task1_1)
        task0.add_category(cat1)
        task1_1.add_category(cat0)
        self.task_list.extend([task0, task1])
        if self.viewer.is_tree_viewer():
            self.assert_items(task0, (task1, 1), task1_1)
        else:
            self.assert_items(task0, task1, task1_1)
        self.viewer.sort_by("categories")
        if self.viewer.is_tree_viewer():
            self.assert_items((task1, 1), task1_1, task0)
        else:
            self.assert_items(task1, task1_1, task0)

    def test_change_active_task_foreground_color(self):
        self.set_color("activetasks")
        self.task_list.append(
            task.Task(subject="test", actual_start_date_time=date.Now())
        )
        self.assert_color()

    def test_change_inactive_task_foreground_color(self):
        self.set_color("inactivetasks")
        self.task_list.append(task.Task())
        self.assert_color()

    def test_change_completed_task_foreground_color(self):
        self.set_color("completedtasks")
        self.task_list.append(task.Task(completion_date_time=date.Now()))
        self.assert_color()

    def test_change_due_soon_task_foreground_color(self):
        self.set_color("duesoontasks")
        self.task_list.append(task.Task(due_date_time=date.Now().endOfDay()))
        self.assert_color()

    def test_change_over_due_task_foreground_color(self):
        self.set_color("overduetasks")
        self.task_list.append(task.Task(due_date_time=date.Yesterday()))
        self.assert_color()

    def test_status_message_empty_task_list(self):
        self.assertEqual(
            (
                "Tasks: 0 selected, 0 visible, 0 total",
                "Status: 0 overdue, 0 late, 0 inactive, 0 completed",
            ),
            self.viewer.status_messages(),
        )

    def test_on_drop_files(self):
        a_task = task.Task()
        self.task_list.append(a_task)
        self.viewer.on_drop_files(a_task, ["filename"])
        self.assertEqual(
            ["filename"],
            [
                a.location()
                for a in self.viewer.presentation()[0].attachments()
            ],
        )

    def dropped_folder_url(self, folder):
        a_task = task.Task()
        self.task_list.append(a_task)
        with mock.patch("os.path.isdir", return_value=True):
            self.viewer.on_drop_files(a_task, [folder])
        return a_task.attachments()[0].location()

    def test_a_dropped_folder_is_a_file_url(self):
        self.assertEqual(
            "file:///home/me/My%20folder",
            self.dropped_folder_url("/home/me/My folder"),
        )

    def test_a_dropped_folder_on_windows_is_a_local_file_url(self):
        # Windows imitated: its path and URL functions; the folder's URL
        # had five slashes, a network path
        import nturl2path
        import pathlib

        with mock.patch.object(
            pathlib, "Path", pathlib.PureWindowsPath
        ), mock.patch("urllib.request.pathname2url", nturl2path.pathname2url):
            url = self.dropped_folder_url(r"C:\Users\me\My folder")
        self.assertEqual("file:///C:/Users/me/My%20folder", url)

    def test_on_drop_url(self):
        a_task = task.Task()
        self.task_list.append(a_task)
        self.viewer.on_drop_url(a_task, "http://www.example.com/")
        self.assertEqual(
            ["http://www.example.com/"],
            [
                a.location()
                for a in self.viewer.presentation()[0].attachments()
            ],
        )

    def test_on_drop_mail(self):
        a_task = task.Task()
        self.task_list.append(a_task)
        self.viewer.on_drop_mail(
            a_task,
            [
                mailer.parse_mail(
                    b"Subject: foo\r\nMessage-ID: <1@example.com>\r\n\r\n"
                )
            ],
        )
        self.assertEqual(
            [("mid:1@example.com", "foo", "")],
            [
                (a.location(), a.subject(), a.description())
                for a in self.viewer.presentation()[0].attachments()
            ],
        )

    def test_category_background_color(self):
        cat = category.Category(
            "category with background color", bg_color=self.new_color
        )
        self.task.add_category(cat)
        self.task_list.append(self.task)
        self.assert_background_color()

    def test_new_item(self):
        self.task_file.categories().append(
            category.Category("cat", filtered=True)
        )
        dialog = self.viewer.new_item_dialog(
            icon_id="nuvola_actions_document-new"
        )
        dialog._interior[4].selected()
        tree = dialog._interior[4].viewer.widget
        first_child = tree.GetFirstChild(tree.GetRootItem())[0]
        self.assertTrue(first_child.IsChecked())

    def test_category_icons_in_the_order_their_styles_apply(self):
        # Highest style priority first, equal ones by name
        icons = {
            "b": "nuvola_apps_clanbomber",
            "a": "nuvola_actions_document-new",
            "c": "nuvola_apps_kcmsystem",
        }
        categories = {}
        for subject, icon_id in icons.items():
            each = categories[subject] = category.Category(
                subject, icon=icon_id
            )
            each.set_style_priority(1 if subject == "c" else 0)
            self.task.add_category(each)
            test.styled(each)
        self.assertEqual(
            [
                image_list_cache.get_index(categories[subject].icon_id())
                for subject in "cab"
            ],
            self.viewer.category_icons_image_indices(self.task),
        )

    def test_font(self):
        self.task_list.append(task.Task(font=wx.SWISS_FONT))
        self.assertEqual(wx.SWISS_FONT, self.get_first_item_font())

    def test_icon_updates_when_planned_start_date_time_changes(self):
        self.task_list.append(self.task)
        self.task.set_planned_start_date_time(date.Now() + date.ONE_DAY)
        self.assert_icon(task.inactive.icon_id())

    def test_icon_updates_when_due_date_time_changes(self):
        self.task_list.append(self.task)
        self.task.set_due_date_time(date.Now() + date.ONE_HOUR)
        self.assert_icon(task.duesoon.icon_id())

    def test_icon_updates_when_completion_date_time_changes(self):
        self.task_list.append(self.task)
        self.task.set_completion_date_time(date.Now())
        self.assert_icon(task.completed.icon_id())

    def test_icon_updates_when_prerequisite_is_added(self):
        prerequisite = task.Task("zzz")
        self.task_list.extend([prerequisite, self.task])
        self.task.add_prerequisites([prerequisite])
        prerequisite.add_dependencies([self.task])
        self.assert_icon(task.inactive.icon_id())

    def test_icon_updates_when_prerequisite_is_completed(self):
        prerequisite = task.Task(subject="zzz")
        self.task_list.extend([prerequisite, self.task])
        self.task.add_prerequisites([prerequisite])
        prerequisite.add_dependencies([self.task])
        prerequisite.set_completion_date_time(date.Now())
        self.assert_icon(task.late.icon_id())

    def test_icon_updates_when_effort_tracking_starts(self):
        self.task_list.append(self.task)
        self.task.add_effort(effort.Effort(self.task))
        self.assert_icon("nuvola_apps_clock")

    def test_icon_updates_when_effort_tracking_stops(self):
        self.task_list.append(self.task)
        self.task.add_effort(effort.Effort(self.task))
        self.task.stop_tracking()
        self.assert_icon(task.active.icon_id())

    def test_icon_updates_when_task_becomes_overdue(self):
        due_date_time = date.Now() + date.TimeDelta(seconds=10)
        self.task.set_due_date_time(due_date_time)
        self.task_list.append(self.task)
        self.assert_icon(task.duesoon.icon_id())
        now = due_date_time + date.ONE_SECOND
        old_now = date.Now
        date.Now = lambda: now
        self.task.compute_stored_status()
        self.assert_icon(task.overdue.icon_id())
        date.Now = old_now

    def test_mode_is_saved_in_settings(self):
        self.assertEqual(
            self.tree_mode,
            settings.get(self.viewer.settings_section(), "treemode"),
        )

    def test_render_subject(self):
        self.task.add_child(self.child)
        expected_subject = "child" if self.tree_mode else "task -> child"
        self.assertEqual(
            expected_subject, self.viewer.render_subject(self.child)
        )

    def show_child(self):
        self.task.add_child(self.child)
        self.task_list.append(self.task)
        self.viewer.expand_all()  # Which also renders each row again

    def child_row(self):
        widget = self.viewer.widget
        for item in widget.get_item_children(recursively=True):
            if widget.GetItemPyData(item) is self.child:
                return item

    def shown_subject(self):
        return self.viewer.widget.GetItemText(self.child_row())

    def edit_child_subject_in_place(self):
        self.show_child()
        self.viewer.widget.edit_cell_in_place(self.child_row(), 0)
        return self.viewer.widget.GetMainWindow()._editCtrl

    def full_subject(self, subject):
        return subject if self.tree_mode else "task -> " + subject

    def test_a_refused_edit_keeps_the_subject_shown(self):
        # A click on a selected row and a double click start an edit
        # the list refuses unless editing in place is on: a list showed
        # the subject without its parents from then on
        self.show_child()
        self.viewer.widget.GetMainWindow().EditLabel(self.child_row(), 0)
        self.assertFalse(self.editor_open())
        self.assertEqual(self.full_subject("child"), self.shown_subject())

    def test_the_subject_is_edited_in_place_without_its_parents(self):
        editor = self.edit_child_subject_in_place()
        self.assertEqual("child", editor.GetValue())

    def test_escape_in_a_subject_shows_its_parents_again(self):
        self.edit_child_subject_in_place().CancelEditing()
        self.assertEqual(self.full_subject("child"), self.shown_subject())

    def test_enter_in_a_subject_shows_its_parents_again(self):
        self.edit_child_subject_in_place().AcceptChanges()
        self.assertEqual(self.full_subject("child"), self.shown_subject())

    def test_a_subject_changed_in_place_shows_its_parents(self):
        editor = self.edit_child_subject_in_place()
        editor.SetValue("renamed")
        editor.AcceptChanges()
        self.assertEqual("renamed", self.child.subject())
        self.assertEqual(self.full_subject("renamed"), self.shown_subject())

    def test_item_order(self):
        self.task.add_child(self.child)
        self.task_list.append(self.task)
        if self.tree_mode:
            self.assert_items((self.task, 1), self.child)
        else:
            self.assert_items(self.child, self.task)

    def test_item_order_after_switch(self):
        self.task.add_child(self.child)
        self.task_list.append(self.task)
        self.viewer.set_tree_mode(not self.tree_mode)
        if self.tree_mode:
            self.assert_items(self.child, self.task)
        else:
            self.assert_items((self.task, 1), self.child)

    def test_expand_buttons_only_in_tree_mode(self):
        """A list has no expand buttons, so its rows start where its
        header's text starts; a tree keeps their room."""
        self.assertEqual(
            self.tree_mode, self.viewer.widget.HasAGWFlag(wx.TR_HAS_BUTTONS)
        )

    def test_expand_buttons_follow_a_mode_switch(self):
        self.viewer.set_tree_mode(not self.tree_mode)
        self.assertEqual(
            not self.tree_mode,
            self.viewer.widget.HasAGWFlag(wx.TR_HAS_BUTTONS),
        )

    def test_item_order_after_switch_when_order_does_not_change(self):
        self.task.add_child(self.child)
        self.task_list.append(self.task)
        self.task.set_subject("a")  # task comes before child
        self.viewer.set_tree_mode(not self.tree_mode)
        if self.tree_mode:
            self.assert_items(self.task, self.child)
        else:
            self.assert_items((self.task, 1), self.child)

    def assert_event_fired(self, type_):
        types = []
        for event in self.viewer.events:
            types.extend(event.types())
        self.assertTrue(
            type_ in types,
            '"%s" not in %s' % (type_, self.viewer.events),
        )

    def assert_change_received(self, event_type, value, source):
        received = [
            event.value(source, type=event_type)
            for event in self.viewer.events
            if source in event.sources(event_type)
        ]
        self.assertIn(value, received)

    def test_get_time_spent(self):
        self.task_list.append(self.task)
        self.task.add_effort(
            effort.Effort(
                self.task, date.DateTime(2000, 1, 1), date.DateTime(2000, 1, 2)
            )
        )
        self.show_column("timeSpent")
        time_spent = self.get_item_text(0, 3)
        self.assertEqual("24:00:00", time_spent)

    def test_get_total_time_spent(self):
        self.task.add_child(self.child)
        self.task_list.append(self.task)
        self.task.expand(False, context=self.viewer.settings_section())
        self.task.add_effort(
            effort.Effort(
                self.task, date.DateTime(2000, 1, 1), date.DateTime(2000, 1, 2)
            )
        )
        self.child.add_effort(
            effort.Effort(
                self.child,
                date.DateTime(2000, 1, 1),
                date.DateTime(2000, 1, 2),
            )
        )
        self.show_column("timeSpent")
        time_spent = self.get_item_text(0, 3)
        expected_time_spent = "(48:00:00)" if self.tree_mode else "24:00:00"
        self.assertEqual(expected_time_spent, time_spent)

    def test_get_selection(self):
        task_a = task.Task("a")
        task_b = task.Task("b")
        self.viewer.presentation().extend([task_a, task_b])
        self.viewer.select([task_a])
        self.assertEqual([task_a], self.viewer.curselection())

    def test_get_selection_after_resort(self):
        task_a = task.Task("a")
        task_b = task.Task("b")
        self.viewer.presentation().extend([task_a, task_b])
        self.viewer.widget.select([task_a])
        self.viewer.set_sort_order_ascending(False)
        self.assertEqual([task_a], self.viewer.curselection())

    def test_change_subject(self):
        self.task_list.append(self.task)
        self.task.set_subject("New subject")
        self.assertEqual(
            task.Task.subject_changed_event_type(),
            self.viewer.events[0].type(),
        )

    def test_change_planned_start_date_time_while_column_shown(self):
        self.task_list.append(self.task)
        new_value = date.Now() - date.ONE_DAY
        self.task.set_planned_start_date_time(new_value)
        self.assert_change_received(
            task.Task.planned_start_date_time_changed_event_type(),
            new_value,
            self.task,
        )

    def test_a_status_changed_by_the_clock_is_no_viewer_status(self):
        # The viewer status means a selection change to its followers
        # (Effort for selected tasks); the status bar follows the
        # task statuses itself
        self.task_list.append(self.task)
        self.task.set_due_date_time(date.Now() + date.ONE_HOUR)
        statuses = test.ChangeRecorder(self.viewer.viewer_status_event_type())
        # The master loop, a day later: the task is overdue
        self.task.compute_stored_status(now=date.Now() + date.ONE_DAY)
        self.assertEqual([], statuses)

    def test_start_tracking(self):
        self.task_list.append(self.task)
        self.task.add_effort(effort.Effort(self.task))
        self.assert_change_received(
            task.Task.tracking_changed_event_type(), True, self.task
        )

    def test_change_planned_start_date_time_while_column_not_shown(self):
        self.task_list.append(self.task)
        self.show_column("plannedStartDate", False)
        self.task.set_planned_start_date_time(date.Yesterday())
        # Still received once, for the subject column
        event_type = task.Task.planned_start_date_time_changed_event_type()
        received = [
            event
            for event in self.viewer.events
            if event_type in event.types()
        ]
        self.assertEqual(1, len(received))

    def hide_this_column(self, column_name):
        # The menu records the right-clicked column when it opens;
        # where the pointer is at the click does not matter
        menu = gui.menu.ColumnPopupMenu(self.viewer)
        names = [column.name() for column in self.viewer.visible_columns()]
        menu.column_index = names.index(column_name)
        return gui.uicommand.HideCurrentColumn(viewer=self.viewer, menu=menu)

    def test_hide_this_column_hides_the_column_right_clicked(self):
        self.show_column("priority")
        hide = self.hide_this_column("priority")
        self.assertTrue(hide.enabled(None))
        hide.do_command(None)
        names = [column.name() for column in self.viewer.visible_columns()]
        self.assertNotIn("priority", names)

    def test_hide_this_column_is_off_for_a_column_always_shown(self):
        self.assertFalse(self.hide_this_column("subject").enabled(None))

    def test_hiding_a_column_keeps_what_the_viewer_observes(self):
        # The viewer observes prerequisites for every row, the
        # prerequisites column too; hiding it drops only its own
        self.task_list.append(self.task)
        self.show_column("prerequisites")
        self.show_column("prerequisites", False)
        prerequisite = task.Task()
        self.task_list.append(prerequisite)
        self.task.add_prerequisites([prerequisite])
        event_type = task.Task.prerequisites_changed_event_type()
        self.assertTrue(
            [
                event
                for event in self.viewer.events
                if self.task in event.sources(event_type)
            ]
        )

    def test_change_due_date(self):
        self.task_list.append(self.task)
        new_value = date.Now().endOfDay()
        self.task.set_due_date_time(new_value)
        self.assert_change_received(
            task.Task.due_date_time_changed_event_type(), new_value, self.task
        )

    def test_change_shows_the_new_modification_date(self):
        self.task_list.append(self.task)
        self.show_column("modificationDateTime")
        self.task.set_subject("New subject")
        self.assert_change_received(
            task.Task.modification_datetime_changed_event_type(),
            self.task.modification_date_time(),
            self.task,
        )

    def test_change_completion_date_while_column_not_shown(self):
        self.task_list.append(self.task)
        now = date.Now()
        self.task.set_completion_date_time(now)
        # We still get an event for the subject column:
        self.assert_change_received(
            task.Task.completion_date_time_changed_event_type(), now, self.task
        )

    def test_change_completion_date_while_column_shown(self):
        self.task_list.append(self.task)
        self.show_column("completionDate")
        now = date.Now()
        self.task.set_completion_date_time(now)
        self.assert_change_received(
            task.Task.completion_date_time_changed_event_type(), now, self.task
        )

    def test_change_percentage_complete_while_column_not_shown(self):
        self.task_list.append(self.task)
        self.task.set_percentage_complete(50)
        event_type = task.Task.percentage_complete_changed_event_type()
        self.assertFalse(
            [
                event
                for event in self.viewer.events
                if event_type in event.types()
            ]
        )

    def test_change_percentage_complete_while_column_shown(self):
        self.task_list.append(self.task)
        self.show_column("percentageComplete")
        self.task.set_percentage_complete(50)
        self.assert_change_received(
            task.Task.percentage_complete_changed_event_type(), 50, self.task
        )

    def test_change_priority_while_column_not_shown(self):
        self.task_list.append(self.task)
        self.task.set_priority(10)
        # Priority changes are Publisher events
        self.assertFalse(self.viewer.events)

    def test_change_priority_while_column_shown(self):
        self.task_list.append(self.task)
        self.show_column("priority")
        self.task.set_priority(10)
        # Priority changes are Publisher events
        self.assert_event_fired(task.Task.priority_changed_event_type())

    def test_change_priority_of_subtask(self):
        self.show_column("priority")
        self.task.add_child(self.child)
        self.task_list.append(self.task)
        self.child.set_priority(10)
        # The parent is a source of the child's Publisher event
        self.assertIn(
            self.task,
            self.viewer.events[-1].sources(
                task.Task.priority_changed_event_type()
            ),
        )

    def test_change_hourly_fee_while_column_shown(self):
        self.show_column("hourlyFee")
        self.task_list.append(self.task)
        self.task.set_hourly_fee(100)
        self.assertEqual(
            render.monetary_amount(100.0), self.get_item_text(0, 3)
        )

    def test_change_fixed_fee_while_column_shown(self):
        self.show_column("fixedFee")
        self.task_list.append(self.task)
        self.task.set_fixed_fee(200)
        self.assertEqual(
            render.monetary_amount(200.0), self.get_item_text(0, 3)
        )

    def test_a_fee_typed_in_its_cell_is_stored_as_typed(self):
        self.show_column("hourlyFee")
        self.task_list.append(self.task)
        main_window = self.viewer.widget.GetMainWindow()
        self.viewer.widget.edit_cell_in_place(self.first_item(), 3)
        editor = main_window._editCtrl
        amount = [
            child
            for child in editor.GetChildren()
            if isinstance(child, widgets.CurrencyCtrl)
        ][0]
        amount.ChangeValue("12.5")
        editor.AcceptChanges()
        self.assertEqual(12.5, self.task.hourly_fee())

    def edit_percentage_in_its_cell(self, percentage):
        self.show_column("percentageComplete")
        self.task_list.append(self.task)
        main_window = self.viewer.widget.GetMainWindow()
        self.viewer.widget.edit_cell_in_place(self.first_item(), 3)
        editor = main_window._editCtrl
        editor.SetValue(percentage)
        return editor

    def test_a_cell_keeps_its_value_when_the_editing_stops(self):
        # The tree stops the editing at a click elsewhere
        self.edit_percentage_in_its_cell(60).StopEditing()
        self.assertEqual(60, self.task.percentage_complete())

    def test_escape_in_a_cell_cancels(self):
        editor = self.edit_percentage_in_its_cell(60)
        editor.OnKeyDown(EscapeKey())
        self.assertEqual(0, self.task.percentage_complete())

    @staticmethod
    def focus_enters(part):
        with mock.patch.object(wx.Window, "FindFocus", lambda: part):
            part.GetEventHandler().ProcessEvent(wx.ChildFocusEvent(part))

    @staticmethod
    def focus_leaves(part, to):
        with mock.patch.object(wx.Window, "FindFocus", lambda: to):
            part.GetEventHandler().ProcessEvent(
                wx.FocusEvent(wx.wxEVT_KILL_FOCUS)
            )
            test.settle()

    def move_focus(self, part, to):
        """As wx does: the part takes the focus, then gives it to the
        window to (None: another application)."""
        self.focus_enters(part)
        self.focus_leaves(part, to)

    def another_view(self):
        # Destroyed with the frame's children at the tearDown()
        return wx.TextCtrl(self.frame)

    def editor_open(self):
        return self.viewer.widget.GetMainWindow()._editCtrl is not None

    def test_a_cell_keeps_its_value_when_the_focus_leaves_it(self):
        # As at a click in another view
        editor = self.edit_percentage_in_its_cell(60)
        self.move_focus(editor._text_ctrl, self.another_view())
        self.assertEqual(60, self.task.percentage_complete())
        self.assertFalse(self.editor_open())

    def test_a_subject_typed_is_kept_when_the_focus_leaves_it(self):
        self.task_list.append(self.task)
        self.viewer.widget.edit_cell_in_place(self.first_item(), 0)
        editor = self.viewer.widget.GetMainWindow()._editCtrl
        editor.SetValue("Typed")
        self.move_focus(editor, self.another_view())
        self.assertEqual("Typed", self.task.subject())

    def test_the_editing_goes_on_while_the_focus_moves_within_it(self):
        editor = self.edit_percentage_in_its_cell(60)
        self.move_focus(editor._text_ctrl, editor._spin_button)
        self.assertTrue(self.editor_open())
        self.assertEqual(0, self.task.percentage_complete())

    def test_a_right_click_in_an_editor_stays_out_of_the_list(self):
        # The text field's own menu opens; the list's item menu took the
        # row below for the one being edited
        self.task_list.extend([self.task, task.Task(subject="below")])
        self.viewer.widget.edit_cell_in_place(self.first_item(), 0)
        editor = self.viewer.widget.GetMainWindow()._editCtrl
        selected = self.viewer.curselection()
        event = wx.ContextMenuEvent(
            wx.wxEVT_CONTEXT_MENU,
            editor.GetId(),
            editor.ClientToScreen(wx.Point(5, 5)),
        )
        event.SetEventObject(editor)
        with mock.patch.object(self.viewer.widget, "_popup_item_menu") as menu:
            editor.GetEventHandler().ProcessEvent(event)
        menu.assert_not_called()
        self.assertEqual(selected, self.viewer.curselection())

    def test_a_context_menu_at_a_position_selects_the_row_there(self):
        # A context menu event carrying the pointer, not a tree event
        below = task.Task(subject="below")
        self.task_list.extend([self.task, below])
        widget = self.viewer.widget
        # Room for the rows: the test frame is not shown
        widget.SetSize((400, 300))
        test.settle()
        first = self.first_item()
        x, y, _, height = widget.GetMainWindow().GetBoundingRect(first)
        position = widget.GetMainWindow().ClientToScreen(
            wx.Point(x + 5, y + height // 2)
        )
        event = wx.ContextMenuEvent(
            wx.wxEVT_CONTEXT_MENU, widget.GetId(), position
        )
        event.SetEventObject(widget)
        with mock.patch.object(widget, "_popup_item_menu"):
            widget.GetEventHandler().ProcessEvent(event)
        self.assertEqual(
            [widget.GetItemPyData(first)], self.viewer.curselection()
        )

    def edit_planned_start_in_its_cell(self):
        self.show_column("plannedStartDateTime")
        self.task_list.append(self.task)
        columns = [column.name() for column in self.viewer.visible_columns()]
        self.viewer.widget.edit_cell_in_place(
            self.first_item(), columns.index("plannedStartDateTime")
        )
        # The focus goes to the date fields inside the combo control
        return self.viewer.widget.GetMainWindow()._editCtrl

    def test_its_own_popup_keeps_it(self):
        editor = self.edit_planned_start_in_its_cell()
        editor._date_time_combo.has_open_popup = lambda: True
        self.move_focus(editor._date_ctrl._date_ctrl, None)
        self.assertTrue(self.editor_open())

    def test_a_part_the_focus_enters_again_is_checked_once(self):
        # The date's combo control passes the focus to its date fields
        editor = self.edit_planned_start_in_its_cell()
        combo, fields = editor._date_ctrl, editor._date_ctrl._date_ctrl
        for part in combo, fields, combo, fields:
            self.focus_enters(part)
        with mock.patch.object(editor, "StopEditing") as stop:
            self.focus_leaves(fields, self.another_view())
        stop.assert_called_once_with()

    def test_the_focus_stays_where_it_went(self):
        editor = self.edit_planned_start_in_its_cell()
        main_window = self.viewer.widget.GetMainWindow()
        with mock.patch.object(
            main_window, "SetFocusIgnoringChildren"
        ) as take:
            self.move_focus(editor._date_ctrl._date_ctrl, self.another_view())
        self.assertFalse(self.editor_open())
        take.assert_not_called()

    def focus_given_to_the_list(self, editor, act):
        """For each time act gives the list the focus: whether the
        editor was gone by then."""
        main_window = self.viewer.widget.GetMainWindow()
        given = []
        with mock.patch.object(
            main_window,
            "SetFocusIgnoringChildren",
            side_effect=lambda: given.append(not editor),
        ):
            act()
            test.settle()
        return given

    def test_the_list_keeps_the_focus_for_a_return_from_elsewhere(self):
        # Another application took it
        editor = self.edit_percentage_in_its_cell(60)
        given = self.focus_given_to_the_list(
            editor, lambda: self.move_focus(editor._text_ctrl, None)
        )
        self.assertTrue(given[-1])
        self.assertEqual(60, self.task.percentage_complete())

    def end_with_key(self, key):
        """The editor ends at the key, the focus in it."""
        editor = self.edit_percentage_in_its_cell(60)

        def act():
            # The text field has the focus while the editor lives
            with mock.patch.object(
                wx.Window,
                "FindFocus",
                lambda: editor._text_ctrl if editor else None,
            ):
                editor.OnKeyDown(key)
                test.settle()

        return self.focus_given_to_the_list(editor, act)

    def test_the_list_takes_the_focus_after_escape(self):
        # Once the editor is gone: before, GTK handed it to the editor,
        # which took it along
        self.assertTrue(self.end_with_key(EscapeKey())[-1])

    def test_the_list_takes_the_focus_after_enter(self):
        self.assertTrue(self.end_with_key(EnterKey())[-1])

    def test_escape_stands_when_the_focus_leaves_after_it(self):
        editor = self.edit_percentage_in_its_cell(60)
        part = editor._text_ctrl
        editor.OnKeyDown(EscapeKey())
        self.move_focus(part, self.another_view())
        self.assertEqual(0, self.task.percentage_complete())

    def test_a_budget_entered_in_its_cell_is_stored(self):
        self.show_column("budget")
        self.task_list.append(self.task)
        main_window = self.viewer.widget.GetMainWindow()
        self.viewer.widget.edit_cell_in_place(self.first_item(), 3)
        editor = main_window._editCtrl
        duration = [
            child
            for child in editor.GetChildren()
            if isinstance(child, widgets.MaskedDurationCtrl)
        ][0]
        duration.set_duration(date.TimeDelta(hours=2, minutes=30))
        editor.AcceptChanges()
        self.assertEqual(
            date.TimeDelta(hours=2, minutes=30), self.task.budget()
        )

    def test_collapsed_composite_task_shows_recursive_fixed_fee(self):
        self.show_column("fixedFee")
        self.task_list.extend([self.task, self.child])
        self.task.add_child(self.child)
        self.task.set_fixed_fee(100)
        self.child.set_fixed_fee(200)
        self.viewer.set_sort_order_ascending(False)
        expected_amount = (
            "(%s)" % locale.currency(300, False)
            if self.tree_mode
            else locale.currency(100, False)
        )
        self.task.expand(False, context=self.viewer.settings_section())
        self.assertEqual(expected_amount, self.get_item_text(0, 3))

    def test_collapsed_composite_task_shows_recursive_planned_start_date_time(
        self,
    ):
        self.task_list.extend([self.task, self.child])
        self.task.add_child(self.child)
        now = date.Now()
        self.child.set_planned_start_date_time(now)
        self.task.set_planned_start_date_time(date.DateTime())
        self.viewer.set_sort_by_task_status_first(False)
        self.viewer.set_sort_order_ascending(False)
        expected_date_time = (
            "(%s)" % render.date_time(now, human_readable=True)
            if self.tree_mode
            else ""
        )
        self.task.expand(False, context=self.viewer.settings_section())
        self.assertEqual(expected_date_time, self.get_item_text(0, 1))

    def test_change_prerequisite_subject(self):
        self.show_column("prerequisites")
        self.viewer.set_sort_order_ascending(False)
        prerequisite = task.Task(subject="prerequisite")
        self.task_list.extend([self.task, prerequisite])
        self.task.add_prerequisites([prerequisite])
        prerequisite.add_dependencies([self.task])
        self.assertEqual("prerequisite", self.get_item_text(0, 1))
        prerequisite.set_subject("new")
        self.assertEqual("new", self.get_item_text(0, 1))

    def test_change_dependency_subject(self):
        self.show_column("dependencies")
        self.viewer.set_sort_order_ascending(False)
        dependency = task.Task(subject="dependency")
        self.task_list.extend([self.task, dependency])
        dependency.add_prerequisites([self.task])
        self.task.add_dependencies([dependency])
        self.assertEqual("dependency", self.get_item_text(0, 1))
        dependency.set_subject("new")
        self.assertEqual("new", self.get_item_text(0, 1))

    def test_planned_start_date_time_today(self):
        self.fix_the_clock()
        today = date.Now()
        self.task.set_planned_start_date_time(today)
        self.task_list.append(self.task)
        self.show_column("plannedStartDateTime")
        self.assertEqual(
            _("Today %s") % render.time(today.time()), self.get_item_text(0, 1)
        )

    def test_planned_start_date_time_yesterday(self):
        self.fix_the_clock()
        yesterday = date.Yesterday()
        self.task.set_planned_start_date_time(yesterday)
        self.task_list.append(self.task)
        self.show_column("plannedStartDateTime")
        self.assertEqual(
            _("Yesterday %s") % render.time(yesterday.time()),
            self.get_item_text(0, 1),
        )

    def test_planned_start_date_time_tomorrow(self):
        self.fix_the_clock()
        tomorrow = date.Tomorrow()
        self.task.set_planned_start_date_time(tomorrow)
        self.task_list.append(self.task)
        self.show_column("plannedStartDateTime")
        self.assertEqual(
            _("Tomorrow %s") % render.time(tomorrow.time()),
            self.get_item_text(0, 1),
        )

    def test_planned_start_date_today(self):
        self.fix_the_clock()
        today = date.Now().startOfDay()
        self.task.set_planned_start_date_time(today)
        self.task_list.append(self.task)
        self.show_column("plannedStartDateTime")
        self.assertEqual(_("Today"), self.get_item_text(0, 1))

    def test_planned_start_date_yesterday(self):
        self.fix_the_clock()
        yesterday = date.Yesterday().startOfDay()
        self.task.set_planned_start_date_time(yesterday)
        self.task_list.append(self.task)
        self.show_column("plannedStartDateTime")
        self.assertEqual(_("Yesterday"), self.get_item_text(0, 1))

    def test_planned_start_date_tomorrow(self):
        self.fix_the_clock()
        tomorrow = date.Tomorrow().startOfDay()
        self.task.set_planned_start_date_time(tomorrow)
        self.task_list.append(self.task)
        self.show_column("plannedStartDateTime")
        self.assertEqual(_("Tomorrow"), self.get_item_text(0, 1))

    def test_due_date_time_today(self):
        self.fix_the_clock()
        today = date.Now()
        self.task.set_due_date_time(today)
        self.task_list.append(self.task)
        self.show_column("dueDateTime")
        self.assertEqual(
            _("Today %s") % render.time(today.time()), self.get_item_text(0, 2)
        )

    def test_due_date_time_yesterday(self):
        self.fix_the_clock()
        yesterday = date.Yesterday()
        self.task.set_due_date_time(yesterday)
        self.task_list.append(self.task)
        self.show_column("dueDateTime")
        self.assertEqual(
            _("Yesterday %s") % render.time(yesterday.time()),
            self.get_item_text(0, 2),
        )

    def test_due_date_time_tomorrow(self):
        self.fix_the_clock()
        tomorrow = date.Tomorrow()
        self.task.set_due_date_time(tomorrow)
        self.task_list.append(self.task)
        self.show_column("dueDateTime")
        self.assertEqual(
            _("Tomorrow %s") % render.time(tomorrow.time()),
            self.get_item_text(0, 2),
        )

    def test_due_date_today(self):
        self.fix_the_clock()
        today = date.Now().startOfDay()
        self.task.set_due_date_time(today)
        self.task_list.append(self.task)
        self.show_column("dueDateTime")
        self.assertEqual(_("Today"), self.get_item_text(0, 2))

    def test_due_date_yesterday(self):
        self.fix_the_clock()
        yesterday = date.Yesterday().startOfDay()
        self.task.set_due_date_time(yesterday)
        self.task_list.append(self.task)
        self.show_column("dueDateTime")
        self.assertEqual(_("Yesterday"), self.get_item_text(0, 2))

    def test_due_date_tomorrow(self):
        self.fix_the_clock()
        tomorrow = date.Tomorrow().startOfDay()
        self.task.set_due_date_time(tomorrow)
        self.task_list.append(self.task)
        self.show_column("dueDateTime")
        self.assertEqual(_("Tomorrow"), self.get_item_text(0, 2))

    def test_actual_start_date_time_today(self):
        self.fix_the_clock()
        today = date.Now()
        self.task.set_actual_start_date_time(today)
        self.task_list.append(self.task)
        self.show_column("actualStartDateTime")
        self.assertEqual(
            _("Today %s") % render.time(today.time()), self.get_item_text(0, 3)
        )

    def test_actual_start_date_time_yesterday(self):
        self.fix_the_clock()
        yesterday = date.Yesterday()
        self.task.set_actual_start_date_time(yesterday)
        self.task_list.append(self.task)
        self.show_column("actualStartDateTime")
        self.assertEqual(
            _("Yesterday %s") % render.time(yesterday.time()),
            self.get_item_text(0, 3),
        )

    def test_actual_start_date_time_tomorrow(self):
        self.fix_the_clock()
        tomorrow = date.Tomorrow()
        self.task.set_actual_start_date_time(tomorrow)
        self.task_list.append(self.task)
        self.show_column("actualStartDateTime")
        self.assertEqual(
            _("Tomorrow %s") % render.time(tomorrow.time()),
            self.get_item_text(0, 3),
        )

    def test_actual_start_date_today(self):
        self.fix_the_clock()
        today = date.Now().startOfDay()
        self.task.set_actual_start_date_time(today)
        self.task_list.append(self.task)
        self.show_column("actualStartDateTime")
        self.assertEqual(_("Today"), self.get_item_text(0, 3))

    def test_actual_start_date_yesterday(self):
        self.fix_the_clock()
        yesterday = date.Yesterday().startOfDay()
        self.task.set_actual_start_date_time(yesterday)
        self.task_list.append(self.task)
        self.show_column("actualStartDateTime")
        self.assertEqual(_("Yesterday"), self.get_item_text(0, 3))

    def test_actual_start_date_tomorrow(self):
        self.fix_the_clock()
        tomorrow = date.Tomorrow().startOfDay()
        self.task.set_actual_start_date_time(tomorrow)
        self.task_list.append(self.task)
        self.show_column("actualStartDateTime")
        self.assertEqual(_("Tomorrow"), self.get_item_text(0, 3))

    def test_completion_date_time_today(self):
        self.fix_the_clock()
        today = date.Now()
        self.task.set_completion_date_time(today)
        self.task_list.append(self.task)
        self.show_column("completionDateTime")
        self.assertEqual(
            _("Today %s") % render.time(today.time()), self.get_item_text(0, 3)
        )

    def test_completion_date_time_yesterday(self):
        self.fix_the_clock()
        yesterday = date.Yesterday()
        self.task.set_completion_date_time(yesterday)
        self.task_list.append(self.task)
        self.show_column("completionDateTime")
        self.assertEqual(
            _("Yesterday %s") % render.time(yesterday.time()),
            self.get_item_text(0, 3),
        )

    def test_completion_date_time_tomorrow(self):
        self.fix_the_clock()
        tomorrow = date.Tomorrow()
        self.task.set_completion_date_time(tomorrow)
        self.task_list.append(self.task)
        self.show_column("completionDateTime")
        self.assertEqual(
            _("Tomorrow %s") % render.time(tomorrow.time()),
            self.get_item_text(0, 3),
        )

    def test_completion_date_today(self):
        self.fix_the_clock()
        today = date.Now().startOfDay()
        self.task.set_completion_date_time(today)
        self.task_list.append(self.task)
        self.show_column("completionDateTime")
        self.assertEqual(_("Today"), self.get_item_text(0, 3))

    def test_completion_date_yesterday(self):
        self.fix_the_clock()
        yesterday = date.Yesterday().startOfDay()
        self.task.set_completion_date_time(yesterday)
        self.task_list.append(self.task)
        self.show_column("completionDateTime")
        self.assertEqual(_("Yesterday"), self.get_item_text(0, 3))

    def test_completion_date_tomorrow(self):
        self.fix_the_clock()
        tomorrow = date.Tomorrow().startOfDay()
        self.task.set_completion_date_time(tomorrow)
        self.task_list.append(self.task)
        self.show_column("completionDateTime")
        self.assertEqual(_("Tomorrow"), self.get_item_text(0, 3))

    # Test all attributes...


class TaskViewerInTreeModeTest(CommonTestsMixin, TaskViewerTestCase):
    tree_mode = True


class TaskViewerInListModeTest(CommonTestsMixin, TaskViewerTestCase):
    tree_mode = False


class TaskCalendarViewerTest(test.WxTestCase):
    def setUp(self):
        super().setUp()
        self.task_file = persistence.TaskFile()
        self.frame.task_file = self.task_file
        self.viewer = gui.viewer.task.CalendarViewer(
            self.frame, self.task_file
        )
        self.original_top_window = wx.GetApp().TopWindow
        wx.GetApp().TopWindow = (
            self.frame
        )  # ui_commands use TopWindow to get the main window

    def tearDown(self):
        super().tearDown()
        wx.GetApp().TopWindow = self.original_top_window
        self.task_file.close()
        self.task_file.stop()

    def open_dialog_and_assert_date_times(
        self,
        date_time,
        expected_planned_start_date_time,
        expected_due_date_time,
    ):
        self.viewer.on_create(date_time, show=False)
        new_task = list(self.task_file.tasks())[0]
        self.assertEqual(
            expected_planned_start_date_time,
            new_task.planned_start_date_time(),
        )
        self.assertEqual(expected_due_date_time, new_task.due_date_time())

    def test_on_create_sets_planned_start_and_due_date_time(self):
        date_time = date.DateTime(2010, 10, 10, 16, 0, 0)
        self.open_dialog_and_assert_date_times(date_time, date_time, date_time)

    def test_week_start_applies_at_once(self):
        settings.set("view", "weekstart", "sunday")
        self.assertEqual(
            wxScheduler.wxSCHEDULER_WEEKSTART_SUNDAY,
            self.viewer.widget.GetWeekStart(),
        )

    def test_gradient_applies_at_once(self):
        settings.set("calendarviewer", "gradient", True)
        self.assertIs(
            wxScheduler.wxFancyDrawer, self.viewer.widget.GetDrawer()
        )

    def test_on_create_at_start_of_day_keeps_start_and_due_at_end_of_day(
        self,
    ):
        date_time = date.DateTime(2010, 10, 1, 0, 0, 0)
        self.open_dialog_and_assert_date_times(
            date_time, date_time, date_time.endOfDay()
        )

    def test_colours_follow_preferences(self):
        for section in ("calendar_light", "calendar_dark"):
            settings.set(section, "other_month_bg_system", False)
            settings.set(section, "other_month_bg", (1, 2, 3))
        patterns.Event("calendar.colours.changed", self).send()
        self.assertEqual(
            wx.Colour(1, 2, 3), self.viewer.widget.GetOtherMonthColor()
        )


class TaskSquareMapViewerTest(test.WxTestCase):
    def test_create(self):
        self.task_file = persistence.TaskFile()
        gui.viewer.task.SquareTaskViewer(self.frame, self.task_file)

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()


class TaskTimelineViewerTest(test.WxTestCase):
    def test_create(self):
        self.task_file = persistence.TaskFile()
        self.viewer = gui.viewer.task.TimelineViewer(
            self.frame, self.task_file
        )

    def test_no_icon_until_the_loop_styles_the_task(self):
        self.test_create()
        self.assertIsNone(self.viewer.get_wx_icon(task.Task()))

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()


class TrackingButtonsTest(test.WxTestCase):
    """The toolbar's Start and Stop selected match the selected task as
    its tracking starts and stops, the selection unchanged
    (docs/EFFORTS.md, Tracking)."""

    def setUp(self):
        super().setUp()
        self.task_file = persistence.TaskFile()
        self.addCleanup(self.task_file.stop)
        self.addCleanup(self.task_file.close)
        self.task = task.Task("task")
        self.task_file.tasks().append(self.task)
        self.viewer = gui.viewer.TaskViewer(self.frame, self.task_file)
        self.viewer.select([self.task])
        wx.GetApp().ProcessPendingEvents()  # The tree's selection event

    def enabled(self):
        toolbar = self.viewer.toolbar
        return tuple(
            toolbar.GetToolEnabled(toolbar.get_tool_id_by_command(name))
            for name in ("EffortStart", "EffortStop")
        )

    def test_they_follow_a_start_and_a_stop(self):
        self.assertEqual((True, False), self.enabled())
        self.task.add_effort(effort.Effort(self.task))  # Ctrl+T, the tray
        self.assertEqual((False, True), self.enabled())
        self.task.stop_tracking()  # Stop all, the reminder
        self.assertEqual((True, False), self.enabled())


class DatesTiedTest(test.WxTestCase):
    """The preference to keep the dates tied applies in Implicit mode;
    the adjust modes decide what follows a date (P150)."""

    def setUp(self):
        super().setUp()
        settings.set("view", "datestied", "duestart")
        self.task_file = persistence.TaskFile()
        self.addCleanup(self.task_file.stop)
        self.addCleanup(self.task_file.close)
        self.start = date.DateTime(2026, 1, 30, 9, 0, 0)
        self.task = task.Task(
            "task",
            planned_start_date_time=self.start,
            due_date_time=self.start + date.ONE_DAY,
            planned_duration=date.ONE_DAY,
        )
        self.task_file.tasks().append(self.task)
        self.viewer = gui.viewer.TaskViewer(self.frame, self.task_file)

    def change_due(self, mode):
        self.task.set_planned_duration_mode(mode)
        self.viewer.on_edit_due_date_time(
            self.task, self.start + date.ONE_DAY + date.ONE_HOUR
        )

    def test_implicit_the_start_follows(self):
        self.change_due("implicit")
        self.assertEqual(
            self.start + date.ONE_HOUR, self.task.planned_start_date_time()
        )

    def test_adjust_due_the_start_stays_and_the_duration_follows(self):
        self.change_due("adjdue")
        self.assertEqual(
            (self.start, date.ONE_DAY + date.ONE_HOUR),
            (
                self.task.planned_start_date_time(),
                self.task.planned_duration(),
            ),
        )


class TaskStatisticsViewerTest(test.WxTestCase):
    def create_viewer(self):
        self.task_file = persistence.TaskFile()
        return gui.viewer.task.TaskStatsViewer(self.frame, self.task_file)

    def test_create(self):
        self.create_viewer()

    def test_nothing_in_the_pie_can_be_selected(self):
        # Every menu entry that needs a selection asks
        statistics = self.create_viewer()
        self.assertFalse(statistics.has_selection)
        self.assertFalse(statistics.has_single_selection)
        self.assertEqual([], statistics.curselection())

    def record_redraws(self):
        stats_viewer = self.create_viewer()
        self.task = task.Task("task")
        self.task_file.tasks().append(self.task)
        redraws = []
        stats_viewer.refresh = lambda: redraws.append(True)
        return redraws

    def test_the_pie_is_redrawn_once_after_a_pass(self):
        redraws = self.record_redraws()
        patterns.Event("scheduler.aboutToPass", self).send()
        for event_type in (
            task.Task.status_changed_event_type(),
            task.Task.effective_fg_color_changed_event_type(),
        ):
            patterns.Event(event_type, self.task, None).send()
        self.assertEqual([], redraws)
        patterns.Event("scheduler.pass", self).send()
        self.assertEqual([True], redraws)

    def test_the_pie_is_redrawn_after_a_bulk_change(self):
        # The pie has no rows to refresh: the viewer redraws it
        redraws = self.record_redraws()
        patterns.Event("command.aboutToBulkModify", self).send()
        patterns.Event(
            task.Task.effective_fg_color_changed_event_type(), self.task, None
        ).send()
        patterns.Event("command.justBulkModified", self).send()
        self.assertEqual([True], redraws)

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()


class CheckableTaskViewerTest(test.WxTestCase):
    """The task editor's Prerequisites tab, saved in list mode: no room
    for expanders, as the task view."""

    def setUp(self):
        super().setUp()
        self.task_file = persistence.TaskFile()
        settings.set("prerequisiteviewerintaskeditor", "treemode", False)

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()

    def test_list_mode_has_no_expand_buttons(self):
        prerequisites = gui.viewer.CheckableTaskViewer(
            self.frame,
            self.task_file,
            settings_section="prerequisiteviewerintaskeditor",
        )
        self.assertFalse(prerequisites.widget.HasAGWFlag(wx.TR_HAS_BUTTONS))
