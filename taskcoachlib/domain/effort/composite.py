"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2008 Thomas Sonne Olesen <tpo@sonnet.dk>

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

from taskcoachlib import patterns, render
from taskcoachlib.domain import date
from taskcoachlib.i18n import _
from . import base


class BaseCompositeEffort(base.BaseEffort):
    def parent(self):
        # Composite efforts don't have a parent.
        return None

    def _in_period(self, effort):
        return self.get_start() <= effort.get_start() <= self.get_stop()

    def may_contain(self, effort):
        """Return whether effort would be contained in this composite
        effort if it existed."""
        return self._in_period(effort)

    def __contains__(self, effort):
        return effort in self._get_efforts()

    def __getitem__(self, index):
        return self._get_efforts()[index]

    def __len__(self):
        return len(self._get_efforts())

    def _get_efforts(self):
        raise NotImplementedError

    def __do_round(self, duration, rounding, round_up):
        if rounding:
            return duration.round(seconds=rounding, always_up=round_up)
        return duration

    def time_spent(self, now=None):
        """Return the total time spent for this composite (no rounding).
        Required by BaseEffort.send_duration_changed()."""
        return self.total_time_spent()

    def total_time_spent(
        self, recursive=False, rounding=0, round_up=False, consolidate=False
    ):
        if consolidate:
            total_effort = sum(
                (
                    self.__do_round(effort.time_spent(), 0, False)
                    for effort in self._get_efforts(recursive)
                ),
                date.TimeDelta(),
            )
            return total_effort.round(seconds=rounding, always_up=round_up)
        return sum(
            (
                self.__do_round(effort.time_spent(), rounding, round_up)
                for effort in self._get_efforts(recursive)
            ),
            date.TimeDelta(),
        )

    def is_being_tracked(self, recursive=False):
        return any(effort.is_being_tracked() for effort in self._get_efforts())

    def total_time_spent_for_day(
        self, day_offset, rounding=0, round_up=False, consolidate=False
    ):
        """Return the total time spent of grouped efforts on a specific
        day."""
        start_of_day = self.get_start() + date.TimeDelta(days=day_offset)
        end_of_day = self.get_start() + date.TimeDelta(days=day_offset + 1)
        if consolidate:
            total_effort = sum(
                (
                    self.__do_round(effort.time_spent(), 0, False)
                    for effort in self._get_efforts(recursive=False)
                    if start_of_day <= effort.get_start() <= end_of_day
                ),
                date.TimeDelta(),
            )
            return self.__do_round(total_effort, rounding, round_up)
        return sum(
            (
                self.__do_round(effort.time_spent(), rounding, round_up)
                for effort in self._get_efforts(recursive=False)
                if start_of_day <= effort.get_start() <= end_of_day
            ),
            date.TimeDelta(),
        )

    def notify_observers_of_duration_or_empty(self):
        if self._get_efforts():
            self.send_duration_changed()
        else:
            patterns.Event(self.composite_empty_event_type(), self).send()

    @classmethod
    def composite_empty_event_type(cls):
        return "effort.composite.empty"

    @classmethod
    def modification_event_types(cls):
        return []  # A composite effort cannot be 'dirty' since its contents
        # are determined by the contained efforts.

    def time_spent_changed(self):
        """One of its efforts' time spent changed."""
        if self._refresh_cache():
            # Only need to notify if our time spent actually changed
            self.notify_observers_of_duration_or_empty()

    def revenue_changed(self):
        """Its task's hourly fee changed."""
        self.send_revenue_changed()

    def revenue(self, recursive=False):
        raise NotImplementedError

    def _invalidate_cache(self):
        """Empty the cache so that it will be filled when accessed."""
        raise NotImplementedError

    def _refresh_cache(self):
        """Refresh the cache right away and return whether the cache was
        actually changed."""
        raise NotImplementedError


