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
import io
import re
import time
import datetime
from taskcoachlib import persistence, gui, meta
from taskcoachlib.domain import category, task, effort, date
from taskcoachlib.config import settings


class VCalTestCase(test.WxTestCase):
    selection_only = "Subclass responsibility"

    def setUp(self):
        super().setUp()
        self.fd = io.StringIO()  # The app writes text (codecs.open)
        self.writer = persistence.ICalendarWriter(self.fd)
        self.task_file = persistence.TaskFile()

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()

    def write_and_read(self):
        self.writer.write(self.viewer, self.selection_only)
        return self.fd.getvalue()

    def select_items(self, items):
        self.viewer.select(items)

    def number_of_selected_items(self):
        return len(self.viewer.curselection())

    def number_of_visible_items(self):
        return self.viewer.size()


class VCalendarCommonTestsMixin:
    def test_start(self):
        self.assertEqual("BEGIN:VCALENDAR", self.vcal_file.split("\r\n")[0])

    def test_version(self):
        self.assertEqual("VERSION:2.0", self.vcal_file.split("\r\n")[1])

    def test_prod_id(self):
        domain = meta.url.split("://", 1)[1].strip("/")
        self.assertEqual(
            "PRODID:-//%s//NONSGML %s V%s//EN"
            % (domain, meta.name, meta.version),
            self.vcal_file.split("\r\n")[2],
        )

    def test_end(self):
        self.assertEqual("END:VCALENDAR", self.vcal_file.split("\r\n")[-2])


class VCalEffortWriterTestCase(VCalTestCase):
    def setUp(self):
        super().setUp()
        self.task1 = task.Task("Task 1")
        self.effort1 = effort.Effort(
            self.task1,
            description="Description",
            start=date.DateTime(2000, 1, 1, 1, 1, 1),
            stop=date.DateTime(2000, 2, 2, 2, 2, 2),
        )
        self.effort2 = effort.Effort(self.task1)
        self.task1.add_effort(self.effort1)
        self.task1.add_effort(self.effort2)
        self.task_file.tasks().extend([self.task1])
        self.viewer = gui.viewer.EffortViewer(self.frame, self.task_file)
        self.viewer.widget.select([self.effort1])
        self.vcal_file = self.write_and_read()


class VCalEffortCommonTestsMixin(VCalendarCommonTestsMixin):
    def test_begin_vevent(self):
        self.assertEqual(
            self.expected_number_of_items(),
            self.vcal_file.count("BEGIN:VEVENT"),
        )

    def test_end_vevent(self):
        self.assertEqual(
            self.expected_number_of_items(), self.vcal_file.count("END:VEVENT")
        )

    def test_effort_subject(self):
        self.assertTrue("SUMMARY:Task 1" in self.vcal_file)

    def test_effort_description(self):
        self.assertTrue("DESCRIPTION:Description" in self.vcal_file)

    def test_effort_start(self):
        start_local = date.DateTime(2000, 1, 1, 1, 1, 1)
        start_utc = datetime.datetime.fromtimestamp(
            time.mktime(start_local.timetuple()), datetime.timezone.utc
        )
        self.assertIn(
            "DTSTART:%04d%02d%02dT%02d%02d%02dZ"
            % (
                start_utc.year,
                start_utc.month,
                start_utc.day,
                start_utc.hour,
                start_utc.minute,
                start_utc.second,
            ),
            self.vcal_file,
        )

    def test_effort_end(self):
        end_local = date.DateTime(2000, 2, 2, 2, 2, 2)
        end_utc = datetime.datetime.fromtimestamp(
            time.mktime(end_local.timetuple()), datetime.timezone.utc
        )
        self.assertIn(
            "DTEND:%04d%02d%02dT%02d%02d%02dZ"
            % (
                end_utc.year,
                end_utc.month,
                end_utc.day,
                end_utc.hour,
                end_utc.minute,
                end_utc.second,
            ),
            self.vcal_file,
        )

    def test_effort_id(self):
        self.assertTrue("UID:%s" % self.effort1.id() in self.vcal_file)


class VCalEffortWriterTest(
    VCalEffortWriterTestCase, VCalEffortCommonTestsMixin
):
    selection_only = False

    def expected_number_of_items(self):
        return self.number_of_visible_items()


class VCalEffortWriterSelectionOnlyTest(
    VCalEffortWriterTestCase, VCalEffortCommonTestsMixin
):
    selection_only = True

    def expected_number_of_items(self):
        return self.number_of_selected_items()


class VCalTaskWriterTestCase(VCalTestCase):
    tree_mode = "Subclass responsibility"

    def setUp(self):
        super().setUp()
        self.task1 = task.Task(
            "Task subject 1",
            description="Task description 1",
            percentage_complete=56,
            creation_date_time=date.DateTime.min,
        )
        self.task2 = task.Task(
            "Task subject 2黑",
            description="Task description 2\nwith newline\n微软雅黑",
            modification_date_time=date.DateTime(2012, 1, 1),
        )
        self.task_file.tasks().extend([self.task1, self.task2])
        settings.set("taskviewer", "treemode", self.tree_mode)
        self.viewer = gui.viewer.TaskViewer(self.frame, self.task_file)
        self.select_items([self.task2])
        self.vcal_file = self.write_and_read()


