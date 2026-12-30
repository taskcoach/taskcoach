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

from taskcoachlib import patterns
from taskcoachlib.domain import task, effort, date
import test


class FakeEffortAggregator:
    def __init__(self, composite):
        self.composite = composite
        patterns.Publisher().register_observer(
            self.on_time_spent_changed,
            task.Task.time_spent_changed_event_type(),
        )
        patterns.Publisher().register_observer(
            self.on_hourly_fee_changed,
            task.Task.hourly_fee_changed_event_type(),
        )

    def on_hourly_fee_changed(self, event):
        self.composite.revenue_changed()

    def on_time_spent_changed(self, event):
        self.composite.time_spent_changed()


class CompositeEffortWithRoundingTest(test.TestCase):
    def setUp(self):
        self.task = task.Task(subject="task")
        self.effort1 = effort.Effort(
            self.task,
            date.DateTime(2004, 1, 1, 11, 0, 0),
            date.DateTime(2004, 1, 1, 11, 0, 45),
        )
        self.effort2 = effort.Effort(
            self.task,
            date.DateTime(2004, 1, 1, 12, 0, 0),
            date.DateTime(2004, 1, 1, 12, 0, 45),
        )
        self.effort3 = effort.Effort(
            self.task,
            date.DateTime(2004, 1, 1, 13, 0, 0),
            date.DateTime(2004, 1, 1, 13, 0, 45),
        )
        self.effort4 = effort.Effort(
            self.task,
            date.DateTime(2004, 1, 1, 13, 0, 0),
            date.DateTime(2004, 1, 1, 13, 0, 10),
        )
        self.composite = effort.CompositeEffort(
            self.task,
            date.DateTime(2004, 1, 1, 0, 0, 0),
            date.DateTime(2004, 1, 1, 23, 59, 59),
        )
        self.task.add_effort(self.effort1)
        self.task.add_effort(self.effort2)
        self.task.add_effort(self.effort3)
        self.task.add_effort(self.effort4)

    def test_round_total(self):
        self.assertEqual(
            self.composite.total_time_spent(recursive=True, rounding=60),
            date.TimeDelta(seconds=3 * 60),
        )

    def test_round_total_up(self):
        self.assertEqual(
            self.composite.total_time_spent(
                recursive=True, rounding=60, round_up=True
            ),
            date.TimeDelta(seconds=4 * 60),
        )


