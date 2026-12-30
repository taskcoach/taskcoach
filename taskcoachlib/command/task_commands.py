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

import contextlib
from taskcoachlib import patterns
from taskcoachlib.domain import task, effort, date
from taskcoachlib.i18n import _
from . import base


@contextlib.contextmanager
def _bulk_modification(command):
    """Viewers freeze while the command changes many items, and refresh
    once after."""
    patterns.Event("command.aboutToBulkModify", command).send()
    try:
        yield
    finally:
        patterns.Event("command.justBulkModified", command).send()


class EffortCommand(base.BaseCommand):
    """A command that ends tracking: all at one moment, so Resume
    finds the tasks stopped together (docs/EFFORTS.md, Tracking)."""

    def stop_tracking(self):
        moment = date.DateTime.now()
        for each in self.efforts_to_stop():
            each.set_stop(moment)

    def efforts_to_stop(self):
        return [
            each
            for task_to_stop in self.tasks_to_stop_tracking()
            for each in task_to_stop.active_efforts()
        ]

    def tasks_to_stop_tracking(self):
        return self.items

    def do_command(self):
        super().do_command()
        self.stop_tracking()


class DragAndDropTaskCommand(base.OrderingDragAndDropCommand):
    plural_name = _("Drag and drop tasks")

    def _is_prereq_drop(self):
        """Check if dropping on prerequisites column."""
        return self.drop_column_name == "prerequisites"

    def _is_dep_drop(self):
        """Check if dropping on dependencies column."""
        return self.drop_column_name == "dependencies"

    def do_command(self):
        if self._is_prereq_drop():
            # Dropped on prerequisites column: make dragged items
            # prerequisites of drop target
            self._item_to_drop_on.add_prerequisites(self.items)
            self._item_to_drop_on.add_task_as_dependency_of(self.items)
        elif self._is_dep_drop():
            # Dropped on dependencies column: make drop target a
            # prerequisite of dragged items
            for item in self.items:
                item.add_prerequisites([self._item_to_drop_on])
                item.add_task_as_dependency_of([self._item_to_drop_on])
        else:
            # Drop on other columns: make child (change parent)
            super().do_command()


class DeleteTaskCommand(base.DeleteCommand, EffortCommand):
    plural_name = _("Delete tasks")
    singular_name = _('Delete task "%s"')

    def do_command(self):
        super().do_command()
        self.stop_tracking()
        self.__remove_prerequisites()

    def __remove_prerequisites(self):
        for each_task in self.items:
            prerequisites, dependencies = (
                each_task.prerequisites(),
                each_task.dependencies(),
            )
            each_task.remove_task_as_dependency_of(prerequisites)
            each_task.remove_task_as_prerequisite_of(dependencies)
            each_task.set_prerequisites([])
            each_task.set_dependencies([])


class NewTaskCommand(base.NewItemCommand):
    singular_name = _("New task")

    def __init__(self, *args, **kwargs):
        subject = kwargs.pop("subject", _("New task"))
        super().__init__(*args, **kwargs)
        self.items = [task.Task(subject=subject, **kwargs)]

    @patterns.event_source
    def do_command(self, event=None):
        super().do_command(event=event)
        self.add_dependencies_and_prerequisites()

    def add_dependencies_and_prerequisites(self):
        for each_task in self.items:
            for prerequisite in each_task.prerequisites():
                prerequisite.add_dependencies([each_task])
            for dependency in each_task.dependencies():
                dependency.add_prerequisites([each_task])


class NewSubTaskCommand(base.NewSubItemCommand):
    plural_name = _("New subtasks")
    singular_name = _('New subtask of "%s"')

    def __init__(self, *args, **kwargs):
        subject = kwargs.pop("subject", _("New subtask"))
        planned_start_date_time = kwargs.pop(
            "planned_start_date_time", date.DateTime()
        )
        due_date_time = kwargs.pop("due_date_time", date.DateTime())
        super().__init__(*args, **kwargs)
        self.items = [
            parent.new_child(
                subject=subject,
                planned_start_date_time=max(
                    [parent.planned_start_date_time(), planned_start_date_time]
                ),
                due_date_time=min([parent.due_date_time(), due_date_time]),
                **kwargs
            )
            for parent in self.items
        ]


class MarkCompletedCommand(EffortCommand):
    plural_name = _("Mark tasks completed")
    singular_name = _('Mark "%s" completed')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.items = [
            item
            for item in self.items
            if item.completion_date_time() > date.Now()
        ]

    def do_command(self):
        with _bulk_modification(self):
            super().do_command()
            for item in self.items:
                item.set_completion_date_time(
                    task.Task.suggested_completion_date_time()
                )


