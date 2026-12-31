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
import test
from taskcoachlib import persistence, gui, render
from taskcoachlib.domain import task, effort, date
from taskcoachlib.config import settings


class CSVWriterTestCase(test.WxTestCase):
    tree_mode = "Subclass responsibility"

    def setUp(self):
        super().setUp()
        self.fd = io.StringIO()
        self.writer = persistence.CSVWriter(self.fd)
        self.task_file = persistence.TaskFile()
        self.task = task.Task("Task subject")
        self.task_file.tasks().append(self.task)
        self.create_viewer()

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()

    def create_viewer(self):
        settings.set("taskviewer", "treemode", self.tree_mode)
        self.viewer = gui.viewer.TaskViewer(self.frame, self.task_file)

    def __write_and_read(
        self, selection_only, separate_date_and_time_columns, columns
    ):
        self.writer.write(
            self.viewer,
            selection_only,
            separate_date_and_time_columns=separate_date_and_time_columns,
            columns=columns,
        )
        return self.fd.getvalue()

    def expect_in_csv(
        self,
        csv_fragment,
        selection_only=False,
        separate_date_and_time_columns=False,
        columns=None,
    ):
        csv = self.__write_and_read(
            selection_only, separate_date_and_time_columns, columns
        )
        self.assertTrue(
            csv_fragment in csv, "%s not in %s" % (csv_fragment, csv)
        )

    def expect_not_in_csv(
        self,
        csv_fragment,
        selection_only=False,
        separate_date_and_time_columns=False,
        columns=None,
    ):
        csv = self.__write_and_read(
            selection_only, separate_date_and_time_columns, columns
        )
        self.assertFalse(csv_fragment in csv, "%s in %s" % (csv_fragment, csv))

    def select_item(self, items):
        self.viewer.select(items)