class CompositeEffort(BaseCompositeEffort):
    """CompositeEffort is a lazy list (but cached) of efforts for one
    task (and its children) and within a certain time period. The task,
    start of time period and end of time period need to be provided when
    initializing the CompositeEffort and cannot be changed
    afterwards."""

    def __init__(self, task, start, stop):
        super().__init__(task, start, stop)
        self.__hash_value = hash((task, start))
        # Effort cache: {True: [efforts recursively], False: [efforts]}
        self.__effort_cache = dict()

    def __hash__(self):
        return self.__hash_value

    def __repr__(self):
        return "CompositeEffort(task=%s, start=%s, stop=%s, efforts=%s)" % (
            self.task(),
            self.get_start(),
            self.get_stop(),
            str([e for e in self._get_efforts()]),
        )

    def add_effort(self, an_effort):
        assert self._in_period(an_effort)
        self.__effort_cache.setdefault(True, set()).add(an_effort)
        if an_effort.task() == self.task():
            self.__effort_cache.setdefault(False, set()).add(an_effort)

    def revenue(self, recursive=False):
        return sum(effort.revenue() for effort in self._get_efforts(recursive))

    def _invalidate_cache(self):
        self.__effort_cache = dict()

    def _refresh_cache(self, recursive=None):
        recursive_values = (False, True) if recursive is None else (recursive,)
        previous_cache = self.__effort_cache.copy()
        cache_changed = False
        for recursive in recursive_values:
            cache = self.__effort_cache[recursive] = set(
                [
                    effort
                    for effort in self.task().efforts(recursive=recursive)
                    if self._in_period(effort)
                ]
            )
            if cache != previous_cache.get(recursive, set()):
                cache_changed = True
        return cache_changed

    def _get_efforts(self, recursive=True):
        if recursive not in self.__effort_cache:
            self._refresh_cache(recursive=recursive)
        return list(self.__effort_cache[recursive])

    def may_contain(self, effort):
        """Return whether effort would be contained in this composite
        effort if it existed."""
        return effort.task() == self.task() and super().may_contain(effort)

    def description(self):
        if (
            len(
                set(
                    effort.description() for effort in self._get_efforts(False)
                )
            )
            == 1
        ):
            return self._get_efforts(False)[0].description()
        effort_descriptions = [
            effort.description()
            for effort in sorted(
                self._get_efforts(False), key=lambda effort: effort.get_start()
            )
            if effort.description()
        ]
        return "\n".join(effort_descriptions)


class CompositeEffortPerPeriod(BaseCompositeEffort):
    class Total:
        def subject(self, *args, **kwargs):
            return _("Total")

        def shown_fg_color(self):
            return None

        def shown_bg_color(self):
            return None

        def shown_font(self):
            return None

    total = Total()

    def __init__(self, start, stop, task_list, initial_effort=None):
        self.task_list = task_list
        super().__init__(None, start, stop)
        if initial_effort:
            assert self._in_period(initial_effort)
            self.__effort_cache = [initial_effort]
        else:
            self._invalidate_cache()

    def add_effort(self, an_effort):
        assert self._in_period(an_effort)
        if an_effort not in self.__effort_cache:
            self.__effort_cache.append(an_effort)

    @classmethod
    def task(cls):
        return cls.total

    def is_total(self):
        return True

    def description(self, *args, **kwargs):
        return _("Total for %s") % render.date_time_period(
            self.get_start(), self.get_stop()
        )

    def revenue(self, recursive=False):
        return sum(effort.revenue() for effort in self._get_efforts())

    def categories(self, *args, **kwargs):
        return []

    def tasks(self):
        """Return the tasks that have effort in this period."""
        return set([effort.task() for effort in self._get_efforts()])

    def __repr__(self):
        return "CompositeEffortPerPeriod(start=%s, stop=%s, efforts=%s)" % (
            self.get_start(),
            self.get_stop(),
            str([e for e in self._get_efforts()]),
        )

    # Cache handling:

    def _get_efforts(self, recursive=False):
        if self.__effort_cache is None:
            self._refresh_cache()
        return self.__effort_cache

    def _invalidate_cache(self):
        self.__effort_cache = None

    def _refresh_cache(self):
        previous_cache = (
            [] if self.__effort_cache is None else self.__effort_cache[:]
        )
        self.__effort_cache = []
        self.__add_task_effort_to_cache(self.task_list)
        return previous_cache != self.__effort_cache

    def __add_task_effort_to_cache(self, tasks):
        """Add the effort of the tasks to the cache."""
        for task in tasks:
            effort_in_period = [
                effort for effort in task.efforts() if self._in_period(effort)
            ]
            self.__effort_cache.extend(effort_in_period)