class CompositeEffortTest(test.TestCase):
    def setUp(self):
        self.task = task.Task(subject="task")
        self.effort1 = effort.Effort(
            self.task,
            date.DateTime(2004, 1, 1, 11, 0, 0),
            date.DateTime(2004, 1, 1, 12, 0, 0),
        )
        self.effort2 = effort.Effort(
            self.task,
            date.DateTime(2004, 1, 1, 13, 0, 0),
            date.DateTime(2004, 1, 1, 14, 0, 0),
        )
        self.effort3 = effort.Effort(
            self.task,
            date.DateTime(2004, 1, 11, 13, 0, 0),
            date.DateTime(2004, 1, 11, 14, 0, 0),
        )
        self.tracked_effort = effort.Effort(
            self.task, date.DateTime(2004, 1, 1, 9, 0, 0)
        )
        self.composite = effort.CompositeEffort(
            self.task,
            date.DateTime(2004, 1, 1, 0, 0, 0),
            date.DateTime(2004, 1, 1, 23, 59, 59),
        )
        self.fake_aggregator = FakeEffortAggregator(self.composite)

    def test_initial_length(self):
        self.assertEqual(0, len(self.composite))

    def test_initial_duration(self):
        self.assertEqual(date.TimeDelta(), self.composite.total_time_spent())

    def test_initial_tracking_state(self):
        self.assertFalse(self.composite.is_being_tracked())

    def test_initial_tracking_state_when_task_is_tracked(self):
        self.task.add_effort(self.tracked_effort)
        composite = effort.CompositeEffort(
            self.task, self.composite.get_start(), self.composite.get_stop()
        )
        self.assertTrue(composite.is_being_tracked())

    def test_duration_for_single_effort(self):
        self.task.add_effort(self.effort1)
        self.assertEqual(
            self.effort1.time_spent(), self.composite.total_time_spent()
        )

    def test_add_effort_outside_period_to_task(self):
        effort_outside_period = effort.Effort(
            self.task,
            date.DateTime(2004, 1, 11, 13, 0, 0),
            date.DateTime(2004, 1, 11, 14, 0, 0),
        )
        self.task.add_effort(effort_outside_period)
        self.assertEqual(date.TimeDelta(), self.composite.total_time_spent())

    def test_add_effort_with_start_time_equal_to_start_of_period_to_task(self):
        effort_same_start_time = effort.Effort(
            self.task,
            date.DateTime(2004, 1, 1, 0, 0, 0),
            date.DateTime(2004, 1, 1, 14, 0, 0),
        )
        self.task.add_effort(effort_same_start_time)
        self.assertEqual(
            effort_same_start_time.time_spent(),
            self.composite.total_time_spent(),
        )

    def test_add_effort_with_start_time_equal_to_end_of_period_to_task(self):
        effort_same_stop_time = effort.Effort(
            self.task,
            date.DateTime(2004, 1, 1, 23, 59, 59),
            date.DateTime(2004, 1, 2, 1, 0, 0),
        )
        self.task.add_effort(effort_same_stop_time)
        self.assertEqual(
            effort_same_stop_time.time_spent(),
            self.composite.total_time_spent(),
        )

    def test_add_tracked_effort_to_task_does_not_cause_list_empty_notification(
        self,
    ):
        events = test.ChangeRecorder(
            effort.CompositeEffort.composite_empty_event_type()
        )
        self.task.add_effort(
            effort.Effort(self.task, self.composite.get_start())
        )
        self.assertFalse(events)

    def test_add_effort_notification(self):
        events = test.ChangeRecorder(
            effort.Effort.duration_changed_event_type()
        )
        self.task.add_effort(self.effort1)
        self.assertEqual(
            [(self.composite.total_time_spent(), self.composite)], events
        )

    def test_remove_effort_from_task(self):
        self.task.add_effort(self.effort1)
        self.task.remove_effort(self.effort1)
        self.assertEqual(date.TimeDelta(), self.composite.total_time_spent())

    def test_remove_effort_notification(self):
        self.task.add_effort(self.effort1)
        events = test.ChangeRecorder(
            effort.CompositeEffort.composite_empty_event_type()
        )
        self.task.remove_effort(self.effort1)
        self.assertEqual([self.composite], events)

    def test_duration(self):
        self.task.add_effort(self.effort1)
        self.assertEqual(
            self.effort1.time_spent(), self.composite.total_time_spent()
        )

    def test_duration_two_efforts(self):
        self.task.add_effort(self.effort1)
        self.task.add_effort(self.effort2)
        self.assertEqual(
            self.effort1.time_spent() + self.effort2.time_spent(),
            self.composite.total_time_spent(),
        )

    def test_revenue(self):
        self.task.set_hourly_fee(100)
        self.task.add_effort(self.effort1)
        self.assertEqual(100, self.composite.revenue())

    def test_revenue_two_efforts(self):
        self.task.set_hourly_fee(100)
        self.task.add_effort(self.effort1)
        self.task.add_effort(self.effort2)
        self.assertEqual(200, self.composite.revenue())

    def test_that_an_hourly_fee_change_causes_a_revenue_notification(self):
        self.task.add_effort(self.effort1)
        events = test.ChangeRecorder(
            effort.Effort.revenue_changed_event_type()
        )
        self.task.set_hourly_fee(100)
        self.assertTrue((100.0, self.composite) in events)

    def test_is_being_tracked(self):
        self.task.add_effort(self.effort1)
        self.effort1.set_stop(date.DateTime())
        self.assertTrue(self.composite.is_being_tracked())

    def test_change_start_time_of_effort_keep_within_period(self):
        self.task.add_effort(self.effort1)
        self.effort1.set_start(self.effort1.get_start() + date.ONE_HOUR)
        self.assertEqual(
            self.effort1.time_spent(), self.composite.total_time_spent()
        )

    def test_change_start_time_of_effort_keep_within_period_no_notification(
        self,
    ):
        self.task.add_effort(self.effort1)
        events = test.ChangeRecorder(
            effort.Effort.duration_changed_event_type()
        )
        self.effort1.set_start(self.effort1.get_start() + date.ONE_HOUR)
        self.assertFalse(
            (self.composite.total_time_spent(), self.composite) in events
        )

    def test_change_start_time_of_effort_move_outside_periode(self):
        self.task.add_effort(self.effort1)
        self.effort1.set_start(
            self.effort1.get_start() + date.TimeDelta(days=2)
        )
        self.assertEqual(date.TimeDelta(), self.composite.total_time_spent())

    def test_change_stop_time_of_effort_keep_within_period(self):
        self.task.add_effort(self.effort1)
        self.effort1.set_stop(self.effort1.get_stop() + date.ONE_HOUR)
        self.assertEqual(
            self.effort1.time_spent(), self.composite.total_time_spent()
        )

    def test_change_stop_time_of_effort_move_outside_period(self):
        self.task.add_effort(self.effort1)
        self.effort1.set_stop(self.effort1.get_stop() + date.TimeDelta(days=2))
        self.assertEqual(
            self.effort1.time_spent(), self.composite.total_time_spent()
        )

    def test_change_stop_time_of_effort_move_outside_period_notification(self):
        self.task.add_effort(self.effort1)
        events = test.ChangeRecorder(
            effort.Effort.duration_changed_event_type()
        )
        self.effort1.set_stop(self.effort1.get_stop() + date.TimeDelta(days=2))
        self.assertFalse(
            (self.composite.total_time_spent(), self.composite) in events
        )

    def test_change_stop_time_of_effort_no_notification(self):
        self.task.add_effort(self.effort1)
        events = test.ChangeRecorder(
            effort.Effort.duration_changed_event_type()
        )
        self.effort1.set_stop(self.effort1.get_stop() + date.ONE_HOUR)
        self.assertFalse(
            (self.composite.total_time_spent(), self.composite) in events
        )

    def test_change_start_time_of_effort_move_inside_period(self):
        self.task.add_effort(self.effort3)
        self.effort3.set_start(self.composite.get_start())
        self.assertEqual(
            self.effort3.time_spent(), self.composite.total_time_spent()
        )

    def test_empty_notification(self):
        events = test.ChangeRecorder(
            effort.CompositeEffort.composite_empty_event_type()
        )
        self.task.add_effort(self.effort1)
        self.task.remove_effort(self.effort1)
        self.assertEqual([self.composite], events)

    def test_change_task(self):
        self.task.add_effort(self.effort1)
        self.effort1.set_task(task.Task())
        self.assertEqual(date.TimeDelta(), self.composite.total_time_spent())

    def test_change_task_empty_notification(self):
        events = test.ChangeRecorder(
            effort.CompositeEffort.composite_empty_event_type()
        )
        self.task.add_effort(self.effort1)
        self.effort1.set_task(task.Task())
        self.assertEqual([self.composite], events)

    def test_get_description_zero_efforts(self):
        self.assertEqual("", self.composite.description())

    def test_get_description_one_effort(self):
        self.task.add_effort(self.effort1)
        for description in ("", "Description"):
            self.effort1.set_description(description)
            self.assertEqual(description, self.composite.description())

    def test_get_description_two_efforts(self):
        self.task.add_effort(self.effort1)
        self.task.add_effort(self.effort2)
        for description1, description2 in (
            ("", ""),
            ("descripion1", ""),
            ("", "description2"),
            ("description1", "description2"),
        ):
            self.effort1.set_description(description1)
            self.effort2.set_description(description2)
            if description1 and description2:
                seperator = "\n"
            else:
                seperator = ""
            expected_description = description1 + seperator + description2
            self.assertEqual(
                expected_description, self.composite.description()
            )