class TaskTestsMixin:
    def test_task_subject(self):
        self.expect_in_csv("Task subject,")

    def test_write_selection_only(self):
        self.expect_not_in_csv("Task subject", selection_only=True)

    def test_write_selection_only_selected_child(self):
        child = task.Task("Child", parent=self.task)
        self.task_file.tasks().append(child)
        self.viewer.expand_all()
        self.select_item([child])
        self.expect_in_csv("Child,", selection_only=True)

    def test_write_selection_only_selected_parent(self):
        child = task.Task("Child", parent=self.task)
        self.task_file.tasks().append(child)
        self.select_item([self.task])
        self.expect_not_in_csv("Child", selection_only=True)

    def test_write_separate_date_and_time_columns(self):
        planned_start_date_time = date.Now()
        self.task.set_planned_start_date_time(planned_start_date_time)
        self.expect_in_csv(
            ",".join(
                (
                    render.date(planned_start_date_time),
                    render.time(planned_start_date_time),
                )
            ),
            separate_date_and_time_columns=True,
        )

    def test_write_separate_date_and_time_columns_with_date_before_1900(self):
        planned_start_date_time = date.DateTime(1600, 1, 1, 12, 30, 0)
        self.task.set_planned_start_date_time(planned_start_date_time)
        self.expect_in_csv(
            ",".join(
                (
                    render.date(planned_start_date_time),
                    render.time(planned_start_date_time),
                )
            ),
            separate_date_and_time_columns=True,
        )

    def test_dont_write_separate_date_and_time_columns(self):
        # Not at 23:59 or 00:00, which render as a date alone
        planned_start = date.DateTime(2026, 1, 15, 12, 30, 0)
        self.task.set_planned_start_date_time(planned_start)
        self.expect_in_csv(
            " ".join(
                (
                    render.date(planned_start),
                    render.time(planned_start),
                )
            ),
            separate_date_and_time_columns=False,
        )

    def test_dont_write_default_date_times(self):
        default_date_time = date.DateTime()
        self.expect_not_in_csv(
            " ".join(
                [
                    render.date(default_date_time),
                    render.time(default_date_time),
                ]
            ),
            separate_date_and_time_columns=False,
        )

    def test_dont_write_default_date_times_in_separate_date_time_columns(
        self,
    ):
        default_date_time = date.DateTime()
        self.expect_not_in_csv(
            ",".join(
                [
                    render.date(default_date_time),
                    render.time(default_date_time),
                ]
            ),
            separate_date_and_time_columns=True,
        )

    def test_specify_columns(self):
        self.task.set_priority(999)
        self.expect_in_csv("999", columns=self.viewer.columns())

    def test_planned_start_date_time_today(self):
        today = date.Now()
        self.viewer.show_column_by_name("plannedStartDateTime")
        self.task.set_planned_start_date_time(today)
        self.expect_in_csv(render.date_time(today, human_readable=False))

    def test_planned_start_date_time_yesterday(self):
        yesterday = date.Yesterday()
        self.viewer.show_column_by_name("plannedStartDateTime")
        self.task.set_planned_start_date_time(yesterday)
        self.expect_in_csv(render.date_time(yesterday, human_readable=False))

    def test_planned_start_date_time_tomorrow(self):
        tomorrow = date.Tomorrow()
        self.viewer.show_column_by_name("plannedStartDateTime")
        self.task.set_planned_start_date_time(tomorrow)
        self.expect_in_csv(render.date_time(tomorrow, human_readable=False))

    def test_planned_start_date_today(self):
        today = date.Now().startOfDay()
        self.viewer.show_column_by_name("plannedStartDateTime")
        self.task.set_planned_start_date_time(today)
        self.expect_in_csv(render.date_time(today, human_readable=False))

    def test_planned_start_date_yesterday(self):
        yesterday = date.Yesterday().startOfDay()
        self.viewer.show_column_by_name("plannedStartDateTime")
        self.task.set_planned_start_date_time(yesterday)
        self.expect_in_csv(render.date_time(yesterday, human_readable=False))

    def test_planned_start_date_tomorrow(self):
        tomorrow = date.Tomorrow().startOfDay()
        self.viewer.show_column_by_name("plannedStartDateTime")
        self.task.set_planned_start_date_time(tomorrow)
        self.expect_in_csv(render.date_time(tomorrow, human_readable=False))

    def test_due_date_time_today(self):
        today = date.Now()
        self.viewer.show_column_by_name("dueDateTime")
        self.task.set_due_date_time(today)
        self.expect_in_csv(render.date_time(today, human_readable=False))

    def test_due_date_time_yesterday(self):
        yesterday = date.Yesterday()
        self.viewer.show_column_by_name("dueDateTime")
        self.task.set_due_date_time(yesterday)
        self.expect_in_csv(render.date_time(yesterday, human_readable=False))

    def test_due_date_time_tomorrow(self):
        tomorrow = date.Tomorrow()
        self.viewer.show_column_by_name("dueDateTime")
        self.task.set_due_date_time(tomorrow)
        self.expect_in_csv(render.date_time(tomorrow, human_readable=False))

    def test_due_date_today(self):
        today = date.Now().startOfDay()
        self.viewer.show_column_by_name("dueDateTime")
        self.task.set_due_date_time(today)
        self.expect_in_csv(render.date_time(today, human_readable=False))

    def test_due_date_yesterday(self):
        yesterday = date.Yesterday().startOfDay()
        self.viewer.show_column_by_name("dueDateTime")
        self.task.set_due_date_time(yesterday)
        self.expect_in_csv(render.date_time(yesterday, human_readable=False))

    def test_due_date_tomorrow(self):
        tomorrow = date.Tomorrow().startOfDay()
        self.viewer.show_column_by_name("dueDateTime")
        self.task.set_due_date_time(tomorrow)
        self.expect_in_csv(render.date_time(tomorrow, human_readable=False))

    def test_actual_start_date_time_today(self):
        today = date.Now()
        self.viewer.show_column_by_name("actualStartDateTime")
        self.task.set_actual_start_date_time(today)
        self.expect_in_csv(render.date_time(today, human_readable=False))

    def test_actual_start_date_time_yesterday(self):
        yesterday = date.Yesterday()
        self.viewer.show_column_by_name("actualStartDateTime")
        self.task.set_actual_start_date_time(yesterday)
        self.expect_in_csv(render.date_time(yesterday, human_readable=False))

    def test_actual_start_date_time_tomorrow(self):
        tomorrow = date.Tomorrow()
        self.viewer.show_column_by_name("actualStartDateTime")
        self.task.set_actual_start_date_time(tomorrow)
        self.expect_in_csv(render.date_time(tomorrow, human_readable=False))

    def test_actual_start_date_today(self):
        today = date.Now().startOfDay()
        self.viewer.show_column_by_name("actualStartDateTime")
        self.task.set_actual_start_date_time(today)
        self.expect_in_csv(render.date_time(today, human_readable=False))

    def test_actual_start_date_yesterday(self):
        yesterday = date.Yesterday().startOfDay()
        self.viewer.show_column_by_name("actualStartDateTime")
        self.task.set_actual_start_date_time(yesterday)
        self.expect_in_csv(render.date_time(yesterday, human_readable=False))

    def test_actual_start_date_tomorrow(self):
        tomorrow = date.Tomorrow().startOfDay()
        self.viewer.show_column_by_name("actualStartDateTime")
        self.task.set_actual_start_date_time(tomorrow)
        self.expect_in_csv(render.date_time(tomorrow, human_readable=False))

    def test_completion_date_time_today(self):
        today = date.Now()
        self.viewer.show_column_by_name("completionDateTime")
        self.task.set_completion_date_time(today)
        self.expect_in_csv(render.date_time(today, human_readable=False))

    def test_completion_date_time_yesterday(self):
        yesterday = date.Yesterday()
        self.viewer.show_column_by_name("completionDateTime")
        self.task.set_completion_date_time(yesterday)
        self.expect_in_csv(render.date_time(yesterday, human_readable=False))

    def test_completion_date_time_tomorrow(self):
        tomorrow = date.Tomorrow()
        self.viewer.show_column_by_name("completionDateTime")
        self.task.set_completion_date_time(tomorrow)
        self.expect_in_csv(render.date_time(tomorrow, human_readable=False))

    def test_completion_date_today(self):
        today = date.Now().startOfDay()
        self.viewer.show_column_by_name("completionDateTime")
        self.task.set_completion_date_time(today)
        self.expect_in_csv(render.date_time(today, human_readable=False))

    def test_completion_date_yesterday(self):
        yesterday = date.Yesterday().startOfDay()
        self.viewer.show_column_by_name("completionDateTime")
        self.task.set_completion_date_time(yesterday)
        self.expect_in_csv(render.date_time(yesterday, human_readable=False))

    def test_completion_date_tomorrow(self):
        tomorrow = date.Tomorrow().startOfDay()
        self.viewer.show_column_by_name("completionDateTime")
        self.task.set_completion_date_time(tomorrow)
        self.expect_in_csv(render.date_time(tomorrow, human_readable=False))

    def test_creation_date_time(self):
        self.viewer.show_column_by_name("creationDateTime")
        self.expect_in_csv(
            render.date_time(
                self.task.creation_date_time(), human_readable=False
            )
        )

    def test_missing_creation_date_time(self):
        self.viewer.show_column_by_name("creationDateTime")
        self.task_file.tasks().append(
            task.Task(creation_date_time=date.DateTime.min)
        )
        self.task_file.tasks().remove(self.task)
        self.expect_in_csv(",,,")  # No 1/1/1 for the missing creation date

    def test_modification_date_time(self):
        self.viewer.show_column_by_name("modificationDateTime")
        self.task.set_modification_datetime(
            date.DateTime(2013, 1, 1, 12, 0, 0)
        )
        self.expect_in_csv(
            render.date_time(
                self.task.modification_date_time(), human_readable=False
            )
        )

    def test_missing_modification_date_time(self):
        self.viewer.show_column_by_name("modificationDateTime")
        self.task.set_modification_datetime(date.DateTime.min)
        self.expect_in_csv(",,,")  # No 1/1/1 for the missing creation date


