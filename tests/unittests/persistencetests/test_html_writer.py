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
import io
import os
import test
from taskcoachlib import persistence, gui, render
from taskcoachlib.domain import task, category, effort, date
from taskcoachlib.config import settings


class HTMLWriterTestCase(test.WxTestCase):
    tree_mode = "Subclass responsibility"
    filename = "Subclass responsibility"

    def setUp(self):
        super().setUp()
        self.fd = io.StringIO()
        self.writer = persistence.HTMLWriter(self.fd, self.filename)
        self.task_file = persistence.TaskFile()
        self.task = task.Task("Task subject")
        self.task_file.tasks().append(self.task)
        self.viewer = self.create_viewer()

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()
        css_filename = self.filename + ".css"
        if os.path.exists(css_filename):
            os.remove(css_filename)

    def create_viewer(self):
        raise NotImplementedError

    def __write_and_read(self, selection_only):
        self.writer.write(self.viewer, selection_only, True)
        return self.fd.getvalue()

    def expect_in_html(self, *html_fragments, **kwargs):
        selection_only = kwargs.pop("selection_only", False)
        html = self.__write_and_read(selection_only)
        for html_fragment in html_fragments:
            self.assertTrue(
                html_fragment in html, "%s not in %s" % (html_fragment, html)
            )

    def expect_not_in_html(self, *html_fragments, **kwargs):
        selection_only = kwargs.pop("selection_only", False)
        html = self.__write_and_read(selection_only)
        for html_fragment in html_fragments:
            self.assertFalse(
                html_fragment in html, "%s in %s" % (html_fragment, html)
            )

    def select_item(self, items):
        self.viewer.widget.select(items)


class CommonTestsMixin:
    def test_html(self):
        self.expect_in_html("<html>\n", "</html>\n")

    def test_header(self):
        self.expect_in_html("  <head>\n", "  </head>\n")

    def test_style(self):
        self.expect_in_html('    <style type="text/css">\n', "    </style>\n")

    def test_body(self):
        self.expect_in_html("  <body>\n", "  </body>\n")


class TaskWriterTestCase(HTMLWriterTestCase):
    def create_viewer(self):
        settings.set("taskviewer", "treemode", self.tree_mode)
        return gui.viewer.TaskViewer(self.frame, self.task_file)


class TaskTestsMixin(CommonTestsMixin):
    def test_task_subject(self):
        self.expect_in_html(">Task subject<")

    def test_write_selection_only(self):
        self.expect_not_in_html(">Task subject<", selection_only=True)

    def test_write_selection_only_selected_child(self):
        child = task.Task("Child")
        self.task.add_child(child)
        self.task_file.tasks().append(child)
        self.select_item([child])
        self.expect_in_html(">Task subject<")

    def test_column_style(self):
        self.expect_in_html("      .subject {text-align: left}\n")

    def test_sort_indicator(self):
        self.expect_in_html('id="sorted"')
        if not self.filename:
            self.expect_in_html("<u>")

    def expect_row_style(self, style):
        """The task's row, after the master loop's pass, has style: the
        export writes colours inline."""
        test.styled(self.task)
        self.expect_in_html('<tr style="%s">' % style)

    def test_completed_task(self):
        self.task.set_completion_date_time()
        self.expect_row_style("color: #008a00")

    def test_foreground_color_from_settings(self):
        settings.set("fgcolor", "completedtasks", wx.RED)
        self.task.set_completion_date_time()
        self.expect_row_style("color: #ff0000")

    def test_overdue_task(self):
        self.task.set_due_date_time(date.Yesterday())
        self.expect_row_style("color: #ff0000")

    def test_task_due_soon(self):
        self.task.set_due_date_time(date.Now() + date.ONE_HOUR)
        self.expect_row_style("color: #ff8000")

    def test_inactive_task(self):
        self.task.set_planned_start_date_time(date.Tomorrow())
        self.expect_row_style("color: #767676")

    def test_late_task(self):
        self.task.set_planned_start_date_time(date.Yesterday())
        self.expect_row_style("color: #a020f0")

    def test_task_background_color(self):
        self.task.set_actual_start_date_time(date.Now())
        self.task.set_background_color(wx.RED)
        self.expect_row_style("color: #000000; background: #ff0000")

    def test_task_has_category_background_color(self):
        self.task.set_actual_start_date_time(date.Now())
        cat = category.Category("cat", bg_color=wx.RED)
        self.task.add_category(cat)
        self.expect_row_style("color: #000000; background: #ff0000")

    def test_category_background_color_as_tuple(self):
        self.task.set_actual_start_date_time(date.Now())
        cat = category.Category("cat", bg_color=(255, 0, 0))
        self.task.add_category(cat)
        self.expect_row_style("color: #000000; background: #ff0000")

    def test_css_link(self):
        if self.filename:
            self.expect_in_html(
                '<link href="filename.css" rel="stylesheet" '
                'type="text/css" media="screen">'
            )
        else:
            self.expect_not_in_html("stylesheet")

    def test_os_error_while_writing_css(self):
        def open(*args):
            raise IOError

        self.writer._write_css(open=open)