class CompositeEffortWithSubTasksTest(test.TestCase):
    def setUp(self):
        self.task = task.Task(subject="task")
        self.child = task.Task(subject="child")
        self.child2 = task.Task(subject="child2")
        self.task.add_child(self.child)
        self.task_effort = effort.Effort(
            self.task,
            date.DateTime(2004, 1, 1, 11, 0, 0),
            date.DateTime(2004, 1, 1, 12, 0, 0),
        )
        self.child_effort = effort.Effort(
            self.child,
            date.DateTime(2004, 1, 1, 11, 0, 0),
            date.DateTime(2004, 1, 1, 12, 0, 0),
        )
        self.child2_effort = effort.Effort(
            self.child2,
            date.DateTime(2004, 1, 1, 11, 0, 0),
            date.DateTime(2004, 1, 1, 12, 0, 0),
        )
        self.tracked_effort = effort.Effort(
            self.child, date.DateTime(2004, 1, 1, 9, 0, 0)
        )
        self.composite = effort.CompositeEffort(
            self.task,
            date.DateTime(2004, 1, 1, 0, 0, 0),
            date.DateTime(2004, 1, 1, 23, 59, 59),
        )
        self.fake_aggregator = FakeEffortAggregator(self.composite)

    def test_add_effort_to_child_task_notification(self):
        events = test.ChangeRecorder(
            effort.Effort.duration_changed_event_type()
        )
        self.child.add_effort(self.child_effort)
        self.assertTrue(
            (self.composite.total_time_spent(), self.composite) in events
        )

    def test_remove_effort_from_child_task(self):
        self.child.add_effort(self.child_effort)
        self.child.remove_effort(self.child_effort)
        self.assertEqual(date.TimeDelta(), self.composite.total_time_spent())

    def test_remove_effort_from_child_notification(self):
        self.child.add_effort(self.child_effort)
        events = test.ChangeRecorder(
            effort.CompositeEffort.composite_empty_event_type()
        )
        self.child.remove_effort(self.child_effort)
        self.assertEqual([self.composite], events)

    def test_duration(self):
        self.child.add_effort(self.child_effort)
        self.assertEqual(date.TimeDelta(), self.composite.total_time_spent())

    def test_recursive_duration(self):
        self.child.add_effort(self.child_effort)
        self.assertEqual(
            self.child_effort.time_spent(),
            self.composite.total_time_spent(recursive=True),
        )

    def test_duration_with_task_and_child_effort(self):
        self.task.add_effort(self.task_effort)
        self.child.add_effort(self.child_effort)
        self.assertEqual(
            self.task_effort.time_spent() + self.child_effort.time_spent(),
            self.composite.total_time_spent(recursive=True),
        )

    def test_add_effort_to_new_child(self):
        self.task.add_child(self.child2)
        self.child2.add_effort(self.child2_effort)
        self.assertEqual(
            self.child2_effort.time_spent(),
            self.composite.total_time_spent(recursive=True),
        )

    def test_add_child_with_effort(self):
        self.child2.add_effort(self.child2_effort)
        self.task.add_child(self.child2)
        self.assertEqual(
            self.child2_effort.time_spent(),
            self.composite.total_time_spent(recursive=True),
        )

    def test_add_effort_to_grand_child(self):
        self.task.add_child(self.child2)
        grand_child = task.Task(subject="grandchild")
        self.child2.add_child(grand_child)
        grand_child_effort = effort.Effort(
            grand_child,
            self.composite.get_start(),
            self.composite.get_start() + date.ONE_HOUR,
        )
        grand_child.add_effort(grand_child_effort)
        self.assertEqual(
            grand_child_effort.time_spent(),
            self.composite.total_time_spent(recursive=True),
        )

    def test_add_grand_child_with_effort(self):
        self.task.add_child(self.child2)
        grand_child = task.Task(subject="grandchild")
        grand_child_effort = effort.Effort(
            grand_child,
            self.composite.get_start(),
            self.composite.get_start() + date.ONE_HOUR,
        )
        grand_child.add_effort(grand_child_effort)
        self.child2.add_child(grand_child)
        self.assertEqual(
            grand_child_effort.time_spent(),
            self.composite.total_time_spent(recursive=True),
        )

    def test_remove_effort_from_added_child(self):
        self.task.add_child(self.child2)
        self.child2.add_effort(self.child2_effort)
        self.child2.remove_effort(self.child2_effort)
        self.assertEqual(
            date.TimeDelta(), self.composite.total_time_spent(recursive=True)
        )

    def test_remove_child_with_effort(self):
        self.child.add_effort(self.child_effort)
        self.task.remove_child(self.child)
        self.assertEqual(
            date.TimeDelta(), self.composite.total_time_spent(recursive=True)
        )

    def test_remove_child_with_effort_causes_empty_notification(self):
        events = test.ChangeRecorder(
            effort.CompositeEffort.composite_empty_event_type()
        )
        self.child.add_effort(self.child_effort)
        self.task.remove_child(self.child)
        self.assertEqual([self.composite], events)

    def test_change_start_time_of_child_effort_move_inside_period(self):
        child_effort = effort.Effort(self.child)
        self.child.add_effort(child_effort)
        child_effort.set_start(self.composite.get_start())
        # Make sure the next assertEqual cannot fail due to duration()
        # being called twice:
        child_effort.set_stop()
        self.assertEqual(
            child_effort.time_spent(),
            self.composite.total_time_spent(recursive=True),
        )

    def test_change_task(self):
        self.child.add_effort(self.child_effort)
        self.child_effort.set_task(task.Task())
        self.assertEqual(
            date.TimeDelta(), self.composite.total_time_spent(recursive=True)
        )