class MarkActiveCommand(base.BaseCommand):
    plural_name = _("Mark task active")
    singular_name = _('Mark "%s" active')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.items = [
            item
            for item in self.items
            if item.actual_start_date_time() > date.Now()
            or item.completion_date_time() != date.DateTime()
        ]

    def do_command(self):
        with _bulk_modification(self):
            super().do_command()
            for item in self.items:
                item.set_actual_start_date_time(
                    task.Task.suggested_actual_start_date_time()
                )
                item.set_completion_date_time(date.DateTime())


class MarkInactiveCommand(base.BaseCommand):
    plural_name = _("Mark task inactive")
    singular_name = _('Mark "%s" inactive')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.items = [
            item
            for item in self.items
            if item.actual_start_date_time() != date.DateTime()
            or item.completion_date_time() != date.DateTime()
        ]

    def do_command(self):
        with _bulk_modification(self):
            super().do_command()
            for item in self.items:
                item.set_actual_start_date_time(date.DateTime())
                item.set_completion_date_time(date.DateTime())


class StartEffortCommand(base.BaseCommand):
    """Start tracking the tasks; the tasks tracked already go on, with
    their efforts (docs/EFFORTS.md, Tracking)."""

    plural_name = _("Start tracking")
    singular_name = _('Start tracking "%s"')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.items = [
            each for each in self.items if not each.is_being_tracked()
        ]
        start = date.DateTime.now()
        self.efforts = [effort.Effort(item, start) for item in self.items]

    def do_command(self):
        super().do_command()
        self.add_efforts()

    def add_efforts(self):
        for item, new_effort in zip(self.items, self.efforts):
            item.add_effort(new_effort)


class StopEffortCommand(EffortCommand):
    """End the given efforts, or with none given every effort of the
    list: those tracked."""

    plural_name = _("Stop tracking")
    singular_name = _('Stop tracking "%s"')

    def can_do(self):
        return True  # No selected items needed.

    def efforts_to_stop(self):
        return [
            each
            for each in (self.items or self.list)
            if each.is_being_tracked() and not each.is_total()
        ]


class ExtremePriorityCommand(base.BaseCommand):
    delta = "Subclass responsibility"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.old_extreme_priority = self.get_old_extreme_priority()

    def get_old_extreme_priority(self):
        raise NotImplementedError

    def set_new_extreme_priority(self):
        new_extreme_priority = self.old_extreme_priority + self.delta
        for item in self.items:
            item.set_priority(new_extreme_priority)

    def do_command(self):
        super().do_command()
        self.set_new_extreme_priority()


class MaxPriorityCommand(ExtremePriorityCommand):
    plural_name = _("Maximize priority")
    singular_name = _('Maximize priority of "%s"')

    delta = +1

    def get_old_extreme_priority(self):
        return self.list.max_priority()


class MinPriorityCommand(ExtremePriorityCommand):
    plural_name = _("Minimize priority")
    singular_name = _('Minimize priority of "%s"')

    delta = -1

    def get_old_extreme_priority(self):
        return self.list.min_priority()


class ChangePriorityCommand(base.BaseCommand):
    delta = "Subclass responsibility"

    def change_priorities(self, delta):
        for item in self.items:
            item.set_priority(item.priority() + delta)

    def do_command(self):
        super().do_command()
        self.change_priorities(self.delta)


class IncPriorityCommand(ChangePriorityCommand):
    plural_name = _("Increase priority")
    singular_name = _('Increase priority of "%s"')
    delta = +1


class DecPriorityCommand(ChangePriorityCommand):
    plural_name = _("Decrease priority")
    singular_name = _('Decrease priority of "%s"')
    delta = -1


class EditPriorityCommand(base.BaseCommand):
    plural_name = _("Change priority")
    singular_name = _('Change priority of "%s"')

    def __init__(self, *args, **kwargs):
        self.__new_priority = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    def do_command(self):
        super().do_command()
        for item in self.items:
            item.set_priority(self.__new_priority)


class EditDateTimeCommand(base.BaseCommand):
    def __init__(self, *args, **kwargs):
        self._new_date_time = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    @staticmethod
    def get_date_time(item):
        raise NotImplementedError

    @staticmethod
    def set_date_time(item, new_date_time):
        raise NotImplementedError

    def do_command(self):
        super().do_command()
        for item in self.items:
            self.set_date_time(item, self._new_date_time)