class TaskListTestsMixin:
    def test_task_description(self):
        self.task.set_description("Task description")
        self.viewer.show_column_by_name("description")
        self.expect_in_html(">Task description<")

    def test_task_description_with_new_line(self):
        self.task.set_description("Line1\nLine2")
        self.viewer.show_column_by_name("description")
        self.expect_in_html(">Line1<br>Line2<")

    def test_creation_date_time(self):
        self.viewer.show_column_by_name("creationDateTime")
        self.expect_in_html(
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
        self.expect_not_in_html("1/1/1")

    def test_modification_date_time(self):
        self.task.set_modification_datetime(
            date.DateTime(2012, 1, 1, 10, 0, 0)
        )
        self.viewer.show_column_by_name("modificationDateTime")
        self.expect_in_html(
            render.date_time(
                self.task.modification_date_time(), human_readable=False
            )
        )

    def test_missing_modification_date_time(self):
        self.viewer.show_column_by_name("modificationDateTime")
        self.expect_in_html(
            render.date_time(
                self.task.modification_date_time(), human_readable=False
            )
        )
        self.expect_not_in_html("1/1/1")


class TaskListExportTest(
    TaskTestsMixin, TaskListTestsMixin, TaskWriterTestCase
):
    tree_mode = False
    filename = "filename"


class TaskListPrintTest(
    TaskTestsMixin, TaskListTestsMixin, TaskWriterTestCase
):
    tree_mode = False
    filename = ""


class TaskTreeExportTest(TaskTestsMixin, TaskWriterTestCase):
    tree_mode = True
    filename = "filename"


class TaskTreePrintTest(TaskTestsMixin, TaskWriterTestCase):
    tree_mode = True
    filename = ""


class EffortWriterTestCase(CommonTestsMixin, HTMLWriterTestCase):
    filename = "filename"

    def setUp(self):
        super().setUp()
        now = date.DateTime.now()
        self.task.add_effort(
            effort.Effort(self.task, start=now, stop=now + date.ONE_SECOND)
        )

    def create_viewer(self):
        return gui.viewer.EffortViewer(self.frame, self.task_file)

    def test_task_subject(self):
        self.expect_in_html(">Task subject<")

    def test_effort_duration(self):
        self.expect_in_html(">0:00:01<")

    def test_column_style(self):
        self.expect_in_html("      .task {text-align: left}\n")


class CategoryWriterTestsMixin(CommonTestsMixin):
    def test_category_subject(self):
        self.expect_in_html(">Category<")

    def test_category_background_color(self):
        self.category.set_background_color(wx.RED)
        test.styled(self.category)
        self.expect_in_html('<tr style="background: #ff0000">')


class CategoryWriterTestCase(HTMLWriterTestCase):
    def setUp(self):
        super().setUp()
        self.category = category.Category("Category")
        self.task_file.categories().append(self.category)

    def create_viewer(self):
        return gui.viewer.CategoryViewer(self.frame, self.task_file)


class CategoryWriterExportTest(
    CategoryWriterTestsMixin, CategoryWriterTestCase
):
    filename = "filename"


class CategoryWriterPrintTest(
    CategoryWriterTestsMixin, CategoryWriterTestCase
):
    filename = ""