class CompositeEffortWithSubTasksRevenueTest(test.TestCase):
    def setUp(self):
        self.task = task.Task(subject="task")
        self.child = task.Task(subject="child")
        self.task.add_child(self.child)
        self.task_effort = effort.Effort(
            self.task,
            date.DateTime(2004, 1, 1, 11, 0, 0),
            date.DateTime(2004, 1, 1, 12, 0, 0),
        )
        self.child_effort = effort.Effort(
            self.child,
            date.DateTime(2004, 1, 1, 11, 0, 0),
            date.DateTime(2004, 1, 1, 12, 0, 0),
        )
        self.composite = effort.CompositeEffort(
            self.task,
            date.DateTime(2004, 1, 1, 0, 0, 0),
            date.DateTime(2004, 1, 1, 23, 59, 59),
        )
        self.fake_aggregator = FakeEffortAggregator(self.composite)
        self.task.add_effort(self.task_effort)
        self.child.add_effort(self.child_effort)

    def test_revenue_when_parent_has_hourly_fee(self):
        self.task.set_hourly_fee(100)
        self.assertEqual(
            self.task_effort.time_spent().hours() * 100,
            self.composite.revenue(),
        )

    def test_recursive_revenue_when_parent_has_hourly_fee(self):
        self.task.set_hourly_fee(100)
        self.assertEqual(
            self.task_effort.time_spent().hours() * 100,
            self.composite.revenue(recursive=True),
        )

    def test_revenue_when_child_has_hourly_fee(self):
        self.child.set_hourly_fee(100)
        self.assertEqual(0, self.composite.revenue())

    def test_recursive_revenue_when_child_has_hourly_fee(self):
        self.child.set_hourly_fee(100)
        self.assertEqual(
            self.child_effort.time_spent().hours() * 100,
            self.composite.revenue(recursive=True),
        )

    def test_revenue_when_child_and_parent_have_hourly_fees(self):
        self.child.set_hourly_fee(100)
        self.task.set_hourly_fee(200)
        self.assertEqual(
            self.task_effort.time_spent().hours() * 200,
            self.composite.revenue(),
        )

    def test_recursive_revenue_when_child_and_parent_have_hourly_fees(self):
        self.child.set_hourly_fee(100)
        self.task.set_hourly_fee(200)
        self.assertEqual(
            self.task_effort.time_spent().hours() * 200
            + self.child_effort.time_spent().hours() * 100,
            self.composite.revenue(recursive=True),
        )

    def test_revenue_when_parent_has_fixed_fee(self):
        self.task.set_fixed_fee(1000)
        self.assertEqual(0, self.composite.revenue())

    def test_recursive_revenue_when_parent_has_fixed_fee(self):
        self.task.set_fixed_fee(1000)
        self.assertEqual(0, self.composite.revenue(recursive=True))

    def test_revenue_when_child_has_fixed_fee(self):
        self.child.set_fixed_fee(1000)
        self.assertEqual(0, self.composite.revenue())

    def test_recursive_revenue_when_child_has_fixed_fee(self):
        self.child.set_fixed_fee(1000)
        self.assertEqual(0, self.composite.revenue(recursive=True))

    def test_revenue_when_parent_has_fixed_fee_and_multiple_efforts(self):
        self.task.set_fixed_fee(1000)
        self.task.add_effort(
            effort.Effort(
                self.task,
                date.DateTime(2005, 12, 12, 10, 0, 0),
                date.DateTime(2005, 12, 12, 12, 0, 0),
            )
        )
        self.assertEqual(0, self.composite.revenue())

    def test_revenue_when_child_has_fixed_fee_and_multiple_efforts(self):
        self.child.set_fixed_fee(1000)
        self.child.add_effort(
            effort.Effort(
                self.child,
                date.DateTime(2005, 12, 12, 10, 0, 0),
                date.DateTime(2005, 12, 12, 12, 0, 0),
            )
        )
        self.assertEqual(0, self.composite.revenue())

    def test_recursive_revenue_when_child_has_fixed_fee_and_multiple_efforts(
        self,
    ):
        self.child.set_fixed_fee(1000)
        self.child.add_effort(
            effort.Effort(
                self.child,
                date.DateTime(2005, 12, 12, 10, 0, 0),
                date.DateTime(2005, 12, 12, 12, 0, 0),
            )
        )
        self.assertEqual(0, self.composite.revenue(recursive=True))

    def test_revenue_with_mixture(self):
        self.child.set_fixed_fee(100)
        self.task.set_hourly_fee(1000)
        self.assertEqual(1000, self.composite.revenue(recursive=True))

    def test_that_an_hourly_fee_change_causes_a_revenue_notification(self):
        events = test.ChangeRecorder(
            effort.Effort.revenue_changed_event_type()
        )
        self.child.set_hourly_fee(100)
        self.assertTrue((0.0, self.composite) in events)
