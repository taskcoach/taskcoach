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
from taskcoachlib.config import settings
from taskcoachlib.i18n import _
from taskcoachlib import help
from taskcoachlib.domain import task
from . import effort


class MaxDateTimeMixin:
    def max_date_time(self):
        stop_times = [
            effort.get_stop()
            for effort in self
            if effort.get_stop() is not None
        ]
        return max(stop_times) if stop_times else None


class EffortUICommandNamesMixin:
    new_item_menu_text = _("&New effort...\tCtrl+E")
    new_item_help_text = help.effort_new


class EffortList(
    patterns.SetDecorator, MaxDateTimeMixin, EffortUICommandNamesMixin
):
    """EffortList observes a TaskList and contains all effort records of
    all tasks in the underlying TaskList."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.register_observer(
            self.on_efforts_changed,
            event_type=task.Task.efforts_changed_event_type(),
        )

    def extend_self(self, tasks, event=None):
        """This method is called when a task is added to the observed
        list. It overrides ObservableListObserver.extend_self whose
        default behaviour is to add the item that is added to the
        observed
        list to the observing list (this list) unchanged. But we want to
        add the efforts of the tasks, rather than the tasks
        themselves."""
        efforts_to_add = []
        for each_task in tasks:
            efforts_to_add.extend(each_task.efforts())
        super().extend_self(efforts_to_add, event)
        _send_tracking_changed(efforts_to_add, True)

    def remove_items_from_self(self, tasks, event=None):
        """This method is called when a task is removed from the
        observed list. It overrides
        ObservableListObserver.remove_items_from_self whose default
        behaviour is to remove the item that was removed from the
        observed list from the observing list (this list) unchanged. But
        we want to remove the efforts of the tasks, rather than the
        tasks themselves."""
        efforts_to_remove = []
        for each_task in tasks:
            efforts_to_remove.extend(each_task.efforts())
        _send_tracking_changed(efforts_to_remove, False)
        super().remove_items_from_self(efforts_to_remove, event)

    def on_efforts_changed(self, event):
        for sender in event.sources():
            # By identity: a copy of one of our tasks (same id), such as
            # a merged file's, is another file's
            if not any(sender is each for each in self.observable()):
                continue
            new_efforts, old_efforts = event.value(sender)
            added = [each for each in new_efforts if each not in old_efforts]
            removed = [each for each in old_efforts if each not in new_efforts]
            super().extend_self(added)
            super().remove_items_from_self(removed)
            _send_tracking_changed(added, True)
            _send_tracking_changed(removed, False)

    def tasks_to_resume(self):
        """The tasks Resume tracks again: those of the efforts that end
        latest, at the same second, as one Stop ends them. Nothing is
        remembered, so an effort typed in to end then counts too. With
        one task tracked at a time, only the one started last of them
        (docs/EFFORTS.md, Tracking)."""
        latest = self.max_date_time()
        if latest is None:
            return []
        efforts = [
            each
            for each in self
            if each.get_stop() == latest and each.task() is not None
        ]
        if not settings.feature.track_several_tasks:
            efforts = sorted(efforts, key=lambda each: each.get_start())[-1:]
        tasks = {each.task() for each in efforts}
        return sorted(tasks, key=lambda each: each.subject(recursive=True))

    def original_length(self):
        """Do not delegate original_length to the underlying TaskList
        because that would return a number of tasks, and not the number
        of effort records."""
        return len(self)

    def remove_items(self, efforts):
        """We override ObservableListObserver.remove_items because the
        default implementation is to remove the arguments from the
        original list, which in this case would mean removing efforts
        from a task list. Since that wouldn't work we remove the efforts
        from the tasks by hand."""
        for each_effort in efforts:
            task = each_effort.task()
            if task:
                task.remove_effort(each_effort)

    def extend(self, efforts):
        """We override ObservableListObserver.extend because the default
        implementation is to add the arguments to the original list,
        which in this case would mean adding efforts to a task list.
        Since that wouldn't work we add the efforts to the tasks by
        hand."""
        for each_effort in efforts:
            task = each_effort.task()
            if task:
                task.add_effort(each_effort)


def _send_tracking_changed(efforts, tracking):
    """Tell that the efforts being tracked among these start or stop
    being tracked by the list."""
    tracked = [each for each in efforts if each.get_stop() is None]
    if tracked:
        event = patterns.Event()
        for each in tracked:
            event.add_source(
                each, tracking, type=each.tracking_changed_event_type()
            )
        event.send()


class EffortListTracker(patterns.Observer):
    """EffortListTracker observes an EffortList and keeps track of
    currently tracked efforts."""

    def __init__(self, effort_list, include_composites=False):
        """@param effort_list: The effort list to observe.
        @param include_composites: if False, composite efforts will be
            ignored."""
        super().__init__()

        self.__effort_list = effort_list
        self.__include_composites = include_composites

        # A list, not a set: when an effort moves to another task, the
        # event that it was (re)added to the effort list can come
        # before the one that it was removed; a set would then lose it.
        self.__tracked_efforts = self.__filter_tracked_efforts(
            self.__effort_list
        )

        self.register_observer(
            self.on_effort_added,
            event_type=self.__effort_list.add_item_event_type(),
            event_source=self.__effort_list,
        )
        self.register_observer(
            self.on_effort_removed,
            event_type=self.__effort_list.remove_item_event_type(),
            event_source=self.__effort_list,
        )
        self.register_observer(
            self.on_tracking_changed,
            event_type=effort.Effort.tracking_changed_event_type(),
        )

    @classmethod
    def changed_event_type(cls):
        """The tracked efforts changed; the tracker is the source."""
        return "effortlisttracker.changed"

    def __send_changed(self):
        patterns.Event(self.changed_event_type(), self).send()

    def tracked_efforts(self):
        return self.__tracked_efforts

    def on_effort_added(self, event):
        self.__tracked_efforts.extend(
            self.__filter_tracked_efforts(event.values())
        )
        self.__send_changed()

    def on_effort_removed(self, event):
        for each_effort in event.values():
            if each_effort in self.__tracked_efforts:
                self.__tracked_efforts.remove(each_effort)
        self.__send_changed()

    def on_tracking_changed(self, event):
        changed = False
        for sender in event.sources():
            if sender.parent() is None and not self.__include_composites:
                continue
            if sender not in self.__effort_list:
                continue
            if event.value(sender):
                if sender not in self.__tracked_efforts:
                    self.__tracked_efforts.extend([sender])
            else:
                if sender in self.__tracked_efforts:
                    self.__tracked_efforts.remove(sender)
            changed = True
        if changed:
            self.__send_changed()

    @staticmethod
    def __filter_tracked_efforts(efforts):
        return [effort for effort in efforts if effort.is_being_tracked()]
