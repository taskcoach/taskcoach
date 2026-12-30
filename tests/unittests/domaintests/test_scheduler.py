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

DESIGN NOTE (Scheduler Refactoring - 2024): The old Scheduler class has
been completely removed and replaced with a simpler GlobalTimer
architecture. See docs/SCHEDULERS.md for details.

GlobalTimer sends the Publisher event 'timer.second' every second
(source is the GlobalTimer, value is the tick timestamp).
"""

import os
import shutil
import tempfile

import test
import wx
from taskcoachlib import patterns
from taskcoachlib.domain import category, date, effort, task
from taskcoachlib.gui import scheduler


class GlobalTimerEventTest(test.WxTestCase):
    """Tests for the Publisher events published by GlobalTimer."""

    def setUp(self):
        super().setUp()
        self.timer = scheduler.GlobalTimer(self.frame)

    def tearDown(self):
        self.timer.close()
        super().tearDown()

    def tick(self):
        self.timer._on_tick()

    def test_tick_sends_only_timer_second(self):
        # Date and minute changes come from MasterScheduler
        for event_type in ("timer.second", "timer.minute", "timer.date"):
            self.register_observer(event_type)
        self.tick()
        self.assertEqual(
            ["timer.second"], [event.type() for event in self.events]
        )

    def test_event_source_is_the_timer_and_value_is_timestamp(self):
        self.register_observer("timer.second")
        before = date.DateTime.now()
        self.tick()
        event = self.events[0]
        self.assertEqual(set([self.timer]), event.sources())
        self.assertTrue(before <= event.value() <= date.DateTime.now())

    def test_every_second_publishes_timer_second(self):
        self.register_observer("timer.second")
        self.tick()
        self.tick()
        self.assertEqual(2, len(self.events))

    def test_a_tick_after_its_window_is_gone_is_skipped(self):
        window = wx.Panel(self.frame)
        timer = scheduler.GlobalTimer(window)
        self.addCleanup(timer.close)
        self.register_observer("timer.second")
        window.Destroy()
        timer._on_tick()
        self.assertEqual([], self.events)

    def test_multiple_subscribers(self):
        events1 = []
        events2 = []

        class Subscriber:
            def __init__(self, events):
                self.events = events

            def on_second(self, event):
                self.events.append(event)

        subscriber1 = Subscriber(events1)
        subscriber2 = Subscriber(events2)
        for subscriber in (subscriber1, subscriber2):
            patterns.Publisher().register_observer(
                subscriber.on_second, event_type="timer.second"
            )
        self.tick()
        self.assertEqual(1, len(events1))
        self.assertEqual(1, len(events2))

    def test_remove_observer_stops_events(self):
        self.register_observer("timer.second")
        patterns.Publisher().remove_observer(
            self.on_event, event_type="timer.second"
        )
        self.tick()
        self.assertFalse(hasattr(self, "events") and self.events)


class MasterSchedulerEventTest(test.WxTestCase):
    """MasterScheduler sends scheduler.date and scheduler.minute after
    its tick's processing, as Publisher events."""

    def setUp(self):
        super().setUp()
        from taskcoachlib import persistence

        self.task_file = persistence.TaskFile()
        self.master = scheduler.MasterScheduler(self.task_file)

    def tearDown(self):
        self.master.shutdown()
        self.task_file.close()
        self.task_file.stop()
        super().tearDown()

    def second(self, timestamp):
        # The Publisher drops events without a source
        patterns.Event("timer.second", self, timestamp).send()

    def register_date_and_minute(self):
        for event_type in ("scheduler.date", "scheduler.minute"):
            self.register_observer(event_type)

    @staticmethod
    def today_at(hour, minute=0, second=0, days=0):
        # The scheduler starts out on the real current day
        now = date.DateTime.now()
        day = date.DateTime(now.year, now.month, now.day, hour, minute)
        return day + date.TimeDelta(days=days, seconds=second)

    def test_first_second_sends_only_the_minute(self):
        # Viewers were just drawn for today
        self.register_date_and_minute()
        self.second(self.today_at(10))
        self.assertEqual(
            ["scheduler.minute"], [event.type() for event in self.events]
        )

    def test_first_second_on_the_next_day_sends_the_date(self):
        # Started just before midnight: the viewers show yesterday
        self.register_date_and_minute()
        self.second(self.today_at(0, second=1, days=1))
        self.assertIn("scheduler.date", [e.type() for e in self.events])

    def test_new_day_sends_date_and_minute(self):
        self.second(self.today_at(23, 59, 59))
        self.register_date_and_minute()
        self.second(self.today_at(0, days=1))
        self.assertEqual(
            set(["scheduler.date", "scheduler.minute"]),
            set(event.type() for event in self.events),
        )

    def test_same_minute_sends_nothing(self):
        self.second(self.today_at(10))
        self.register_observer("scheduler.minute")
        self.second(self.today_at(10, 0, 30))
        self.assertEqual([], self.events)

    def test_a_pass_comes_between_its_two_events(self):
        # Viewers refresh the pass's changes once, after it
        for event_type in ("scheduler.aboutToPass", "scheduler.pass"):
            self.register_observer(event_type)
        self.second(self.today_at(10))  # The first tick's full loop
        self.assertEqual(
            ["scheduler.aboutToPass", "scheduler.pass"],
            [event.type() for event in self.events],
        )

    def test_a_failed_pass_still_sends_its_end(self):
        # Or the viewers would wait for it to refresh their rows
        self.register_observer("scheduler.pass")

        def failing_loop(timestamp):
            raise ValueError("loop bug")

        self.master._run_full = failing_loop  # The first tick's
        self.second(self.today_at(10))
        self.assertEqual(
            ["scheduler.pass"], [event.type() for event in self.events]
        )

    def test_failing_subscriber_does_not_stop_the_others(self):
        # Both fail: whichever runs first, the other still runs
        self.failed = []
        for observer in (self.on_minute_failing, self.on_minute_failing_too):
            patterns.Publisher().register_observer(
                observer, event_type="scheduler.minute"
            )
        self.second(self.today_at(10))
        self.assertEqual(["first", "second"], sorted(self.failed))

    def on_minute_failing(self, event):
        self.failed.append("first")
        raise ValueError("subscriber bug")

    def on_minute_failing_too(self, event):
        self.failed.append("second")
        raise ValueError("subscriber bug")


