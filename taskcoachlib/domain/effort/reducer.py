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
from taskcoachlib.domain import base, date, task
from . import composite
from . import effortlist
from . import effort


class EffortAggregator(
    patterns.SetDecorator, effortlist.EffortUICommandNamesMixin
):
    """This class observes an TaskList and aggregates the individual
    effort records to CompositeEfforts, e.g. per day or per week.
    Whenever a CompositeEffort becomes empty, for example because effort
    is deleted, it sends an 'empty' event so that the aggregator can
    remove the
    (now empty) CompositeEffort from itself."""

    def __init__(self, *args, **kwargs):
        self.__composites = {}
        self.__tracked_composites = set()
        aggregation = kwargs.pop("aggregation")
        assert aggregation in ("day", "week", "month")
        aggregation = aggregation.capitalize()
        self.__start_of_period = getattr(
            date.DateTime, "startOf%s" % aggregation
        )
        self.__end_of_period = getattr(date.DateTime, "endOf%s" % aggregation)
        super().__init__(*args, **kwargs)
        patterns.Publisher().register_observer(
            self.on_composite_empty,
            composite.CompositeEffort.composite_empty_event_type(),
        )
        patterns.Publisher().register_observer(
            self.on_task_efforts_changed,
            task.Task.efforts_changed_event_type(),
        )
        patterns.Publisher().register_observer(
            self.on_child_added_to_task,
            event_type=task.Task.add_child_event_type(),
        )
        patterns.Publisher().register_observer(
            self.on_child_removed_from_task,
            event_type=task.Task.remove_child_event_type(),
        )
        patterns.Publisher().register_observer(
            self.on_task_removed,
            self.observable().remove_item_event_type(),
            event_source=self.observable(),
        )
        patterns.Publisher().register_observer(
            self.on_effort_start_changed,
            effort.Effort.start_changed_event_type(),
        )
        patterns.Publisher().register_observer(
            self.on_effort_stop_changed,
            effort.Effort.stop_changed_event_type(),
        )
        patterns.Publisher().register_observer(
            self.on_hourly_fee_changed,
            task.Task.hourly_fee_changed_event_type(),
        )

    def detach(self):
        super().detach()
        patterns.Publisher().remove_observer(self.on_composite_empty)
        patterns.Publisher().remove_observer(self.on_task_efforts_changed)
        patterns.Publisher().remove_observer(self.on_child_added_to_task)
        patterns.Publisher().remove_observer(self.on_child_removed_from_task)
        patterns.Publisher().remove_observer(self.on_task_removed)
        patterns.Publisher().remove_observer(self.on_hourly_fee_changed)
        patterns.Publisher().remove_observer(self.on_effort_start_changed)
        patterns.Publisher().remove_observer(self.on_effort_stop_changed)

    def extend(self, efforts):
        for each_effort in efforts:
            each_effort.task().add_effort(each_effort)

    def remove_items(self, efforts):
        for each_effort in efforts:
            each_effort.task().remove_effort(each_effort)

    @patterns.event_source
    def extend_self(self, tasks, event=None):
        """extend_self is called when an item is added to the observed
        list. The default behavior of extend_self is to add the item
        to the observing list (i.e. this list) unchanged. We override
        the default behavior to first get the efforts from the task
        and then group the efforts by time period."""
        new_composites = []
        for each_task in tasks:
            new_composites.extend(
                self.__create_composites(each_task, each_task.efforts())
            )
        self.__extend_self_with_composites(new_composites, event=event)

    @patterns.event_source
    def __extend_self_with_composites(self, new_composites, event=None):
        """Add composites to the aggregator."""
        super().extend_self(new_composites, event=event)
        tracking = patterns.Event()
        for new_composite in new_composites:
            if new_composite.is_being_tracked():
                self.__tracked_composites.add(new_composite)
                tracking.add_source(
                    new_composite,
                    True,
                    type=effort.Effort.tracking_changed_event_type(),
                )
        tracking.send()

    @patterns.event_source
    def remove_items_from_self(self, tasks, event=None):
        """remove_items_from_self is called when an item is removed from
        the observed list. The default behavior of
        remove_items_from_self is to remove the item from the observing
        list (i.e. this list) unchanged. We override the default
        behavior to remove the
        tasks' efforts from the CompositeEfforts they are part of."""
        self.__remove_composites_from_self(
            self.__composites_to_remove(set(tasks)), event=event
        )

    @patterns.event_source
    def __remove_composites_from_self(self, composites_to_remove, event=None):
        """Remove composites from the aggregator."""
        self.__tracked_composites.difference_update(set(composites_to_remove))
        super().remove_items_from_self(composites_to_remove, event=event)

    def on_task_removed(self, event):
        """Whenever tasks are removed, find the composites that
        (did) contain effort of those tasks and update them."""
        affected_composites = self.__get_composites_for_tasks(event.values())
        for affected_composite in affected_composites:
            affected_composite._invalidate_cache()
            affected_composite.notify_observers_of_duration_or_empty()

    def on_task_efforts_changed(self, event):
        for sender in event.sources():
            # By identity, as in EffortList
            if any(sender is each for each in self.observable()):
                self.__task_efforts_changed(sender, *event.value(sender))

    def __task_efforts_changed(self, changed_task, new_efforts, old_efforts):
        efforts_added = [
            effort for effort in new_efforts if effort not in old_efforts
        ]
        efforts_removed = [
            effort for effort in old_efforts if effort not in new_efforts
        ]
        self.__extend_self_with_composites(
            self.__create_composites(changed_task, efforts_added)
        )
        for affected_composite in self.__get_composites_for_efforts(
            efforts_added + efforts_removed
        ):
            self.__update_tracked(affected_composite)
            affected_composite.time_spent_changed()

    def on_child_added_to_task(self, event):
        new_composites = []
        for each_task in event.sources():
            if each_task in self.observable():
                child = event.value(each_task)
                new_composites.extend(
                    self.__create_composites(
                        each_task, child.efforts(recursive=True)
                    )
                )
        self.__extend_self_with_composites(new_composites)

    def on_child_removed_from_task(self, event):
        parents = event.sources()
        ancestors = {
            ancestor for parent in parents for ancestor in parent.ancestors()
        }
        affected_composites = self.__get_composites_for_tasks(
            parents | ancestors | set(event.values())
        )
        for affected_composite in affected_composites:
            affected_composite._invalidate_cache()
            self.__update_tracked(affected_composite)
            affected_composite.notify_observers_of_duration_or_empty()

    def on_composite_empty(self, event):
        for empty in event.sources():
            if empty not in self:
                continue
            key = self.__key_for_composite(empty)
            if key in self.__composites:
                # A composite may already have been removed, e.g. when a
                # parent and child task have effort in the same period
                del self.__composites[key]
            self.__remove_composites_from_self([empty])

    def on_effort_start_changed(self, event):
        for moved in event.sources():
            key = self.__key_for_effort(moved)
            owner = moved.task()
            if owner in self.observable() and key not in self.__composites:
                self.__extend_self_with_composites(
                    self.__create_composites(owner, [moved])
                )
            for affected_composite in self.__get_composites_for_efforts(
                [moved]
            ):
                self.__update_tracked(affected_composite)
                affected_composite.time_spent_changed()

    def on_effort_stop_changed(self, event):
        for affected_composite in self.__get_composites_for_efforts(
            list(event.sources())
        ):
            self.__update_tracked(affected_composite)
            # The same efforts, another total
            affected_composite.notify_observers_of_duration_or_empty()

    def __update_tracked(self, composite):
        is_tracked = composite.is_being_tracked()
        was_tracked = composite in self.__tracked_composites
        if is_tracked and not was_tracked:
            self.__tracked_composites.add(composite)
        elif not is_tracked and was_tracked:
            self.__tracked_composites.remove(composite)

    def on_hourly_fee_changed(self, event):
        for affected_composite in self.__get_composites_for_tasks(
            event.sources()
        ):
            affected_composite.revenue_changed()

    def __get_composites_for_tasks(self, tasks):
        tasks = set(tasks)
        return [
            each_composite
            for each_composite in self
            if each_composite.task() in tasks
            or (
                each_composite.task().__class__.__name__ == "Total"
                and tasks & each_composite.tasks()
            )
        ]

    def __get_composites_for_efforts(self, efforts):
        efforts = set(efforts)
        return [
            each_composite
            for each_composite in self
            if set(each_composite._get_efforts()) & efforts
        ]

    def __create_composites(self, task, efforts):
        new_composites = []
        for each_effort in efforts:
            new_composites.extend(
                self.__create_composites_for_task(each_effort, task)
            )
            new_composites.extend(
                self.__create_composite_for_period(each_effort)
            )
        return new_composites

    def __create_composites_for_task(self, an_effort, task):
        new_composites = []
        for each_task in [task] + task.ancestors():
            key = self.__key_for_effort(an_effort, each_task)
            if key in self.__composites:
                self.__composites[key].add_effort(an_effort)
                continue
            new_composite = composite.CompositeEffort(*key)
            new_composite.add_effort(an_effort)
            self.__composites[key] = new_composite
            new_composites.append(new_composite)
        return new_composites

    def __create_composite_for_period(self, an_effort):
        key = self.__key_for_period(an_effort)
        if key in self.__composites:
            self.__composites[key].add_effort(an_effort)
            return []
        new_composite_per_period = composite.CompositeEffortPerPeriod(
            key[0], key[1], self.observable(), an_effort
        )
        self.__composites[key] = new_composite_per_period
        return [new_composite_per_period]

    def __composites_to_remove(self, removed_tasks):
        """The composites of the removed tasks and of their ancestors,
        but for an ancestor's that still has effort of another task."""
        keys = {
            self.__key_for_effort(each_effort, each_task)
            for removed_task in removed_tasks
            for each_effort in removed_task.efforts()
            for each_task in [removed_task] + removed_task.ancestors()
        }
        return [
            self.__composites.pop(key)
            for key in keys
            if key in self.__composites
            and not self.__has_effort_left(
                self.__composites[key], removed_tasks
            )
        ]

    def __has_effort_left(self, composite_effort, removed_tasks):
        return any(
            each_effort.task() not in removed_tasks
            and each_effort.task() in self.observable()
            for each_effort in composite_effort
        )

    def max_date_time(self):
        stop_times = [
            effort.get_stop()
            for composite_effort in self
            for effort in composite_effort
            if effort.get_stop() is not None
        ]
        return max(stop_times) if stop_times else None

    @staticmethod
    def __key_for_composite(composite_effort):
        if composite_effort.task().__class__.__name__ == "Total":
            return (composite_effort.get_start(), composite_effort.get_stop())
        else:
            return (
                composite_effort.task(),
                composite_effort.get_start(),
                composite_effort.get_stop(),
            )

    def __key_for_effort(self, effort, task=None):
        task = task or effort.task()
        effort_start = effort.get_start()
        return (
            task,
            self.__start_of_period(effort_start),
            self.__end_of_period(effort_start),
        )

    def __key_for_period(self, effort):
        key = self.__key_for_effort(effort)
        return key[1], key[2]

    def start_of_period(self, an_effort):
        """Return the start of the period the effort is added up in."""
        return self.__start_of_period(an_effort.get_start())