class EditPeriodDateTimeCommand(EditDateTimeCommand):
    """Base for date/time commands that also may have to adjust the
    other end of the period. E.g., where changing the planned start date
    should also change the due date to keep the period the same
    length."""

    def __init__(self, *args, **kwargs):
        self.__keep_delta = kwargs.pop("keep_delta", False)
        # Both ends given at once (a calendar drag)
        self.__other_value = kwargs.pop("other_value", None)
        super().__init__(*args, **kwargs)

    def do_command(self):
        both_ends = {
            id(item): self.__other_value is not None
            or self.__should_adjust_item(item)
            for item in self.items
        }
        self.__adjust_other_date_time()
        super().do_command()
        for item in self.items:
            if self.__other_value is not None:
                self.set_other_date_time(item, self.__other_value)
            self._follow_duration_mode(item, both_ends[id(item)])

    def _follow_duration_mode(self, item, both_ends):
        """Only the planned dates have a duration mode."""

    def __adjust_other_date_time(self):
        for item in self.items:
            if self.__should_adjust_item(item):
                delta = self._new_date_time - self.get_date_time(item)
                new_other_date_time = self.get_other_date_time(item) + delta
                self.set_other_date_time(item, new_other_date_time)

    def __should_adjust_item(self, item):
        """Determine whether the other date/time of the item should be
        adjusted."""
        return self.__keep_delta and date.DateTime() not in (
            self._new_date_time,
            item.planned_start_date_time(),
            item.due_date_time(),
        )

    @staticmethod
    def get_other_date_time(item):
        """Gets the date/time that represents the other end of the
        period."""
        raise NotImplementedError

    @staticmethod
    def set_other_date_time(item, new_date_time):
        """Set the date/time that represents the other end of the
        period."""
        raise NotImplementedError


class PlannedPeriodMixin:
    """The planned start and due follow the task's duration mode however
    they change, as in the editor (docs/DURATION_CALCULATIONS.md, Stored
    Duration). In an adjust mode a change of the mode's input end moves
    the other end by the duration; any other change, or both ends at
    once, sets the duration to their difference. Implicit mode: the task
    keeps the duration itself."""

    input_end_of = None  # The adjust mode in which this end is the input

    def _follow_duration_mode(self, item, both_ends):
        mode = item.planned_duration_mode()
        difference = item.planned_dates_difference()
        if mode not in ("adjdue", "adjstart") or difference is None:
            return
        if mode == self.input_end_of and not both_ends:
            self.set_other_date_time(item, self._other_end(item))
        else:
            item.set_planned_duration(difference)


class EditPlannedStartDateTimeCommand(
    PlannedPeriodMixin, EditPeriodDateTimeCommand
):
    plural_name = _("Change planned start date")
    singular_name = _('Change planned start date of "%s"')

    @staticmethod
    def get_date_time(item):
        return item.planned_start_date_time()

    @staticmethod
    def set_date_time(item, date_time):
        item.set_planned_start_date_time(date_time)

    @staticmethod
    def get_other_date_time(item):
        return item.due_date_time()

    @staticmethod
    def set_other_date_time(item, date_time):
        item.set_due_date_time(date_time)

    input_end_of = "adjdue"

    @staticmethod
    def _other_end(item):
        return item.planned_start_date_time() + item.planned_duration()


class EditDueDateTimeCommand(PlannedPeriodMixin, EditPeriodDateTimeCommand):
    plural_name = _("Change due date")
    singular_name = _('Change due date of "%s"')

    @staticmethod
    def get_date_time(item):
        return item.due_date_time()

    @staticmethod
    def set_date_time(item, date_time):
        item.set_due_date_time(date_time)

    @staticmethod
    def get_other_date_time(item):
        return item.planned_start_date_time()

    @staticmethod
    def set_other_date_time(item, date_time):
        item.set_planned_start_date_time(date_time)

    input_end_of = "adjstart"

    @staticmethod
    def _other_end(item):
        return item.due_date_time() - item.planned_duration()


class EditActualStartDateTimeCommand(EditPeriodDateTimeCommand):
    plural_name = _("Change actual start date")
    singular_name = _('Change actual start date of "%s"')

    @staticmethod
    def get_date_time(item):
        return item.actual_start_date_time()

    @staticmethod
    def set_date_time(item, date_time):
        item.set_actual_start_date_time(date_time)

    @staticmethod
    def get_other_date_time(item):
        return item.completion_date_time()

    @staticmethod
    def set_other_date_time(item, date_time):
        item.set_completion_date_time(date_time)