class MasterTimerListTest(test.WxTestCase):
    """The full loop runs only when the heap holds a due second
    (docs/MASTER_SCHEDULER_REFACTOR.md)."""

    start = date.DateTime(2026, 9, 27, 12, 0, 0)

    def setUp(self):
        super().setUp()
        from taskcoachlib import persistence

        self.task_file = persistence.TaskFile()
        self.master = scheduler.MasterScheduler(self.task_file)
        self.passes = []
        run_pass = self.master._run_pass

        def record_pass(timestamp):
            self.passes.append(timestamp)
            run_pass(timestamp)

        self.master._run_pass = record_pass
        self.task = task.Task(subject="task")
        self.task_file.tasks().append(self.task)
        self.now = self.start

    def tearDown(self):
        self.master.shutdown()
        self.task_file.close()
        self.task_file.stop()
        super().tearDown()

    def tick(self, seconds=1):
        self.now += date.TimeDelta(seconds=seconds)
        before = len(self.passes)
        patterns.Event("timer.second", self, self.now).send()
        return len(self.passes) > before

    def settle(self):
        """Tick until a tick runs no pass; return the passes run."""
        for count in range(10):
            if not self.tick():
                return count
        self.fail("the cascade does not settle")

    def test_first_tick_runs_the_loop(self):
        self.assertTrue(self.tick(0))

    def test_the_loop_styles_everything_owned(self):
        from taskcoachlib.domain import attachment, category, note

        red = (255, 0, 0, 255)

        def red_note():
            return note.Note(subject="note", fg_color=red)

        def red_attachment(**kwargs):
            return attachment.FileAttachment("a", fg_color=red, **kwargs)

        a_category = category.Category(
            "category", notes=[red_note()], attachments=[red_attachment()]
        )
        self.task_file.categories().append(a_category)
        task_note = red_note()
        task_note.add_attachment(red_attachment(notes=[red_note()]))
        self.task.add_note(task_note)
        owned = [
            a_category.notes()[0],
            a_category.attachments()[0],
            task_note.attachments()[0],
            task_note.attachments()[0].notes()[0],
        ]
        self.settle()
        self.assertEqual(
            [red] * 4, [tuple(each.effective_fg_color()) for each in owned]
        )

    def test_the_cascade_settles(self):
        self.assertGreater(self.settle(), 0)
        self.assertFalse(self.tick())

    def test_the_second_after_the_due_runs_the_loop(self):
        self.task.set_due_date_time(self.start + date.ONE_HOUR)
        self.settle()
        self.now = self.start + date.ONE_HOUR - date.ONE_SECOND
        self.assertFalse(self.tick())  # At the due: not overdue yet
        self.assertTrue(self.tick())
        self.assertEqual(task.status.overdue, self.task.computed_status())

    def test_one_pass_takes_every_due_second_and_leaves_the_next(self):
        self.settle()
        dues = [
            self.now + date.TimeDelta(seconds=seconds)
            for seconds in (-20, -10, 1)
        ]
        later = self.now + date.ONE_MINUTE
        added = [
            task.Task(subject="due", due_date_time=due)
            for due in dues + [later]
        ]
        self.task_file.tasks().extend(added)
        # One tick takes the past overdue seconds and this second's
        self.assertTrue(self.tick(2))
        self.assertEqual(
            [task.status.overdue] * 3,
            [each.computed_status() for each in added[:3]],
        )
        self.assertEqual(task.status.duesoon, added[3].computed_status())
        # The later second stays until its time
        self.settle()
        self.now = later - date.ONE_SECOND
        self.assertFalse(self.tick())
        self.assertTrue(self.tick())
        self.assertEqual(task.status.overdue, added[3].computed_status())

    def test_the_timer_list_holds_only_the_current_seconds(self):
        # A date edit replaces the task's entries (to do 57)
        self.settle()
        for hours in range(1, 500):
            self.task.set_due_date_time(
                self.start + date.TimeDelta(hours=hours)
            )
        current = self.task.timer_seconds(self.master._due_soon_hours())
        self.assertEqual(
            sorted(current.values()),
            [entry[0] for entry in self.master._timers],
        )

    def test_a_date_not_set_has_no_entry(self):
        self.settle()
        self.assertEqual([], self.master._timers)

    def test_a_deleted_task_leaves_the_timer_list(self):
        self.task.set_due_date_time(self.start + date.ONE_HOUR)
        self.task_file.tasks().remove(self.task)
        self.assertEqual([], self.master._timers)

    def test_a_colour_change_runs_the_loop_at_the_next_tick(self):
        self.settle()
        self.task.set_foreground_color(wx.RED)
        self.assertTrue(self.tick())

    def test_a_subject_change_runs_nothing(self):
        self.settle()
        self.task.set_subject("new subject")
        self.assertFalse(self.tick())

    def test_renaming_a_style_source_updates_the_source_text(self):
        # A category's name is its items' style source
        from taskcoachlib.domain import category

        work = category.Category("Work", fg_color=(255, 0, 0, 255))
        self.task_file.categories().append(work)
        self.task.add_category(work)
        self.settle()
        work.set_subject("Job")
        self.settle()
        self.assertEqual(
            "[Category] Job", self.task.effective_fg_color_source()
        )

    def test_a_fee_change_runs_nothing(self):
        # Nor the revenue it changes: the loop reads neither
        self.task.add_effort(
            effort.Effort(self.task, self.start - date.ONE_HOUR, self.start)
        )
        self.settle()
        self.task.set_hourly_fee(100)
        self.assertFalse(self.tick())

    def test_a_priority_change_runs_nothing(self):
        # Nor for the ancestors it names: the loop reads no priority
        self.settle()
        self.task.set_priority(5)
        self.assertFalse(self.tick())

    def test_a_blocked_tasks_subtask_looks_and_counts_inactive(self):
        # The ancestors' prerequisites count, in the styles and the
        # status bar as in the status column and the filters
        prerequisite = task.Task(subject="prerequisite")
        parent = task.Task(subject="parent", prerequisites=[prerequisite])
        child = task.Task(
            subject="child", planned_start_date_time=self.start - date.ONE_HOUR
        )
        parent.add_child(child)
        self.task_file.tasks().extend([prerequisite, parent])
        self.settle()
        counts = self.task_file.tasks().nr_of_tasks_per_status()
        self.assertEqual(
            (
                task.status.inactive,
                child.fg_color_for_status(task.status.inactive),
                0,
            ),
            (
                child.computed_status(),
                child.status_fg_color(),
                counts[task.status.late],
            ),
        )

    def test_expanding_runs_nothing(self):
        self.settle()
        self.task.expand()
        self.assertFalse(self.tick())

    def test_a_reminder_set_in_the_past_fires_at_the_next_tick(self):
        self.settle()
        self.register_observer("task.reminder.trigger")
        self.task.set_reminder(self.now - date.ONE_HOUR)
        self.tick()
        self.assertEqual(1, len(self.events))

    def test_an_added_task_runs_the_loop_at_its_due(self):
        self.settle()
        due = self.now + date.ONE_HOUR
        added = task.Task(subject="added", due_date_time=due)
        self.task_file.tasks().append(added)
        self.settle()
        self.now = due
        self.assertTrue(self.tick())
        self.assertEqual(task.status.overdue, added.computed_status())

    def test_setting_the_clock_back_runs_the_loop(self):
        self.settle()
        self.assertTrue(self.tick(-3600))