class ParentRowFilter(base.Filter):
    """Leaves out the row of a parent task whose effort in the period
    is all its subtasks'. Such a row has a value only in the total
    columns: while they are hidden, it is an empty copy of its
    subtask's row."""

    def __init__(self, *args, **kwargs):
        self.__keep_parent_rows = kwargs.pop("keep_parent_rows")
        super().__init__(*args, **kwargs)
        # These change what a row holds without adding or removing it
        for event_type in (
            task.Task.efforts_changed_event_type(),
            effort.Effort.start_changed_event_type(),
        ):
            patterns.Publisher().register_observer(
                self.on_own_effort_changed, event_type=event_type
            )

    def detach(self):
        super().detach()
        patterns.Publisher().remove_observer(self.on_own_effort_changed)

    def on_own_effort_changed(self, event):
        self.reset()

    def filter_items(self, items):
        rows = list(items)
        if self.__keep_parent_rows():
            return rows
        own_periods = self.__periods_of_own_effort(
            {row.task() for row in rows if not row.is_total()}
        )
        return [
            row
            for row in rows
            if row.is_total() or (row.task(), row.get_start()) in own_periods
        ]

    def __periods_of_own_effort(self, tasks):
        start_of_period = self.observable().start_of_period
        return {
            (each_task, start_of_period(each_effort))
            for each_task in tasks
            for each_effort in each_task.efforts()
        }
