"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2010 Svetoslav Trochev <sal_electronics@hotmail.com>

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
from taskcoachlib.config import settings
from taskcoachlib.domain import date, categorizable, note, attachment
from taskcoachlib.domain.base import is_restoring
from taskcoachlib.domain.base.attribute import Attribute, SetAttribute
from taskcoachlib.patterns.field import ListField
from taskcoachlib.tools import wxhelper
from . import status
import wx


class Task(
    note.NoteOwner,
    attachment.AttachmentOwner,
    categorizable.CategorizableCompositeObject,
):

    max_date_time = date.DateTime()

    def __init__(
        self,
        subject="",
        description="",
        due_date_time=None,
        planned_start_date_time=None,
        actual_start_date_time=None,
        completion_date_time=None,
        budget=None,
        planned_duration=None,
        planned_duration_mode="implicit",  # implicit, adjdue, adjstart
        priority=0,
        id=None,
        hourly_fee=0,
        fixed_fee=0,
        reminder=None,
        reminder_before_snooze=None,
        categories=None,
        efforts=None,
        should_mark_completed_when_all_children_completed=None,
        recurrence=None,
        percentage_complete=0,
        prerequisites=None,
        dependencies=None,
        *args,
        **kwargs
    ):
        kwargs["id"] = id
        kwargs["subject"] = subject
        kwargs["description"] = description
        kwargs["categories"] = categories
        super().__init__(*args, **kwargs)
        # Single-source-of-truth fields, set by compute_stored_status()
        self.__computed_status = None
        self.__status_text = ""
        self.__status_icon_id = ""
        self.__status_source = ""  # Explanation of why task has this status
        self.__due_soon_hours = settings.behavior.duesoonhours
        max_date_time = self.max_date_time
        self.__due_date_time = Attribute(
            due_date_time or max_date_time,
            self,
            self._on_due_date_time_changed,
        )
        self.__planned_start_date_time = Attribute(
            planned_start_date_time or max_date_time,
            self,
            self._on_planned_start_date_time_changed,
        )
        self.__actual_start_date_time = Attribute(
            actual_start_date_time or max_date_time,
            self,
            self._on_actual_start_date_time_changed,
        )
        if completion_date_time is None and percentage_complete == 100:
            completion_date_time = date.Now()
        self.__completion_date_time = Attribute(
            completion_date_time or max_date_time,
            self,
            self._on_completion_date_time_changed,
        )
        percentage_complete = (
            100
            if self.__completion_date_time.get() != max_date_time
            else percentage_complete
        )
        self.__percentage_complete = Attribute(
            percentage_complete, self, self._on_percentage_complete_changed
        )
        self.__budget = Attribute(
            budget or date.TimeDelta(), self, self._on_budget_changed
        )
        self.__planned_duration = Attribute(
            planned_duration or date.TimeDelta(),
            self,
            self._on_planned_duration_changed,
        )
        # Normalize old mode values to new keys: implicit, adjdue,
        # adjstart
        mode_map = {"todue": "adjdue", "fromstart": "adjstart"}
        self.__planned_duration_mode = Attribute(
            mode_map.get(planned_duration_mode, planned_duration_mode)
            or "implicit",
            self,
            self._on_planned_duration_mode_changed,
        )
        # A stored field (docs/UNDO_REDO.md, Architecture)
        self.__efforts = ListField(efforts, self, self._efforts_restored)
        self.__priority = Attribute(priority, self, self._on_priority_changed)
        self.__hourly_fee = Attribute(
            hourly_fee, self, self._on_hourly_fee_changed
        )
        self.__fixed_fee = Attribute(
            fixed_fee, self, self._on_fixed_fee_changed
        )
        self.__reminder = Attribute(
            reminder or max_date_time, self, self._on_reminder_changed
        )
        self.__reminder_before_snooze = Attribute(
            reminder_before_snooze or self.__reminder.get(),
            self,
            self._on_reminder_before_snooze_changed,
        )
        self.__recurrence = Attribute(
            date.Recurrence() if recurrence is None else recurrence,
            self,
            self._on_recurrence_changed,
        )
        self.__prerequisites = SetAttribute(
            set(prerequisites or []),
            self,
            change_event=self._on_prerequisites_changed,
            weak=True,
        )
        # The reverse of other tasks' prerequisites: no date
        self.__dependencies = SetAttribute(
            set(dependencies or []),
            self,
            change_event=self._on_dependencies_changed,
            weak=True,
            dates=False,
        )
        self.__should_mark_completed_when_all_children_completed = Attribute(
            should_mark_completed_when_all_children_completed,
            self,
            self._on_should_mark_completed_changed,
        )
        for effort in self._efforts:
            effort.set_task(self)
        self.__observe_settings()

        self.compute_stored_status()
        # The effective appearance and the status transitions in time
        # (overdue, due soon, time to start) are computed by the master
        # loop (docs/MASTER_SCHEDULER_REFACTOR.md).

    def __getcopystate__(self):
        state = super().__getcopystate__()
        state.update(
            dict(
                planned_start_date_time=self.__planned_start_date_time.get(),
                due_date_time=self.__due_date_time.get(),
                actual_start_date_time=self.__actual_start_date_time.get(),
                completion_date_time=self.__completion_date_time.get(),
                percentage_complete=self.__percentage_complete.get(),
                efforts=[effort.copy() for effort in self._efforts],
                budget=self.__budget.get(),
                planned_duration=self.__planned_duration.get(),
                planned_duration_mode=self.__planned_duration_mode.get(),
                priority=self.__priority.get(),
                hourly_fee=self.hourly_fee(),
                fixed_fee=self.__fixed_fee.get(),
                recurrence=self.__recurrence.get().copy(),
                reminder=self.__reminder.get(),
                should_mark_completed_when_all_children_completed=(
                    self.should_mark_completed_when_all_children_completed()
                ),
            )
        )
        return state

    def all_children_completed(self):
        """Return whether all children (non-recursively) are completed.

        Uses direct datetime check instead of computed_status() because
        this may be called during completion event before status is
        recomputed."""
        children = self.children()
        if not children:
            return False
        return all(
            child.completion_date_time() != child.max_date_time
            for child in children
        )

    @patterns.event_source
    def add_child(self, child, event=None):
        if child in self.children():
            return
        was_tracking = bool(self.is_being_tracked(recursive=True))
        super().add_child(child, event=event)
        self.__child_changed(child, event)
        self.__send_tracking_if_changed(was_tracking)
        if not is_restoring():
            if self.should_be_marked_completed():
                self.set_completion_date_time(child.completion_date_time())
            elif self.completed() and not child.completed():
                self.set_completion_date_time(self.max_date_time)
        # Under another parent, other ancestors' prerequisites count
        child._update_status(recursive=True)

    @patterns.event_source
    def remove_child(self, child, event=None):
        if child not in self.children():
            return
        was_tracking = bool(self.is_being_tracked(recursive=True))
        super().remove_child(child, event=event)
        self.__child_changed(child, event)
        self.__send_tracking_if_changed(was_tracking)
        if not is_restoring() and self.should_be_marked_completed():
            # The removed child was the last uncompleted child
            self.set_completion_date_time(date.Now())
        child._update_status(recursive=True)

    def _children_restored(self, added, removed, event=None):
        """Undo or redo moved subtasks: what adding or removing them
        tells, without the edit rules (their effects are the step's)."""
        super()._children_restored(added, removed, event=event)
        for child in added + removed:
            self.__child_changed(child, event)
            child._update_status(recursive=True)
        if any(
            child.is_being_tracked(recursive=True) for child in added + removed
        ):
            self.send_tracking_changed(
                tracking=bool(self.is_being_tracked(recursive=True))
            )

    def __send_tracking_if_changed(self, was_tracking):
        is_tracking = bool(self.is_being_tracked(recursive=True))
        if was_tracking != is_tracking:
            self.send_tracking_changed(tracking=is_tracking)

    def __child_changed(self, child, event):
        has_time_spent = child.time_spent(recursive=True)
        has_budget = child.budget(recursive=True)
        has_budget_left = child.budget_left(recursive=True)
        has_revenue = child.revenue(recursive=True)
        priority = child.priority(recursive=True)
        # What the child's arrival or departure changes here
        if has_time_spent:
            self.send_time_spent_changed()
        if has_revenue:
            self.send_revenue_changed()
        if has_budget:
            self.budget_changed_event(event)
        if has_budget_left or (
            has_time_spent and (has_budget or self.budget())
        ):
            self.send_budget_left_changed()
        if priority > self.priority():
            event.add_source(self, type=self.priority_changed_event_type())

    def subject_changed_event(self, event):
        super().subject_changed_event(event)
        # Linked tasks show this subject in their prerequisites and
        # dependencies
        for prerequisite in self.prerequisites():
            event.add_source(
                prerequisite,
                type=prerequisite.dependencies_changed_event_type(),
            )
        for dependency in self.dependencies():
            event.add_source(
                dependency, type=dependency.prerequisites_changed_event_type()
            )

    def _send_to_self_and_ancestors(self, event, event_type, *value):
        """Announce a change of this task's field: its ancestors show it
        in their subtree values, so they are sources too."""
        for each_task in [self] + self.ancestors():
            event.add_source(each_task, *value, type=event_type)

    # Due date

    def due_date_time(self, recursive=False):
        if recursive:
            children_due_date_times = [
                child.due_date_time(recursive=True)
                for child in self.children()
                if not child.completed()
            ]
            return min(children_due_date_times + [self.__due_date_time.get()])
        else:
            return self.__due_date_time.get()

    def set_due_date_time(self, due_date_time, event=None):
        # Not set is the latest date (docs/ATTRIBUTE_PATTERN.md)
        self.__due_date_time.set(
            due_date_time or self.max_date_time, event=event
        )

    def _on_due_date_time_changed(self, event):
        self._update_status()
        self.__derive_planned_duration(event)
        self._send_to_self_and_ancestors(
            event,
            self.due_date_time_changed_event_type(),
            self.due_date_time(),
        )

    @classmethod
    def due_date_time_changed_event_type(cls):
        return "task.dueDateTime"

    @staticmethod
    def due_date_time_sort_function(**kwargs):
        recursive = kwargs.get("tree_mode", False)
        return lambda task: task.due_date_time(recursive=recursive)

    @classmethod
    def due_date_time_sort_event_types(cls):
        """The event types that influence the due date time sort
        order."""
        return (cls.due_date_time_changed_event_type(),)

    # Planned start date

    def planned_start_date_time(self, recursive=False):
        if recursive:
            children_planned_start_date_times = [
                child.planned_start_date_time(recursive=True)
                for child in self.children()
                if not child.completed()
            ]
            return min(
                children_planned_start_date_times
                + [self.__planned_start_date_time.get()]
            )
        else:
            return self.__planned_start_date_time.get()

    def set_planned_start_date_time(self, planned_start_date_time, event=None):
        self.__planned_start_date_time.set(
            planned_start_date_time or self.max_date_time, event=event
        )

    def _on_planned_start_date_time_changed(self, event):
        self._update_status()
        self.__derive_planned_duration(event)
        self._send_to_self_and_ancestors(
            event,
            self.planned_start_date_time_changed_event_type(),
            self.planned_start_date_time(),
        )

    @classmethod
    def planned_start_date_time_changed_event_type(cls):
        return "task.plannedStartDateTime"

    @staticmethod
    def planned_start_date_time_sort_function(**kwargs):
        recursive = kwargs.get("tree_mode", False)
        return lambda task: task.planned_start_date_time(recursive=recursive)

    @classmethod
    def planned_start_date_time_sort_event_types(cls):
        """The event types that influence the planned start date time
        sort order."""
        return (cls.planned_start_date_time_changed_event_type(),)

    def time_left(self, recursive=False):
        return self.due_date_time(recursive) - date.Now()

    @staticmethod
    def time_left_sort_function(**kwargs):
        recursive = kwargs.get("tree_mode", False)
        return lambda task: task.time_left(recursive=recursive)

    @classmethod
    def time_left_sort_event_types(cls):
        """The event types that influence the time left sort order."""
        return (cls.due_date_time_changed_event_type(),)

    # Actual start date

    def actual_start_date_time(self, recursive=False):
        if recursive:
            children_actual_start_date_times = [
                child.actual_start_date_time(recursive=True)
                for child in self.children()
                if not child.completed()
            ]
            return min(
                children_actual_start_date_times
                + [self.__actual_start_date_time.get()]
            )
        else:
            return self.__actual_start_date_time.get()

    def set_actual_start_date_time(
        self, actual_start_date_time, recursive=False, event=None
    ):
        if recursive:
            for child in self.children(recursive=True):
                child.set_actual_start_date_time(actual_start_date_time)
        self.__actual_start_date_time.set(
            actual_start_date_time or self.max_date_time, event=event
        )

    def _on_actual_start_date_time_changed(self, event):
        self._update_status()
        self._send_to_self_and_ancestors(
            event,
            self.actual_start_date_time_changed_event_type(),
            self.actual_start_date_time(),
        )

    @classmethod
    def actual_start_date_time_changed_event_type(cls):
        return "task.actualStartDateTime"

    @staticmethod
    def actual_start_date_time_sort_function(**kwargs):
        recursive = kwargs.get("tree_mode", False)
        return lambda task: task.actual_start_date_time(recursive=recursive)

    @classmethod
    def actual_start_date_time_sort_event_types(cls):
        """The event types that influence the actual start date time
        sort order."""
        return (cls.actual_start_date_time_changed_event_type(),)

    # Completion date

    def completion_date_time(self, recursive=False):
        if recursive:
            children_completion_date_times = [
                child.completion_date_time(recursive=True)
                for child in self.children()
                if child.completed()
            ]
            return max(
                children_completion_date_times
                + [self.__completion_date_time.get()]
            )
        else:
            return self.__completion_date_time.get()

    def set_completion_date_time(self, completion_date_time=None, event=None):
        self.__completion_date_time.set(
            completion_date_time or date.Now(), event=event
        )

    def _on_completion_date_time_changed(self, event):
        completion_date_time = self.completion_date_time()
        is_completed = completion_date_time != self.max_date_time

        if is_completed and self.recurrence() and not is_restoring():
            self.recur(completion_date_time)
            # recur resets completion_date_time, triggering this
            # callback again
            return

        if is_restoring():
            pass  # The edit rules' effects are put back too
        elif is_completed:
            self.set_reminder(None)
            self.set_percentage_complete(100)
            if self.is_being_tracked():
                self.stop_tracking()

            # Parent->Children cascade: complete my incomplete children
            for child in self.children():
                if child.completion_date_time() == self.max_date_time:
                    child.set_recurrence(event=event)  # Cleared first
                    child.set_completion_date_time(completion_date_time)

            # Children->Parent cascade: check if parent should
            # auto-complete
            parent = self.parent()
            if parent and parent.should_be_marked_completed():
                parent.set_completion_date_time(completion_date_time)
        else:
            if self.percentage_complete() == 100:
                self.set_percentage_complete(0)
            # An open child reopens its completed parent, and so on up
            parent = self.parent()
            if parent and parent.completed():
                parent.set_completion_date_time(self.max_date_time)

        # Notify parent of recursive priority change (child completion
        # changes which children are included in the recursive max)
        parent = self.parent()
        if parent:
            event.add_source(parent, type=parent.priority_changed_event_type())

        self._update_status()
        for dependency in self.dependencies():
            dependency._update_status(recursive=True)
        self._send_to_self_and_ancestors(
            event,
            self.completion_date_time_changed_event_type(),
            self.completion_date_time(),
        )

    @classmethod
    def completion_date_time_changed_event_type(cls):
        return "task.completionDateTime"

    def should_be_marked_completed(self):
        """Return whether this task should be marked completed. It
        should be marked completed when 1) it's not completed, 2) all of
        its children are completed, 3) its setting says it should be
        completed when all of its children are completed."""
        mark_by_setting = settings.get(
            "behavior", "markparentcompletedwhenallchildrencompleted"
        )
        should_mark_completed_according_to_task = (
            self.should_mark_completed_when_all_children_completed()
        )
        return (
            (
                (should_mark_completed_according_to_task is True)
                or (
                    (should_mark_completed_according_to_task is None)
                    and mark_by_setting
                )
            )
            and (not self.completed())
            and self.all_children_completed()
        )

    @staticmethod
    def completion_date_time_sort_function(**kwargs):
        recursive = kwargs.get("tree_mode", False)
        return lambda task: task.completion_date_time(recursive=recursive)

    @classmethod
    def completion_date_time_sort_event_types(cls):
        """The event types that influence the completion date time sort
        order."""
        return (cls.completion_date_time_changed_event_type(),)

    def __observe_settings(self):
        for event_type, handler in (
            ("behavior.duesoonhours", self.on_due_soon_hours_changed),
            (
                "behavior.markparentcompletedwhenallchildrencompleted",
                self.on_mark_parent_completed_setting_changed,
            ),
        ):
            patterns.Publisher().register_observer(
                handler, event_type=event_type
            )

    def on_mark_parent_completed_setting_changed(self, event=None):
        """When the global setting changes, send a percentage completed
        changed if necessary."""
        if (
            self.should_mark_completed_when_all_children_completed() is None
            and any(
                [child.percentage_complete(True) for child in self.children()]
            )
        ):
            self.percentage_complete_changed_event()

    # Task state

    def completed(self):
        """A task is completed if it has a completion date/time.

        Uses direct datetime check (SSOT) - not computed_status() which
        is for display/reporting only and may be stale during events.
        """
        return self.completion_date_time() != self.max_date_time

    def overdue(self):
        """A task is over due if its due date/time is in the past and it
        is not completed. Note that an over due task is also either
        active or inactive."""
        return self.computed_status() == status.overdue

    def inactive(self):
        """A task is inactive if it is not completed and either has no
        planned start date/time or a planned start date/time in the
        future, and/or its prerequisites are not completed."""
        return self.computed_status() == status.inactive

    def active(self):
        """A task is active if it has a planned start date/time in the
        past and it is not completed. Note that over due and due soon
        tasks are also considered to be active. So the statuses active,
        inactive and completed are disjunct, but the statuses active,
        due soon and over due are not."""
        return self.computed_status() == status.active

    def due_soon(self):
        """A task is due soon if it is not completed and there is still
        time left (i.e. it is not over due)."""
        return self.computed_status() == status.duesoon

    def late(self):
        """A task is late if it is not active and its planned start date
        time is in the past."""
        return self.computed_status() == status.late

    @classmethod
    def possible_statuses(cls):
        return (
            status.inactive,
            status.late,
            status.active,
            status.duesoon,
            status.overdue,
            status.completed,
        )

    @classmethod
    def status_changed_event_type(cls):
        return "task.status"

    @classmethod
    def compute_status(
        cls,
        completion_dt,
        due_dt,
        actual_start_dt,
        planned_start_dt,
        due_soon_hours,
        has_incomplete_prerequisites,
        now=None,
        max_date_time=None,
    ):
        """Compute task status from date values. SINGLE SOURCE OF TRUTH.

        This is the only function that computes status. All status
        calculations must go through this method.

        Args:
            completion_dt, due_dt, actual_start_dt, planned_start_dt:
                The dates, max_date_time when not set
            due_soon_hours: Hours threshold for "due soon" status
            has_incomplete_prerequisites: Whether any prerequisite is
                not completed
            now: Current datetime (defaults to date.Now())
            max_date_time: Sentinel for unset dates (defaults to
                date.DateTime.max)

        Returns:
            (TaskStatus, source_string) tuple.
        """
        if now is None:
            now = date.Now()
        if max_date_time is None:
            max_date_time = date.DateTime.max

        # Priority order: completed > inactive(prereqs) > overdue >
        # duesoon > active > late > inactive
        if completion_dt != max_date_time:
            return status.completed, _("Completion date is set")

        if has_incomplete_prerequisites:
            return status.inactive, _("Has incomplete prerequisites")

        if due_dt != max_date_time and due_dt < now:
            return status.overdue, _("Due date has passed")

        if due_dt != max_date_time:
            time_left = due_dt - now
            time_left_hours = time_left.total_seconds() / 3600
            if 0 <= time_left_hours < due_soon_hours:
                return (
                    status.duesoon,
                    _("Due within %d hours") % due_soon_hours,
                )

        if actual_start_dt != max_date_time and actual_start_dt <= now:
            return status.active, _("Actual start date has passed")

        if planned_start_dt != max_date_time and planned_start_dt < now:
            return status.late, _("Planned start date has passed")

        return status.inactive, _("No actual start date")

    # A reminder fires this long before its time
    REMINDER_AHEAD = date.TimeDelta(seconds=2)

    def timer_seconds(self, due_soon_hours):
        """The seconds at which time alone changes this task's status or
        fires its reminder, for the master timer list, by rule: each the
        first whole second at which a rule of compute_status() or
        process_reminder() holds (docs/MASTER_SCHEDULER_REFACTOR.md). A
        date not set gives none: it is never reached."""
        latest = self.max_date_time
        seconds = {}
        planned_start = self.planned_start_date_time()
        if planned_start != latest:
            seconds["late"] = planned_start + date.ONE_SECOND
        actual_start = self.actual_start_date_time()
        if actual_start != latest:
            seconds["active"] = actual_start
        due = self.due_date_time()
        if due != latest:
            due_soon = due - date.TimeDelta(hours=due_soon_hours)
            seconds["duesoon"] = due_soon + date.ONE_SECOND
            seconds["overdue"] = due + date.ONE_SECOND
        reminder = self.reminder()
        if reminder != latest:
            seconds["reminder"] = reminder - self.REMINDER_AHEAD
        return seconds

    def compute_stored_status(self, now=None):
        """Compute and store status fields for this task instance, at
        now: the clock by default, the master loop's tick second.

        Called from:
        - Task.__init__() - initial population on load
        - _update_status(): at once after a change of what it reads
        - the master loop, at the seconds time changes a status

        Updates __computed_status, __status_text, __status_icon_id, and
        __status_source. Fires status_changed_event_type if status
        actually changed.
        """
        # Check prerequisites
        has_incomplete_prereqs = any(
            prerequisite.completion_date_time() == self.max_date_time
            for prerequisite in self.prerequisites(
                recursive=True, upwards=True
            )
        )

        # Call the single source of truth
        new_status, new_source = self.compute_status(
            completion_dt=self.completion_date_time(),
            due_dt=self.due_date_time(),
            actual_start_dt=self.actual_start_date_time(),
            planned_start_dt=self.planned_start_date_time(),
            due_soon_hours=self.__due_soon_hours,
            has_incomplete_prerequisites=has_incomplete_prereqs,
            now=now,
            max_date_time=self.max_date_time,
        )

        # Update stored fields
        old_status = self.__computed_status
        self.__computed_status = new_status
        self.__status_text = (
            new_status.plural_label.replace(" tasks", "")
            .replace("tasks", "")
            .strip()
        )
        self.__status_icon_id = new_status.icon_id()
        self.__status_source = new_source

        # Fire event if status changed
        if (
            old_status is not None
            and new_status != old_status
            and not patterns.computed_values_quiet()
        ):
            patterns.Event(
                self.status_changed_event_type(), self, new_status
            ).send()

    def status_text(self):
        return self.__status_text

    def status_icon_id(self):
        return self.__status_icon_id

    def computed_status(self, explain=False):
        """Return the computed TaskStatus object (single source of
        truth).

        The accessor for the status: styles, filters, sorting and the
        status bar all read it. It returns the cached TaskStatus object
        populated by compute_stored_status(), which is called:
        - On task creation/load (Task.__init__)
        - At once after a change of what it reads (_update_status)
        - The master loop, at the seconds time changes a status

        Args:
            explain: If True, return (status, source) tuple where source
                     explains why the task has this status.

        Returns:
            TaskStatus object, or (TaskStatus, source_string) if
            explain=True.
        """
        if explain:
            return self.__computed_status, self.__status_source
        return self.__computed_status

    # ==================================================================
    # Scheduler methods - called by the master loop
    # ==================================================================

    def process_reminder(self, timestamp):
        """Process reminder state and trigger if due.

        Called by the scheduler's passes: at the reminder's second, and
        whenever a pass processes the task while it is due; the
        controller shows its dialog once.
        """
        # Clear reminder if completed and not recurring
        if self.completed() and not self.recurrence():
            self.set_reminder()
            return

        # Trigger when due; a reminder not set (the latest date) never
        # is.
        if self.reminder() <= timestamp + self.REMINDER_AHEAD:
            self.trigger_reminder()

    def trigger_reminder(self):
        """Trigger reminder popup for this task.

        Fires event - ReminderController subscribes and shows dialog
        if not already open. Safe to call multiple times.
        """
        patterns.Event("task.reminder.trigger", self).send()

    def on_due_soon_hours_changed(self, event=None):
        self.__due_soon_hours = settings.behavior.duesoonhours
        # The status at once; the master loop moves the timer seconds
        # (docs/SCHEDULERS.md)
        self._update_status()

    # effort related methods:

    def efforts(self, recursive=False):
        child_efforts = []
        if recursive:
            for child in self.children():
                child_efforts.extend(child.efforts(recursive=True))
        return self._efforts + child_efforts

    def is_being_tracked(self, recursive=False):
        return self.active_efforts(recursive)

    def active_efforts(self, recursive=False):
        return [
            effort
            for effort in self.efforts(recursive)
            if effort.is_being_tracked()
        ]

    def add_effort(self, effort):
        if effort in self._efforts:
            return
        was_tracking = self.is_being_tracked()
        old_value = self._efforts[:]
        self._efforts.append(effort)
        if (
            effort.get_start() < self.actual_start_date_time()
            and not is_restoring()
        ):
            self.set_actual_start_date_time(effort.get_start())
        self.__send_efforts_changed(old_value)
        if effort.is_being_tracked() and not was_tracking:
            self.send_tracking_changed(tracking=True)
        self.send_time_spent_changed()

    @classmethod
    def efforts_changed_event_type(cls):
        return "task.efforts"

    def __send_efforts_changed(self, old_efforts):
        # Tuples: event values must be hashable
        patterns.Event(
            self.efforts_changed_event_type(),
            self,
            (tuple(self._efforts), tuple(old_efforts)),
        ).send()

    def __send_to_ancestors_too(self, event_type, value, ancestor_value):
        """One event for the task and its ancestors, which show the
        value too; ancestor_value(ancestor) gives theirs."""
        event = patterns.Event(event_type, self, value)
        for ancestor in self.ancestors():
            event.add_source(ancestor, ancestor_value(ancestor))
        event.send()

    def send_tracking_changed(self, tracking):
        self.__send_to_ancestors_too(
            self.tracking_changed_event_type(), tracking, lambda _: tracking
        )

    def remove_effort(self, effort):
        if effort not in self._efforts:
            return
        old_value = self._efforts[:]
        self._efforts.remove(effort)
        self.__send_efforts_changed(old_value)
        if effort.is_being_tracked() and not self.is_being_tracked():
            self.send_tracking_changed(tracking=False)
        self.send_time_spent_changed()

    def stop_tracking(self):
        for effort in self.active_efforts():
            effort.set_stop()

    def set_efforts(self, efforts):
        if efforts == self._efforts:
            return
        old_value = self._efforts[:]
        self._efforts[:] = efforts
        self.__send_efforts_changed(old_value)
        self.send_time_spent_changed()

    @property
    def _efforts(self):
        """The task's own efforts: the list itself."""
        return self.__efforts.get()

    def _efforts_restored(self, added, removed, event=None):
        added_ids = {id(each) for each in added}
        self.__send_efforts_changed(
            [each for each in self._efforts if id(each) not in added_ids]
            + removed
        )
        if any(each.is_being_tracked() for each in added + removed):
            self.send_tracking_changed(tracking=bool(self.is_being_tracked()))
        self.send_time_spent_changed()

    @classmethod
    def tracking_changed_event_type(cls):
        return "task.track"

    # Time spent

    def time_spent(self, recursive=False):
        return sum(
            (effort.time_spent() for effort in self.efforts(recursive)),
            date.TimeDelta(),
        )

    def send_time_spent_changed(self):
        self.__send_to_ancestors_too(
            self.time_spent_changed_event_type(),
            self.time_spent(),
            lambda ancestor: ancestor.time_spent(),
        )
        if self.budget(recursive=True):
            self.send_budget_left_changed()
        if self.hourly_fee() > 0:
            self.send_revenue_changed()

    @classmethod
    def time_spent_changed_event_type(cls):
        return "task.timeSpent"

    @staticmethod
    def time_spent_sort_function(**kwargs):
        recursive = kwargs.get("tree_mode", False)
        return lambda task: task.time_spent(recursive=recursive)

    @classmethod
    def time_spent_sort_event_types(cls):
        """The event types that influence the time spent sort order."""
        return (cls.time_spent_changed_event_type(),)

    # Budget

    def budget(self, recursive=False):
        result = self.__budget.get()
        if recursive:
            for task in self.children():
                result += task.budget(recursive)
        return result

    def set_budget(self, budget, event=None):
        self.__budget.set(budget, event=event)

    def _on_budget_changed(self, event):
        self.budget_changed_event(event)
        self.send_budget_left_changed()

    def budget_changed_event(self, event):
        # Ancestors show it in their recursive budget
        event.add_source(
            self, self.budget(), type=self.budget_changed_event_type()
        )
        for ancestor in self.ancestors():
            event.add_source(
                ancestor,
                ancestor.budget(recursive=True),
                type=ancestor.budget_changed_event_type(),
            )

    @classmethod
    def budget_changed_event_type(cls):
        return "task.budget"

    @staticmethod
    def budget_sort_function(**kwargs):
        recursive = kwargs.get("tree_mode", False)
        return lambda task: task.budget(recursive=recursive)

    @classmethod
    def budget_sort_event_types(cls):
        """The event types that influence the budget sort order."""
        return (cls.budget_changed_event_type(),)

    # Budget left

    def budget_left(self, recursive=False):
        budget = self.budget(recursive)
        return budget - self.time_spent(recursive)

    def send_budget_left_changed(self):
        self.__send_to_ancestors_too(
            self.budget_left_changed_event_type(),
            self.budget_left(),
            lambda ancestor: ancestor.budget_left(recursive=True),
        )

    @classmethod
    def budget_left_changed_event_type(cls):
        return "task.budgetLeft"

    @staticmethod
    def budget_left_sort_function(**kwargs):
        recursive = kwargs.get("tree_mode", False)
        return lambda task: task.budget_left(recursive=recursive)

    @classmethod
    def budget_left_sort_event_types(cls):
        """The event types that influence the budget left sort order."""
        return (cls.budget_left_changed_event_type(),)

    # Planned duration

    def planned_duration(self):
        """Return the planned duration for this task."""
        return self.__planned_duration.get()

    def set_planned_duration(self, planned_duration, event=None):
        self.__planned_duration.set(planned_duration, event=event)

    def _on_planned_duration_changed(self, event):
        event.add_source(
            self,
            self.planned_duration(),
            type=self.planned_duration_changed_event_type(),
        )

    @classmethod
    def planned_duration_changed_event_type(cls):
        return "task.plannedDuration"

    @staticmethod
    def planned_duration_sort_function(**kwargs):
        return lambda task: task.planned_duration()

    @classmethod
    def planned_duration_sort_event_types(cls):
        """The event types that influence the planned duration sort
        order."""
        return (cls.planned_duration_changed_event_type(),)

    # Planned duration mode

    def planned_duration_mode(self):
        """Return the planned duration mode: 'implicit', 'adjdue', or
        'adjstart'."""
        return self.__planned_duration_mode.get()

    def set_planned_duration_mode(self, mode, event=None):
        mode_map = {"todue": "adjdue", "fromstart": "adjstart"}
        mode = mode_map.get(mode, mode) or "implicit"
        self.__planned_duration_mode.set(mode, event=event)

    def _on_planned_duration_mode_changed(self, event):
        event.add_source(
            self,
            self.planned_duration_mode(),
            type=self.planned_duration_mode_changed_event_type(),
        )

    @classmethod
    def planned_duration_mode_changed_event_type(cls):
        return "task.plannedDurationMode"

    def __derive_planned_duration(self, event):
        """In Implicit mode the planned duration is due minus planned
        start, whichever way a date changed (a list cell, the editor):
        in the same step, so the editor, which shows it read-only, finds
        it right and changes nothing when it opens. In whole minutes, as
        the editor's date fields hold them
        (docs/DURATION_CALCULATIONS.md, Stored Duration)."""
        if is_restoring() or self.planned_duration_mode() != "implicit":
            return  # The adjust modes: the date commands follow them
        difference = self.planned_dates_difference()
        if difference is not None:
            self.set_planned_duration(difference, event=event)

    def planned_dates_difference(self):
        """Due minus planned start in whole minutes, as the editor's
        date fields hold them; None without both dates."""
        start = self.__planned_start_date_time.get()
        due = self.__due_date_time.get()
        if self.max_date_time in (start, due):
            return None
        delta = due.replace(second=0, microsecond=0) - start.replace(
            second=0, microsecond=0
        )
        return date.TimeDelta(days=delta.days, seconds=delta.seconds)

    # Styles by status: the effective styles' last source
    # (docs/TASK_STATUS.md, Appearance Inheritance Overview)

    def status_fg_color(self):
        return self.fg_color_for_status(self.computed_status())

    @classmethod
    def _themed_section(cls, section):
        return status.themed_section(section)

    @classmethod
    def fg_color_for_status(cls, task_status):
        section = cls._themed_section("fgcolor")
        return wx.Colour(*settings.get(section, "%stasks" % task_status))

    def status_bg_color(self):
        return self.bg_color_for_status(self.computed_status())

    @classmethod
    def bg_color_for_status(cls, task_status):
        section = cls._themed_section("bgcolor")
        return wx.Colour(*settings.get(section, "%stasks" % task_status))

    def status_font(self):
        return self.font_for_status(self.computed_status())

    @classmethod
    def font_for_status(cls, task_status):
        section = cls._themed_section("font")
        native_info = settings.get(section, "%stasks" % task_status)
        return wxhelper.font_from_native_info(native_info)

    def _update_status(self, recursive=False):
        """The status at once after a change of what it reads, without
        waiting for the master loop's next tick (docs/TASK_STATUS.md,
        Immediate Updates); the styles follow at that tick."""
        self.compute_stored_status()
        if recursive:
            for child in self.children():
                child._update_status(recursive=True)

    # percentage Complete

    def percentage_complete(self, recursive=False):
        if recursive:
            if (
                self.should_mark_completed_when_all_children_completed()
                is None
            ):
                ignore_me = settings.get(
                    "behavior", "markparentcompletedwhenallchildrencompleted"
                )
            else:
                ignore_me = (
                    self.should_mark_completed_when_all_children_completed()
                )
            percentages = []
            if self.__percentage_complete.get() > 0 or not ignore_me:
                percentages.append(self.__percentage_complete.get())
            percentages.extend(
                [
                    child.percentage_complete(recursive)
                    for child in self.children()
                ]
            )
            return sum(percentages) // len(percentages) if percentages else 0
        else:
            return self.__percentage_complete.get()

    def set_percentage_complete(self, percentage, event=None):
        self.__percentage_complete.set(percentage, event=event)

    def _on_percentage_complete_changed(self, event):
        percentage = self.__percentage_complete.get()
        if is_restoring():
            pass  # The edit rules' effects are put back too
        elif (
            percentage == 100
            and self.completion_date_time() == self.max_date_time
        ):
            self.set_completion_date_time(date.Now())
        elif (
            percentage != 100
            and self.completion_date_time() != self.max_date_time
        ):
            self.set_completion_date_time(self.max_date_time)
        if (
            0 < percentage < 100
            and self.actual_start_date_time() == date.DateTime()
            and not is_restoring()
        ):
            self.set_actual_start_date_time(date.Now())
        self.percentage_complete_changed_event(event=event)

    @patterns.event_source
    def percentage_complete_changed_event(self, event=None):
        """The percentage, and so the recursive percentages of the
        ancestors, changed."""
        event.add_source(
            self,
            self.percentage_complete(),
            type=self.percentage_complete_changed_event_type(),
        )
        for ancestor in self.ancestors():
            event.add_source(
                ancestor,
                ancestor.percentage_complete(recursive=True),
                type=ancestor.percentage_complete_changed_event_type(),
            )

    @staticmethod
    def percentage_complete_sort_function(**kwargs):
        recursive = kwargs.get("tree_mode", False)
        return lambda task: task.percentage_complete(recursive=recursive)

    @classmethod
    def percentage_complete_sort_event_types(cls):
        """The event types that influence the percentage complete sort
        order."""
        return (cls.percentage_complete_changed_event_type(),)

    @classmethod
    def percentage_complete_changed_event_type(cls):
        return "task.percentageComplete"

    # priority

    def priority(self, recursive=False):
        if recursive:
            child_priorities = [
                child.priority(recursive=True)
                for child in self.children()
                if not child.completed()
            ]
            return max(child_priorities + [self.__priority.get()])
        else:
            return self.__priority.get()

    def set_priority(self, priority, event=None):
        self.__priority.set(priority, event=event)

    def _on_priority_changed(self, event):
        self._send_to_self_and_ancestors(
            event, self.priority_changed_event_type()
        )

    @classmethod
    def priority_changed_event_type(cls):
        return "task.priority"

    @staticmethod
    def status_sort_function(**kwargs):
        """The Status column's order: the sort priorities of
        Preferences > Statuses, highest first, as sorting by status
        first does (docs/TASK_STATUS_SORT.md)."""
        return lambda task: -task.computed_status().get_sort_priority()

    @staticmethod
    def priority_sort_function(**kwargs):
        recursive = kwargs.get("tree_mode", False)
        return lambda task: task.priority(recursive=recursive)

    @classmethod
    def priority_sort_event_types(cls):
        """The event types that influence the priority sort order."""
        return (cls.priority_changed_event_type(),)

    # Hourly fee

    def hourly_fee(self, recursive=False):
        return self.__hourly_fee.get()

    def set_hourly_fee(self, hourly_fee, event=None):
        self.__hourly_fee.set(hourly_fee, event=event)

    def _on_hourly_fee_changed(self, event):
        event.add_source(
            self, self.hourly_fee(), type=self.hourly_fee_changed_event_type()
        )
        if self.time_spent() > date.TimeDelta():
            self.send_revenue_changed()
            for effort in self.efforts():
                effort.send_revenue_changed()

    @classmethod
    def hourly_fee_changed_event_type(cls):
        return "task.hourlyFee"

    @staticmethod
    def hourly_fee_sort_function(**kwargs):
        return lambda task: task.hourly_fee()

    @classmethod
    def hourly_fee_sort_event_types(cls):
        """The event types that influence the hourly fee sort order."""
        return (cls.hourly_fee_changed_event_type(),)

    # Fixed fee

    def fixed_fee(self, recursive=False):
        child_fixed_fees = (
            sum(child.fixed_fee(recursive) for child in self.children())
            if recursive
            else 0
        )
        return self.__fixed_fee.get() + child_fixed_fees

    def set_fixed_fee(self, fixed_fee, event=None):
        self.__fixed_fee.set(fixed_fee, event=event)

    def _on_fixed_fee_changed(self, event):
        # Ancestors show it in their recursive fixed fee
        event.add_source(
            self, self.fixed_fee(), type=self.fixed_fee_changed_event_type()
        )
        for ancestor in self.ancestors():
            event.add_source(
                ancestor,
                ancestor.fixed_fee(recursive=True),
                type=ancestor.fixed_fee_changed_event_type(),
            )
        self.send_revenue_changed()

    @classmethod
    def fixed_fee_changed_event_type(cls):
        return "task.fixedFee"

    @staticmethod
    def fixed_fee_sort_function(**kwargs):
        recursive = kwargs.get("tree_mode", False)
        return lambda task: task.fixed_fee(recursive=recursive)

    @classmethod
    def fixed_fee_sort_event_types(cls):
        """The event types that influence the fixed fee sort order."""
        return (cls.fixed_fee_changed_event_type(),)

    # Revenue

    def revenue(self, recursive=False):
        child_revenues = (
            sum(child.revenue(recursive) for child in self.children())
            if recursive
            else 0
        )
        return (
            self.time_spent().hours() * self.hourly_fee()
            + self.fixed_fee()
            + child_revenues
        )

    def send_revenue_changed(self):
        self.__send_to_ancestors_too(
            self.revenue_changed_event_type(),
            self.revenue(),
            lambda ancestor: ancestor.revenue(recursive=True),
        )

    @classmethod
    def revenue_changed_event_type(cls):
        return "task.revenue"

    @staticmethod
    def revenue_sort_function(**kwargs):
        recursive = kwargs.get("tree_mode", False)
        return lambda task: task.revenue(recursive=recursive)

    @classmethod
    def revenue_sort_event_types(cls):
        """The event types that influence the revenue sort order."""
        return (cls.revenue_changed_event_type(),)

    # reminder

    def reminder(self, recursive=False, include_snooze=True):
        if recursive:
            reminders = [
                child.reminder(recursive=True) for child in self.children()
            ]
            return min(reminders + [self.__reminder.get()])
        else:
            return (
                self.__reminder.get()
                if include_snooze
                else self.__reminder_before_snooze.get()
            )

    def set_reminder(self, reminder_date_time=None, event=None):
        # Not set is the latest date (docs/ATTRIBUTE_PATTERN.md)
        reminder_date_time = reminder_date_time or self.max_date_time
        if reminder_date_time == self.__reminder.get():
            return
        self.__reminder_before_snooze.set(reminder_date_time, event=event)
        self.__reminder.set(reminder_date_time, event=event)

    def snooze_reminder(self, time_delta, now=date.Now):
        if time_delta:
            self.__reminder.set(now() + time_delta)
        elif self.recurrence():
            self.__reminder.set(self.max_date_time)
        else:
            self.set_reminder()

    def _on_reminder_before_snooze_changed(self, event):
        pass  # Shown nowhere: the reminder's own event tells the views

    def _on_reminder_changed(self, event):
        self._send_to_self_and_ancestors(
            event, self.reminder_changed_event_type(), self.reminder()
        )

    @classmethod
    def reminder_changed_event_type(cls):
        return "task.reminder"

    @staticmethod
    def reminder_sort_function(**kwargs):
        recursive = kwargs.get("tree_mode", False)
        return lambda task: task.reminder(recursive=recursive)

    @classmethod
    def reminder_sort_event_types(cls):
        """The event types that influence the reminder sort order."""
        return (cls.reminder_changed_event_type(),)

    # Recurrence

    def recurrence(self, recursive=False, upwards=False):
        own = self.__recurrence.get()
        if not own and recursive and upwards and self.parent():
            return self.parent().recurrence(recursive, upwards)
        elif recursive and not upwards:
            recurrences = [
                child.recurrence() for child in self.children(recursive)
            ]
            recurrences.append(own)
            recurrences = [r for r in recurrences if r]
            return min(recurrences) if recurrences else own
        else:
            return own

    def set_recurrence(self, recurrence=None, event=None):
        self.__recurrence.set(recurrence or date.Recurrence(), event=event)

    def _on_recurrence_changed(self, event):
        # Without the value: a Recurrence is mutable, so not hashable
        self._send_to_self_and_ancestors(
            event, self.recurrence_changed_event_type()
        )

    @classmethod
    def recurrence_changed_event_type(cls):
        return "task.recurrence"

    @patterns.event_source
    def recur(self, completion_date_time=None, event=None):
        from taskcoachlib.meta.debug import log_step

        completion_date_time = completion_date_time or date.Now()
        self.set_completion_date_time(self.max_date_time)
        recur = self.recurrence(recursive=True, upwards=True)

        if not recur.unit:
            log_step(
                "recur() on %r: resolved recurrence has no unit"
                % self.subject(),
                prefix="RECUR",
            )

        current_due = self.due_date_time()
        current_planned_start = self.planned_start_date_time()

        if current_due != date.DateTime():
            basis = (
                completion_date_time
                if recur.recur_based_on_completion
                else current_due
            )
            next_due = recur(basis, next=False)
            next_due = next_due.replace(
                hour=current_due.hour,
                minute=current_due.minute,
                second=current_due.second,
            )
            if next_due == current_due:
                log_step(
                    "recur() on %r: date did not advance (%s)"
                    % (self.subject(), current_due),
                    prefix="RECUR",
                )
            self.set_due_date_time(next_due)

        if current_planned_start != date.DateTime():
            if date.DateTime() not in (
                current_planned_start,
                current_due,
            ):
                task_duration = current_due - current_planned_start
                next_planned_start = next_due - task_duration
            else:
                basis = (
                    completion_date_time
                    if recur.recur_based_on_completion
                    else current_planned_start
                )
                next_planned_start = recur(basis, next=False)
            next_planned_start = next_planned_start.replace(
                hour=current_planned_start.hour,
                minute=current_planned_start.minute,
                second=current_planned_start.second,
            )
            self.set_planned_start_date_time(next_planned_start)

        self.set_actual_start_date_time(date.DateTime())
        self.set_percentage_complete(0)
        if self.reminder(include_snooze=False) != self.max_date_time:
            next_reminder = recur(
                self.reminder(include_snooze=False), next=False
            )
            self.set_reminder(next_reminder)
        for child in self.children():
            if not child.recurrence():
                child.recur(completion_date_time, event=event)
        # A copy, so the Attribute sees the count change: it is saved
        if self.recurrence():
            recurrence = self.recurrence().copy()
            recurrence(next=True)
            self.set_recurrence(recurrence, event=event)

    @staticmethod
    def recurrence_sort_function(**kwargs):
        recursive = kwargs.get("tree_mode", False)
        return lambda task: task.recurrence(recursive=recursive)

    @classmethod
    def recurrence_sort_event_types(cls):
        """The event types that influence the recurrence sort order."""
        return (cls.recurrence_changed_event_type(),)

    # Prerequisites

    def prerequisites(self, recursive=False, upwards=False):
        prerequisites = self.__prerequisites.get()
        if recursive and upwards and self.parent() is not None:
            prerequisites |= self.parent().prerequisites(
                recursive=True, upwards=True
            )
        elif recursive and not upwards:
            for child in self.children(recursive=True):
                prerequisites |= child.prerequisites()
        return prerequisites

    def set_prerequisites(self, prerequisites, event=None):
        self.__prerequisites.set(set(prerequisites), event=event)

    def add_prerequisites(self, prerequisites, event=None):
        self.__prerequisites.add(set(prerequisites), event=event)

    def remove_prerequisites(self, prerequisites, event=None):
        self.__prerequisites.remove(set(prerequisites), event=event)

    def _on_prerequisites_changed(self, event, *prerequisites):
        self._update_status(recursive=True)
        # Without the value: a set is not hashable
        event.add_source(self, type=self.prerequisites_changed_event_type())

    def add_task_as_dependency_of(self, prerequisites):
        for prerequisite in prerequisites:
            prerequisite.add_dependencies([self])

    def remove_task_as_dependency_of(self, prerequisites):
        for prerequisite in prerequisites:
            prerequisite.remove_dependencies([self])

    @classmethod
    def prerequisites_changed_event_type(cls):
        return "task.prerequisites"

    @staticmethod
    def prerequisites_sort_function(**kwargs):
        """Return a sort key for sorting by prerequisites. Since a task
        can have multiple prerequisites we first sort the prerequisites
        by their subjects. If the sorter is in tree mode, we also take
        the prerequisites of the children of the task into account,
        after the prerequisites of the task itself. If the sorter is in
        list
        mode we also take the prerequisites of the parent (recursively)
        into account, again after the prerequisites of the categorizable
        itself."""

        def sort_key_function(task):
            def sorted_subjects(items):
                return sorted([item.subject(recursive=True) for item in items])

            prerequisites = task.prerequisites()
            sorted_prerequisite_subjects = sorted_subjects(prerequisites)
            is_list_mode = not kwargs.get("tree_mode", False)
            child_prerequisites = (
                task.prerequisites(recursive=True, upwards=is_list_mode)
                - prerequisites
            )
            sorted_prerequisite_subjects.extend(
                sorted_subjects(child_prerequisites)
            )
            return sorted_prerequisite_subjects

        return sort_key_function

    @classmethod
    def prerequisites_sort_event_types(cls):
        """The event types that influence the prerequisites sort
        order."""
        return (cls.prerequisites_changed_event_type(),)

    # Dependencies

    def dependencies(self, recursive=False, upwards=False):
        dependencies = self.__dependencies.get()
        if recursive and upwards and self.parent() is not None:
            dependencies |= self.parent().dependencies(
                recursive=True, upwards=True
            )
        elif recursive and not upwards:
            for child in self.children(recursive=True):
                dependencies |= child.dependencies()
        return dependencies

    # The reverse of prerequisites, not saved: no modification date

    def set_dependencies(self, dependencies, event=None):
        dependencies = set(dependencies)
        if dependencies != self.dependencies():
            self.__set_dependencies(dependencies, event=event)

    def add_dependencies(self, dependencies, event=None):
        dependencies = set(dependencies)
        if not dependencies <= self.dependencies():
            self.__set_dependencies(
                self.dependencies() | dependencies, event=event
            )

    def remove_dependencies(self, dependencies, event=None):
        dependencies = set(dependencies)
        if not self.dependencies().isdisjoint(dependencies):
            self.__set_dependencies(
                self.dependencies() - dependencies, event=event
            )

    def __set_dependencies(self, dependencies, event=None):
        self.__dependencies.set(dependencies, event=event)

    def _on_dependencies_changed(self, event, *dependencies):
        event.add_source(self, type=self.dependencies_changed_event_type())

    def remove_task_as_prerequisite_of(self, dependencies):
        for dependency in dependencies:
            dependency.remove_prerequisites([self])

    @classmethod
    def dependencies_changed_event_type(cls):
        return "task.dependencies"

    @staticmethod
    def dependencies_sort_function(**kwargs):
        """Return a sort key for sorting by dependencies. Since a task
        can have multiple dependencies we first sort the dependencies by
        their subjects. If the sorter is in tree mode, we also take the
        dependencies of the children of the task into account, after the
        dependencies of the task itself. If the sorter is in list
        mode we also take the dependencies of the parent (recursively)
        into account, again after the dependencies of the categorizable
        itself."""

        def sort_key_function(task):
            def sorted_subjects(items):
                return sorted([item.subject(recursive=True) for item in items])

            dependencies = task.dependencies()
            sorted_dependency_subjects = sorted_subjects(dependencies)
            is_list_mode = not kwargs.get("tree_mode", False)
            child_dependencies = (
                task.dependencies(recursive=True, upwards=is_list_mode)
                - dependencies
            )
            sorted_dependency_subjects.extend(
                sorted_subjects(child_dependencies)
            )
            return sorted_dependency_subjects

        return sort_key_function

    @classmethod
    def dependencies_sort_event_types(cls):
        """The event types that influence the dependencies sort
        order."""
        return (cls.dependencies_changed_event_type(),)

    # behavior

    def set_should_mark_completed_when_all_children_completed(
        self, value, event=None
    ):
        self.__should_mark_completed_when_all_children_completed.set(
            value, event=event
        )

    def _on_should_mark_completed_changed(self, event):
        event_type = (
            self.should_mark_completed_when_all_children_completed_changed_event_type()
        )
        event.add_source(
            self,
            self.should_mark_completed_when_all_children_completed(),
            type=event_type,
        )
        # It decides whether the recursive percentage counts this task
        self.percentage_complete_changed_event(event=event)

    @classmethod
    def should_mark_completed_when_all_children_completed_changed_event_type(
        cls,
    ):
        return "task.shouldMarkCompletedWhenAllChildrenCompleted"

    def should_mark_completed_when_all_children_completed(self):
        return self.__should_mark_completed_when_all_children_completed.get()

    @classmethod
    def suggested_planned_start_date_time(cls, now=date.Now):
        return cls.suggested_date_time("defaultplannedstartdatetime", now)

    @classmethod
    def suggested_actual_start_date_time(cls, now=date.Now):
        return cls.suggested_date_time("defaultactualstartdatetime", now)

    @classmethod
    def suggested_due_date_time(cls, now=date.Now):
        return cls.suggested_date_time("defaultduedatetime", now)

    @classmethod
    def suggested_completion_date_time(cls, now=date.Now):
        return cls.suggested_date_time("defaultcompletiondatetime", now)

    @classmethod
    def suggested_reminder_date_time(cls, now=date.Now):
        return cls.suggested_date_time("defaultreminderdatetime", now)

    @classmethod
    def suggested_date_time(cls, default_date_time_setting, now=date.Now):
        default_date_time = settings.get("view", default_date_time_setting)
        dummy_prefix, default_date, default_time = default_date_time.split("_")
        date_time = now()
        current_time = dict(
            hour=date_time.hour,
            minute=date_time.minute,
            second=date_time.second,
        )
        if default_date == "tomorrow":
            date_time += date.ONE_DAY
        elif default_date == "dayaftertomorrow":
            date_time += date.ONE_DAY + date.ONE_DAY
        elif default_date == "nextfriday":
            date_time = (
                (date_time + date.ONE_DAY)
                .endOfWorkWeek()
                .replace(**current_time)
            )
        elif default_date == "nextmonday":
            date_time = (
                (date_time + date.ONE_WEEK)
                .startOfWorkWeek()
                .replace(**current_time)
            )

        if default_time == "startofday":
            return date_time.startOfDay()
        elif default_time == "startofworkingday":
            start_hour = settings.view.efforthourstart
            return date_time.replace(hour=start_hour, minute=0, second=0)
        elif default_time == "currenttime":
            return date_time
        elif default_time == "endofworkingday":
            end_hour = settings.view.efforthourend
            # 24 is how older versions said "end of day" (Preferences
            # migrates it only when saved); replace() rejects hour 24.
            if settings.view.efforthourend_endofday or end_hour >= 24:
                end_hour, minute, second = 23, 59, 59
            else:
                minute, second = 0, 0
            return date_time.replace(
                hour=end_hour, minute=minute, second=second
            )
        elif default_time == "endofday":
            return date_time.endOfDay()

    @classmethod
    def modification_event_types(cls):
        event_types = super().modification_event_types()
        return event_types + [
            cls.planned_start_date_time_changed_event_type(),
            cls.due_date_time_changed_event_type(),
            cls.actual_start_date_time_changed_event_type(),
            cls.completion_date_time_changed_event_type(),
            cls.efforts_changed_event_type(),
            cls.budget_changed_event_type(),
            cls.percentage_complete_changed_event_type(),
            cls.priority_changed_event_type(),
            cls.hourly_fee_changed_event_type(),
            cls.fixed_fee_changed_event_type(),
            cls.reminder_changed_event_type(),
            cls.recurrence_changed_event_type(),
            cls.prerequisites_changed_event_type(),
            cls.dependencies_changed_event_type(),
            cls.should_mark_completed_when_all_children_completed_changed_event_type(),
            cls.planned_duration_changed_event_type(),
            cls.planned_duration_mode_changed_event_type(),
        ]