class VCalTaskCommonTestsMixin(VCalendarCommonTestsMixin):
    def test_task_subject(self):
        self.assertTrue("SUMMARY:Task subject 2" in self.vcal_file)

    def test_task_description(self):
        self.assertTrue(
            "DESCRIPTION:Task description 2\\nwith newline\\n微软雅黑\r\n"
            in self.vcal_file,
            self.vcal_file,
        )

    def test_number(self):
        self.assertEqual(
            self.expected_number_of_items(),
            self.vcal_file.count("BEGIN:VTODO"),
        )

    def test_task_id(self):
        self.assertTrue("UID:%s" % self.task2.id() in self.vcal_file)

    def test_creation_date_time(self):
        creation_datetime = persistence.icalendar.ical.fmt_date_time(
            self.task2.creation_date_time()
        )
        self.assertTrue("CREATED:%s" % creation_datetime in self.vcal_file)

    def test_missing_creation_date_time(self):
        self.assertEqual(1, self.vcal_file.count("CREATED:"))

    def test_modification_date_time(self):
        modification_datetime = persistence.icalendar.ical.fmt_date_time(
            date.DateTime(2012, 1, 1)
        )
        self.assertTrue(
            "LAST-MODIFIED:%s" % modification_datetime in self.vcal_file
        )

    def test_missing_modification_date_time(self):
        self.assertEqual(1, self.vcal_file.count("LAST-MODIFIED"))


class TestSelectionOnlyMixin(VCalTaskCommonTestsMixin):
    selection_only = True

    def expected_number_of_items(self):
        return self.number_of_selected_items()


class TestSelectionList(TestSelectionOnlyMixin, VCalTaskWriterTestCase):
    tree_mode = False


class TestSelectionTree(TestSelectionOnlyMixin, VCalTaskWriterTestCase):
    tree_mode = True


class TestNotSelectionOnlyMixin(VCalTaskCommonTestsMixin):
    selection_only = False

    def expected_number_of_items(self):
        return self.number_of_visible_items()

    def test_percentage_complete(self):
        self.assertTrue("PERCENT-COMPLETE:56" in self.vcal_file)


class TestNotSelectionList(TestNotSelectionOnlyMixin, VCalTaskWriterTestCase):
    tree_mode = False


class TestNotSelectionTree(TestNotSelectionOnlyMixin, VCalTaskWriterTestCase):
    tree_mode = True


class FoldTest(test.TestCase):
    def setUp(self):
        super().setUp()
        self.fold = persistence.icalendar.ical.fold

    def test_empty_text(self):
        self.assertEqual("", self.fold([]))

    def test_dont_fold_a_short_line(self):
        self.assertEqual("Short line\r\n", self.fold(["Short line"]))

    def test_fold_a_long_line(self):
        self.assertEqual(
            "Long \r\n line\r\n", self.fold(["Long line"], linewidth=5)
        )

    def test_fold_a_really_long_line(self):
        self.assertEqual(
            "Long\r\n  li\r\n ne\r\n", self.fold(["Long line"], linewidth=4)
        )

    def test_fold_two_short_lines(self):
        self.assertEqual("Short line\r\n" * 2, self.fold(["Short line"] * 2))

    def test_fold_two_long_lines(self):
        self.assertEqual(
            "Long \r\n line\r\n" * 2, self.fold(["Long line"] * 2, linewidth=5)
        )

    def test_the_width_is_in_octets_and_no_character_is_split(self):
        folded = self.fold(["SUMMARY:" + "微软雅黑" * 20])
        lines = folded.split("\r\n")
        self.assertLessEqual(
            max(len(line.encode("utf-8")) for line in lines), 75
        )
        self.assertEqual(
            "SUMMARY:" + "微软雅黑" * 20 + "\r\n",
            folded.replace("\r\n ", ""),
        )


class TextValueTest(test.TestCase):
    """Text as calendar programs read it back (RFC 5545, 3.3.11)."""

    def lines(self, vcal, name):
        unfolded = vcal.replace("\r\n ", "")
        return [
            line
            for line in unfolded.split("\r\n")
            if line.startswith(name + ":")
        ]

    def exported(self, item, name):
        write = (
            persistence.icalendar.ical.vcal_from_effort
            if isinstance(item, effort.Effort)
            else persistence.icalendar.ical.vcal_from_task
        )
        return self.lines(write(item, encoding=False), name)

    def test_line_breaks_are_kept(self):
        for line_break in ("\n", "\r\n", "\r"):
            self.assertEqual(
                "One\\n\\nTwo",
                persistence.icalendar.ical.escape_text(
                    "One" + line_break * 2 + "Two"
                ),
            )

    def test_a_task(self):
        item = task.Task("A, b; c", description="Milk\nC:\\new, d")
        self.assertEqual(
            ["SUMMARY:A\\, b\\; c"], self.exported(item, "SUMMARY")
        )
        self.assertEqual(
            ["DESCRIPTION:Milk\\nC:\\\\new\\, d"],
            self.exported(item, "DESCRIPTION"),
        )

    def test_an_effort(self):
        of_task = task.Task("A, b")  # An effort does not keep its task
        item = effort.Effort(of_task, description="One\nTwo")
        self.assertEqual(["SUMMARY:A\\, b"], self.exported(item, "SUMMARY"))
        self.assertEqual(
            ["DESCRIPTION:One\\nTwo"], self.exported(item, "DESCRIPTION")
        )

    def test_a_category_with_a_comma_stays_one(self):
        item = task.Task("A")
        item.add_category(category.Category("Home, garden"))
        self.assertEqual(
            ["CATEGORIES:Home\\, garden"], self.exported(item, "CATEGORIES")
        )
        item.add_category(category.Category("Work"))
        [line] = self.exported(item, "CATEGORIES")
        self.assertEqual(
            {"Home\\, garden", "Work"},
            set(re.split(r"(?<!\\),", line.removeprefix("CATEGORIES:"))),
        )

    def test_a_colon_is_not_escaped(self):
        self.assertEqual("a:b", persistence.icalendar.ical.escape_text("a:b"))