class CSVListWriterTest(TaskTestsMixin, CSVWriterTestCase):
    tree_mode = False

    def test_task_description(self):
        self.task.set_description("Task description")
        self.viewer.show_column_by_name("description")
        self.expect_in_csv(",Task description,")

    def test_task_description_with_new_line(self):
        self.task.set_description("Line1\nLine2")
        self.viewer.show_column_by_name("description")
        self.expect_in_csv('"Line1\nLine2"')


class CSVTreeWriterTest(TaskTestsMixin, CSVWriterTestCase):
    tree_mode = True


class EffortWriterTest(CSVWriterTestCase):
    def setUp(self):
        super().setUp()
        now = date.DateTime.now()
        self.effort = effort.Effort(
            self.task, start=now, stop=now + date.ONE_SECOND
        )
        self.task.add_effort(self.effort)

    def create_viewer(self):
        self.viewer = gui.viewer.EffortViewer(self.frame, self.task_file)

    def test_task_subject(self):
        self.expect_in_csv("Task subject,")

    def test_effort_duration(self):
        self.expect_in_csv(",0:00:01")

    def test_effort_per_day(self):
        self.viewer.set_aggregation("day")
        self.expect_in_csv("Total")

    def test_effort_per_day_selection_only_empty_selection(self):
        self.viewer.set_aggregation("day")
        self.expect_not_in_csv("Total", selection_only=True)

    def test_effort_per_day_selection_only_select_all(self):
        self.viewer.set_aggregation("day")
        self.viewer.widget.select_all()
        self.expect_in_csv("Total", selection_only=True)

    def test_export_all_columns_no_split(self):
        self.expect_in_csv(
            render.date_time_period(
                self.effort.get_start(), self.effort.get_stop()
            ),
            columns=self.viewer.selectable_columns(),
        )

    def test_export_all_columns_split(self):
        self.expect_in_csv(
            "%s,%s,%s,%s"
            % (
                render.date(self.effort.get_start().date()),
                render.time(self.effort.get_start().time()),
                render.date(self.effort.get_stop().date()),
                render.time(self.effort.get_stop().time()),
            ),
            separate_date_and_time_columns=True,
            columns=self.viewer.selectable_columns(),
        )


class EffortWriterRenderTest(CSVWriterTestCase):
    def create_viewer(self):
        self.viewer = gui.viewer.EffortViewer(self.frame, self.task_file)

    def test_today(self):
        midnight = date.Now().startOfDay()
        self.task.add_effort(
            effort.Effort(
                self.task, start=midnight, stop=midnight + date.TWO_HOURS
            )
        )
        self.expect_not_in_csv("Today")

    def test_tomorrow(self):
        midnight = date.Tomorrow().startOfDay()
        self.task.add_effort(
            effort.Effort(
                self.task, start=midnight, stop=midnight + date.TWO_HOURS
            )
        )
        self.expect_not_in_csv("Tomorrow")

    def test_yesterday(self):
        midnight = date.Yesterday().startOfDay()
        self.task.add_effort(
            effort.Effort(
                self.task, start=midnight, stop=midnight + date.TWO_HOURS
            )
        )
        self.expect_not_in_csv("Today")