class FileReadTest(test.WxTestCase):
    """A file read or merged is processed at once, not at the next
    tick: the views first draw it with its statuses and styles."""

    red = (255, 0, 0, 255)

    def setUp(self):
        super().setUp()
        from taskcoachlib import persistence

        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory)
        self.filename = os.path.join(directory, "read.tsk")
        written = persistence.TaskFile()
        red = category.Category("red", fg_color=self.red)
        late = task.Task(
            subject="late",
            due_date_time=date.DateTime(2000, 1, 1),
            reminder=date.DateTime(2000, 1, 1),
        )
        late.add_category(red)
        written.categories().append(red)
        written.tasks().append(late)
        written.set_filename(self.filename)
        written.save()
        written.close()
        written.stop()
        self.task_file = persistence.TaskFile()
        self.master = scheduler.MasterScheduler(self.task_file)

    def tearDown(self):
        self.master.shutdown()
        self.task_file.close()
        self.task_file.stop()
        super().tearDown()

    def assert_styled(self):
        (late,) = self.task_file.tasks()
        self.assertEqual(
            (task.status.overdue, self.red),
            (late.computed_status(), tuple(late.effective_fg_color())),
        )

    def test_a_file_read_is_styled_before_the_next_tick(self):
        self.task_file.load(self.filename)
        self.assert_styled()

    def test_a_file_merged_is_styled_before_the_next_tick(self):
        self.task_file.merge(self.filename)
        self.assert_styled()

    def record(self, event_types):
        self.recorded = []
        for event_type in event_types:
            patterns.Publisher().register_observer(
                self.on_recorded, event_type=event_type
            )
        self.addCleanup(patterns.Publisher().remove_observer, self.on_recorded)
        return self.recorded

    def on_recorded(self, event):
        self.recorded.append(event)

    def computed_value_events(self):
        types = [task.Task.status_changed_event_type()]
        for kind in ("derived", "effective"):
            for field in ("fg_color", "bg_color", "icon", "font"):
                name = "%s_%s_changed_event_type" % (kind, field)
                types.append(getattr(task.Task, name)())
        return self.record(types)

    def on_read(self, event):
        (late,) = self.task_file.tasks()
        self.status_when_read = late.computed_status()

    def test_whoever_hears_the_file_was_read_finds_it_computed(self):
        # Observers of one notice run in no fixed order: the values
        # settle on an earlier one
        patterns.Publisher().register_observer(
            self.on_read, event_type="taskfile.justRead"
        )
        self.addCleanup(patterns.Publisher().remove_observer, self.on_read)
        notices = self.record(["taskfile.settle", "taskfile.justRead"])
        self.task_file.load(self.filename)
        self.assertEqual(
            (["taskfile.settle", "taskfile.justRead"], task.status.overdue),
            ([each.type() for each in notices], self.status_when_read),
        )

    def test_a_file_read_sends_no_computed_value_events(self):
        # The views are frozen and take every value anew once it is read
        events = self.computed_value_events()
        self.task_file.load(self.filename)
        self.assertEqual([], events)

    def test_a_reminder_due_at_a_read_still_fires(self):
        triggers = self.record(["task.reminder.trigger"])
        self.task_file.load(self.filename)
        self.assertEqual(1, len(triggers))

    def test_a_merge_sends_them(self):
        # The views are not frozen during a merge
        events = self.computed_value_events()
        self.task_file.merge(self.filename)
        self.assertTrue(events)
