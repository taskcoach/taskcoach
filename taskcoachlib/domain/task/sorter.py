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

from taskcoachlib.domain import base
from . import task


class Sorter(base.TreeSorter):
    domain_object_class = task.Task  # What are we sorting
    task_status_attributes = (
        "prerequisites",
        "dueDateTime",
        "plannedStartDateTime",
        "actualStartDateTime",
        "completionDateTime",
    )

    def __init__(self, *args, **kwargs):
        self.__tree_mode = kwargs.pop("tree_mode", False)
        self.__sort_by_task_status_first = kwargs.pop(
            "sort_by_task_status_first", True
        )
        super().__init__(*args, **kwargs)
        for event_type in (
            task.Task.prerequisites_changed_event_type(),
            task.Task.due_date_time_changed_event_type(),
            task.Task.planned_start_date_time_changed_event_type(),
            task.Task.actual_start_date_time_changed_event_type(),
            task.Task.completion_date_time_changed_event_type(),
        ):
            self.register_observer(
                self.on_attribute_changed, event_type=event_type
            )
        # Sent once after Preferences saved all the priorities
        self.register_observer(
            self._on_status_sort_priority_changed,
            event_type="settings.statussortpriority.changed",
        )
        # The clock changes statuses without a date event: re-sort once
        # after the loop's pass, not for each task
        self.register_observer(
            self.__on_status_changed,
            event_type=task.Task.status_changed_event_type(),
        )
        self.register_observer(self.__on_pass, event_type="scheduler.pass")

    def _on_status_sort_priority_changed(self, event):
        """Re-sort when status sort priorities change in settings."""
        self.reset()

    def __on_status_changed(self, event):
        self.__status_changed = True

    def __on_pass(self, event):
        if self.__status_changed and (
            self.__sort_by_task_status_first
            or any(key.lstrip("-") == "status" for key in self.sort_keys())
        ):
            self.reset()

    def reset(self, *args, **kwargs):
        self.__status_changed = False
        return super().reset(*args, **kwargs)

    def set_tree_mode(self, tree_mode=True):
        self.__tree_mode = tree_mode
        observable = self.observable()
        if isinstance(observable, base.Filter):
            observable.set_tree_mode(tree_mode)
        else:
            from taskcoachlib.meta.debug import log_step

            log_step(
                "set_tree_mode: Sorter observable is %s, expected Filter"
                % type(observable).__name__,
                prefix="FILTER",
            )
        self.reset(force_event=True)

    def tree_mode(self):
        return self.__tree_mode

    def sort_by_task_status_first(self, sort_by_status_first):
        self.__sort_by_task_status_first = sort_by_status_first
        # We don't need to invoke self.reset() here since when this
        # property is changed, the sort order also changes which in turn
        # will cause
        # self.reset() to be called.

    def create_sort_key_function(self, sort_key):
        status_sort_key = self.__create_status_sort_key()
        regular_sort_key = super().create_sort_key_function(sort_key)
        return lambda task: status_sort_key(task) + [regular_sort_key(task)]

    def __create_status_sort_key(self):
        if self.__sort_by_task_status_first:
            if self.is_ascending():
                # Negate priority so higher priority (more urgent) sorts
                # first
                return lambda task: [
                    -task.computed_status().get_sort_priority()
                ]
            else:
                # For descending, use priority directly (higher sorts
                # first)
                return lambda task: [
                    task.computed_status().get_sort_priority()
                ]
        else:
            return lambda task: []

    def _register_observer_for_attribute(self, attribute):
        # Sorter is always observing task dates and prerequisites
        # because sorting by status depends on those attributes. Hence
        # we don't need to subscribe to these attributes when they
        # become the sort key.
        if attribute not in self.task_status_attributes:
            super()._register_observer_for_attribute(attribute)

    def _remove_observer_for_attribute(self, attribute):
        # See comment at _register_observer_for_attribute.
        if attribute not in self.task_status_attributes:
            super()._remove_observer_for_attribute(attribute)