class EditCompletionDateTimeCommand(EditDateTimeCommand, EffortCommand):
    plural_name = _("Change completion date")
    singular_name = _('Change completion date of "%s"')

    @staticmethod
    def get_date_time(item):
        return item.completion_date_time()

    @staticmethod
    def set_date_time(item, date_time):
        item.set_completion_date_time(date_time)

    @staticmethod
    def get_other_date_time(item):
        return item.actual_start_date_time()

    @staticmethod
    def set_other_date_time(item, date_time):
        item.set_actual_start_date_time(date_time)


class EditReminderDateTimeCommand(EditDateTimeCommand):
    plural_name = _("Change reminder dates/times")
    singular_name = _('Change reminder date/time of "%s"')

    @staticmethod
    def get_date_time(item):
        return item.reminder()

    @staticmethod
    def set_date_time(item, date_time):
        item.set_reminder(date_time)


class EditRecurrenceCommand(base.BaseCommand):
    plural_name = _("Change recurrences")
    singular_name = _('Change recurrence of "%s"')

    def __init__(self, *args, **kwargs):
        self.__new_recurrence = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    def do_command(self):
        super().do_command()
        for item in self.items:
            # Each task keeps how many times it has recurred
            recurrence = self.__new_recurrence.copy()
            recurrence.count = item.recurrence().count
            item.set_recurrence(recurrence)


class EditPercentageCompleteCommand(EffortCommand):
    plural_name = _("Change percentage complete")
    singular_name = _('Change percentage complete of "%s"')

    def __init__(self, *args, **kwargs):
        self.__new_percentage = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    def do_command(self):
        super().do_command()
        for item in self.items:
            item.set_percentage_complete(self.__new_percentage)

    def tasks_to_stop_tracking(self):
        return self.items if self.__new_percentage == 100 else []


class EditShouldMarkCompletedCommand(base.BaseCommand):
    plural_name = _("Change when tasks are marked completed")
    singular_name = _('Change when "%s" is marked completed')

    def __init__(self, *args, **kwargs):
        self.__new_should_mark_completed = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    def do_command(self):
        super().do_command()
        for item in self.items:
            item.set_should_mark_completed_when_all_children_completed(
                self.__new_should_mark_completed
            )


class EditBudgetCommand(base.BaseCommand):
    plural_name = _("Change budgets")
    singular_name = _('Change budget of "%s"')

    def __init__(self, *args, **kwargs):
        self.__new_budget = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    def do_command(self):
        super().do_command()
        for item in self.items:
            item.set_budget(self.__new_budget)


class EditHourlyFeeCommand(base.BaseCommand):
    plural_name = _("Change hourly fees")
    singular_name = _('Change hourly fee of "%s"')

    def __init__(self, *args, **kwargs):
        self.__new_hourly_fee = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    def do_command(self):
        super().do_command()
        for item in self.items:
            item.set_hourly_fee(self.__new_hourly_fee)


class EditFixedFeeCommand(base.BaseCommand):
    plural_name = _("Change fixed fees")
    singular_name = _('Change fixed fee of "%s"')

    def __init__(self, *args, **kwargs):
        self.__new_fixed_fee = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    def do_command(self):
        super().do_command()
        for item in self.items:
            item.set_fixed_fee(self.__new_fixed_fee)


class EditPlannedDurationCommand(base.BaseCommand):
    plural_name = _("Change planned durations")
    singular_name = _('Change planned duration of "%s"')

    def __init__(self, *args, **kwargs):
        self.__new_planned_duration = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    def do_command(self):
        super().do_command()
        for item in self.items:
            item.set_planned_duration(self.__new_planned_duration)


class EditPlannedDurationModeCommand(base.BaseCommand):
    plural_name = _("Change planned duration modes")
    singular_name = _('Change planned duration mode of "%s"')

    def __init__(self, *args, **kwargs):
        self.__new_mode = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    def do_command(self):
        super().do_command()
        for item in self.items:
            item.set_planned_duration_mode(self.__new_mode)


class TogglePrerequisiteCommand(base.BaseCommand):
    plural_name = _("Toggle prerequisite")
    singular_name = _('Toggle prerequisite of "%s"')

    def __init__(self, *args, **kwargs):
        self.__checked_prerequisites = set(kwargs.pop("checked_prerequisites"))
        self.__unchecked_prerequisites = set(
            kwargs.pop("unchecked_prerequisites")
        )
        super().__init__(*args, **kwargs)

    def do_command(self):
        super().do_command()
        for item in self.items:
            item.add_prerequisites(self.__checked_prerequisites)
            item.add_task_as_dependency_of(self.__checked_prerequisites)
            item.remove_prerequisites(self.__unchecked_prerequisites)
            item.remove_task_as_dependency_of(self.__unchecked_prerequisites)
