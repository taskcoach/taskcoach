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
from taskcoachlib.domain import base
from . import task
from . import tasklist


class ViewFilter(tasklist.TaskListQueryMixin, base.Filter):
    def __init__(self, *args, **kwargs):
        self.__statuses_to_hide = set(kwargs.pop("statuses_to_hide", []))
        self.__hide_composite_tasks = kwargs.pop("hide_composite_tasks", False)
        self.__status_changed = False
        self.register_observers()
        super().__init__(*args, **kwargs)

    def register_observers(self):
        register_observer = patterns.Publisher().register_observer
        for event_type in (
            task.Task.planned_start_date_time_changed_event_type(),
            task.Task.due_date_time_changed_event_type(),
            task.Task.actual_start_date_time_changed_event_type(),
            task.Task.completion_date_time_changed_event_type(),
            task.Task.prerequisites_changed_event_type(),
            task.Task.add_child_event_type(),
            task.Task.remove_child_event_type(),
        ):
            register_observer(
                self.on_task_status_change, event_type=event_type
            )
        # The clock changes statuses without a date event: refilter once
        # after the loop's pass, not for each task, as the sorter does
        register_observer(
            self.__on_status_changed,
            event_type=task.Task.status_changed_event_type(),
        )
        register_observer(self.__on_pass, event_type="scheduler.pass")
        # Midnight processing: which tasks are included may change with
        # the day
        register_observer(self._on_date_changed, event_type="scheduler.date")

    def detach(self):
        super().detach()
        patterns.Publisher().remove_observer(self.on_task_status_change)
        patterns.Publisher().remove_observer(self.__on_status_changed)
        patterns.Publisher().remove_observer(self.__on_pass)
        patterns.Publisher().remove_observer(
            self._on_date_changed, event_type="scheduler.date"
        )

    def _on_date_changed(self, event):
        """Handle the date change from the scheduler."""
        self.at_midnight()

    def at_midnight(self):
        """Whether tasks are included in the filter or not may change at
        midnight."""
        self.reset()

    def on_task_status_change(self, event=None):
        self.reset()

    def __on_status_changed(self, event):
        self.__status_changed = True

    def __on_pass(self, event):
        if self.__status_changed:
            self.reset()

    def hide_task_status(self, status, hide=True):
        if hide:
            self.__statuses_to_hide.add(status)
        else:
            self.__statuses_to_hide.discard(status)
        self.reset()

    def hide_composite_tasks(self, hide=True):
        self.__hide_composite_tasks = hide
        self.reset()

    @patterns.event_source
    def reset(self, event=None):
        """Override reset to add recursive cleanup of orphan ancestors.

        This fixes a bug where uncategorized parent tasks would appear
        when filtering by category, if they had a categorized child that
        was hidden by the status filter.

        The problem:
        - Filter chain: TaskList -> CategoryFilter -> ViewFilter
        - CategoryFilter includes parent as ancestor of categorized
          child
        - ViewFilter hides the child (e.g., completed)
        - Without cleanup, parent remains visible despite having no
          visible children and not matching the category filter itself

        The solution:
        - After normal filtering, get all "filter_forced" items from the
          chain (items added as ancestors, not because they matched
          filter criteria)
        - Recursively remove filter_forced items that have no visible
          children
        - The recursion handles grandparents that become orphans when
          their children are removed
        """
        self.__status_changed = False  # Every status is read now
        # Call parent reset first (does normal filtering + ancestor
        # addition)
        super().reset(event=event)

        if not self.tree_mode():
            return

        # Get filter_forced items from entire filter chain (e.g.,
        # parents added by CategoryFilter as ancestors of categorized
        # children)
        filter_forced = self.get_accumulated_filter_forced()
        if not filter_forced:
            return

        # Recursive cleanup: remove filter_forced items with no visible
        # children. We loop until no more removals because removing a
        # parent may make its grandparent an orphan too.
        current_items = set(self)
        changed = True
        while changed:
            changed = False
            for item in list(filter_forced):
                if item in current_items:
                    # Check if item has any children still in the
                    # visible set
                    has_visible_child = any(
                        child in current_items for child in item.children()
                    )
                    if not has_visible_child:
                        # This item was only included as an ancestor and
                        # now has no visible children - remove it
                        current_items.discard(item)
                        filter_forced.discard(item)
                        changed = True  # Removal may create new orphans

        # Apply the cleanup by removing orphaned items
        orphans = set(self) - current_items
        if orphans:
            self.remove_items_from_self(list(orphans), event=event)

    def filter_items(self, tasks):
        return [task for task in tasks if self.filter_task(task)]

    def filter_task(self, task):
        result = True
        if task.computed_status() in self.__statuses_to_hide:
            result = False
        elif (
            self.__hide_composite_tasks
            and not self.tree_mode()
            and task.children()
        ):
            result = False  # Hide composite task
        return result

    def has_filter(self):
        return len(self.__statuses_to_hide) != 0 or (
            self.__hide_composite_tasks and not self.tree_mode()
        )
