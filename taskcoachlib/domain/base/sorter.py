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
from taskcoachlib.domain import date
from taskcoachlib.patterns.snapshot import after_restoring, is_restoring
from taskcoachlib.tools import names


def _tie_break_key(item):
    # Some items (e.g. CompositeEffortPerPeriod) have neither
    if hasattr(item, "id"):
        return (item.creation_date_time(), item.id())
    return (date.DateTime.min, "")


class Sorter(patterns.ListDecorator):
    """This class decorates a list and sorts its contents."""

    def __init__(self, *args, **kwargs):
        self._sort_keys = kwargs.pop("sort_by", ["subject"])
        self._sort_case_sensitive = kwargs.pop("sort_case_sensitive", True)
        super().__init__(*args, **kwargs)
        for sort_key in self._sort_keys:
            self._register_observer_for_attribute(sort_key.lstrip("-"))
        self.reset()

    def thaw(self):
        super().thaw()
        if not self.is_frozen():
            self.reset()

    def detach(self):
        super().detach()
        for sort_key in self._sort_keys:
            self._remove_observer_for_attribute(sort_key.lstrip("-"))

    @classmethod
    def sort_event_type(cls):
        return "%s.sorted" % cls.__name__

    @patterns.event_source
    def extend_self(self, items, event=None):
        super().extend_self(items, event)
        self.reset()

    def is_ascending(self):
        if self._sort_keys:
            return not self._sort_keys[0].startswith("-")
        return True

    def sort_keys(self):
        return self._sort_keys

    # We don't implement remove_items_from_self() because there is no
    # need to resort when items are removed since after removing items
    # the remaining items are still in the right order.

    def sort_by(self, sort_key):
        if self._sort_keys and self._sort_keys[0] == sort_key:
            if sort_key == "ordering":
                return
            self._sort_keys[0] = "-" + sort_key
        elif self._sort_keys and self._sort_keys[0] == "-" + sort_key:
            self._sort_keys[0] = sort_key
        elif self._sort_keys and sort_key in self._sort_keys:
            self._sort_keys.remove(sort_key)
            self._sort_keys.insert(0, sort_key)
        elif self._sort_keys and ("-" + sort_key) in self._sort_keys:
            self._sort_keys.remove("-" + sort_key)
            self._sort_keys.insert(0, sort_key)
        else:
            self._sort_keys.insert(0, sort_key)
            self._register_observer_for_attribute(sort_key)

        self.reset()

    def sort_case_sensitive(self, sort_case_sensitive):
        self._sort_case_sensitive = sort_case_sensitive
        self.reset()

    def sort_ascending(self, ascending=True):
        if self._sort_keys:
            if (ascending and self._sort_keys[0].startswith("-")) or (
                not ascending and not self._sort_keys[0].startswith("-")
            ):
                self.sort_by(self._sort_keys[0].lstrip("-"))

    def reset(self, force_event=False):
        """reset does the actual sorting. If the order of the list
        changes, observers are notified by means of the list-sorted
        event."""
        if self.is_frozen():
            return

        old_self = self[:]
        # Tie-break first (least significant): items with equal sort
        # keys keep their creation order, then their ID, so the order
        # is deterministic
        self.sort(key=_tie_break_key)
        for sort_key in reversed(self._sort_keys):
            self.sort(
                key=self.create_sort_key_function(sort_key.lstrip("-")),
                reverse=sort_key.startswith("-"),
            )
        if force_event or self != old_self:
            patterns.Event(self.sort_event_type(), self).send()

    def create_sort_key_function(self, sort_key):
        """create_sort_key_function returns a function that is passed to
        the builtin list.sort method to extract the sort key from each
        element in the list. We expect the domain object class to
        provide a <sort_key>_sort_function(sort_case_sensitive) method
        that returns the sort_key_function for the sort_key."""
        return self._get_sort_key_function(sort_key)(
            sort_case_sensitive=self._sort_case_sensitive
        )

    def _get_sort_key_function(self, sort_key):
        try:
            return getattr(
                self.domain_object_class,
                "%s_sort_function" % names.snake_case(sort_key),
            )
        except AttributeError:
            from taskcoachlib.meta.debug import log_step

            log_step(
                "%s_sort_function not found on %s - falling back to subject"
                % (
                    names.snake_case(sort_key),
                    self.domain_object_class.__name__,
                ),
                prefix="SORTER",
            )
            return self._get_sort_key_function("subject")

    def _register_observer_for_attribute(self, attribute):
        for event_type in self._get_sort_event_types(attribute):
            patterns.Publisher().register_observer(
                self.on_attribute_changed, event_type=event_type
            )

    def _remove_observer_for_attribute(self, attribute):
        for event_type in self._get_sort_event_types(attribute):
            patterns.Publisher().remove_observer(
                self.on_attribute_changed, event_type=event_type
            )

    def on_attribute_changed(self, event):
        self.reset()

    @classmethod
    def sorted_classes(cls):
        """The classes of the items sorted: each sends its own change
        events."""
        return (cls.domain_object_class,)

    def _get_sort_event_types(self, attribute):
        event_types = []
        for klass in self.sorted_classes():
            getter = getattr(
                klass,
                "%s_sort_event_types" % names.snake_case(attribute),
                None,
            )
            for event_type in getter() if getter else ():
                if event_type not in event_types:
                    event_types.append(event_type)
        return event_types


class TreeSorter(Sorter):
    def __init__(self, *args, **kwargs):
        self.__root_items = None  # Cached root items
        self.__positions = None  # Cached {item: its place in the list}
        self.__restored = set()  # What the values put back changed
        super().__init__(*args, **kwargs)
        for event_type in (
            self.domain_object_class.add_child_event_type(),
            self.domain_object_class.remove_child_event_type(),
        ):
            self.register_observer(
                self.__on_children_changed, event_type=event_type
            )

    def detach(self):
        super().detach()
        self.remove_observer(self.__on_children_changed)

    def __on_children_changed(self, event):
        if is_restoring():
            self.__note_restored("moved")

    def __note_restored(self, change):
        self.__restored.add(change)
        after_restoring(self.__on_restored)

    def __on_restored(self):
        # An action moves items out of the list and back, which tells
        # the views. Undo and redo put a move's links back alone
        # (docs/UNDO_REDO.md): then sort again and tell them, once
        restored, self.__restored = self.__restored, set()
        if restored == {"moved"}:
            self.reset(force_event=True)

    def tree_mode(self):
        return True

    def create_sort_key_function(self, key):
        """create_sort_key_function returns a function that is passed to
        the builtin list.sort method to extract the sort key from each
        element in the list. We expect the domain object class to
        provide a <sort_key>_sort_function(sort_case_sensitive,
        tree_mode) method that returns the sort_key_function for the
        sort_key."""
        return self._get_sort_key_function(key)(
            sort_case_sensitive=self._sort_case_sensitive,
            tree_mode=self.tree_mode(),
        )

    def reset(self, *args, **kwargs):
        self.__forget_cached()
        return super().reset(*args, **kwargs)

    @patterns.event_source
    def extend_self(self, items, event=None):
        self.__forget_cached()
        if is_restoring():
            self.__note_restored("listed")
        return super().extend_self(items, event=event)

    @patterns.event_source
    def remove_items_from_self(self, items_to_remove, event=None):
        self.__forget_cached()
        if is_restoring():
            self.__note_restored("listed")
        # Whether a removal can come without the children is not known
        # (docs/REFINEMENT_REFACTOR.md, P279)
        items_to_remove = set(items_to_remove)
        if self.tree_mode():
            for item in items_to_remove.copy():
                items_to_remove.update(item.children(recursive=True))
        items_to_remove = [item for item in items_to_remove if item in self]
        return super().remove_items_from_self(items_to_remove, event=event)

    def root_items(self):
        """Return the root items, i.e. items without a parent."""
        if self.__root_items is None:
            self.__root_items = [
                item for item in self if item.parent() is None
            ]
        return self.__root_items

    def children_of(self, parent):
        """The parent's own subitems that this list holds, in its order:
        their places are looked up, the list is not searched."""
        if self.__positions is None:
            self.__positions = {item: place for place, item in enumerate(self)}
        positions = self.__positions
        return sorted(
            (child for child in parent.children() if child in positions),
            key=positions.__getitem__,
        )

    def __forget_cached(self):
        # The list changes only here: items added, removed or sorted
        self.__root_items = None
        self.__positions = None
