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

from . import observer
from .field import LinkField, ListField


class Composite:
    def __init__(self, children=None, parent=None):
        super().__init__()
        # Stored fields (docs/UNDO_REDO.md, Architecture)
        self.__parent = LinkField(parent, self)
        self.__children = ListField(children, self, self._children_restored)
        for child in self.__children.get():
            # Only the link: building an item changes no child (a
            # subclass's set_parent may date one)
            Composite.set_parent(child, self)

    def _children_restored(self, added, removed, event=None):
        pass  # An observable composite tells its observers

    def __getcopystate__(self):
        """Return the information needed to create a copy as a dict."""
        try:
            state = super().__getcopystate__()
        except AttributeError:
            state = dict()
        state.update(
            dict(
                children=[child.copy() for child in self.__children.get()],
                parent=self.parent(),
            )
        )
        return state

    def parent(self):
        return self.__parent.get()

    def ancestors(self):
        """Return the parent, and its parent, etc., as a list."""
        parent = self.parent()
        return parent.ancestors() + [parent] if parent else []

    def family(self):
        """Return this object, its ancestors and all of its children
        (recursively)."""
        return self.ancestors() + [self] + self.children(recursive=True)

    def set_parent(self, parent):
        self.__parent.set(parent)

    def children(self, recursive=False):
        if recursive:
            result = self.__children.get()[:]
            for child in self.__children.get():
                result.extend(child.children(recursive=True))
            return result
        else:
            return self.__children.get()

    def siblings(self, recursive=False):
        parent = self.parent()
        if parent:
            result = [child for child in parent.children() if child != self]
            if recursive:
                for child in result[:]:
                    result.extend(child.children(recursive=True))
            return result
        else:
            return []

    def copy(self, *args, **kwargs):
        kwargs["parent"] = self.parent()
        kwargs["children"] = [child.copy() for child in self.children()]
        return self.__class__(*args, **kwargs)

    def new_child(self, *args, **kwargs):
        kwargs["parent"] = self
        return self.__class__(*args, **kwargs)

    def add_child(self, child):
        self.__children.get().append(child)
        child.set_parent(self)

    def remove_child(self, child):
        self.__children.get().remove(child)
        # We don't reset the parent of the child, because that makes
        # restoring the parent-child relationship easier.


class ObservableComposite(Composite):

    @observer.event_source
    def _children_restored(self, added, removed, event=None):
        if removed:
            self.remove_child_event(event, *removed)
        if added:
            self.add_child_event(event, *added)

    @observer.event_source
    def add_child(self, child, event=None):
        super().add_child(child)
        self.add_child_event(event, child)

    def add_child_event(self, event, *children):
        event.add_source(
            self, *children, **dict(type=self.add_child_event_type())
        )

    @classmethod
    def add_child_event_type(cls):
        return "composite(%s).child.add" % cls

    @observer.event_source
    def remove_child(self, child, event=None):
        super().remove_child(child)
        self.remove_child_event(event, child)

    def remove_child_event(self, event, *children):
        event.add_source(
            self, *children, **dict(type=self.remove_child_event_type())
        )

    @classmethod
    def remove_child_event_type(cls):
        return "composite(%s).child.remove" % cls

    @classmethod
    def modification_event_types(cls):
        try:
            event_types = super().modification_event_types()
        except AttributeError:
            event_types = []
        return event_types + [
            cls.add_child_event_type(),
            cls.remove_child_event_type(),
        ]


class CompositeCollection:
    def __init__(self, init_list=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.extend(init_list or [])

    def append(self, composite, event=None):
        return self.extend([composite], event=event)

    @observer.event_source
    def extend(self, composites, event=None):
        if not composites:
            return
        composites_and_all_children = self._composites_and_all_children(
            composites
        )
        super().extend(composites_and_all_children, event=event)
        self._add_composites_to_parent(composites, event)

    def _composites_and_all_children(self, composites):
        composites_and_all_children = set(composites)
        for composite in composites:
            composites_and_all_children |= set(
                composite.children(recursive=True)
            )
        return list(composites_and_all_children)

    def _add_composites_to_parent(self, composites, event):
        for composite in composites:
            parent = composite.parent()
            if (
                parent
                and parent in self
                and composite not in parent.children()
            ):
                parent.add_child(composite, event=event)

    def remove(self, composite, event=None):
        return (
            self.remove_items([composite], event=event)
            if composite in self
            else event
        )

    @observer.event_source
    def remove_items(self, composites, event=None):
        if not composites:
            return
        composites_and_all_children = self._composites_and_all_children(
            composites
        )
        super().remove_items(composites_and_all_children, event=event)
        self._remove_composites_from_parent(composites, event)

    def _remove_composites_from_parent(self, composites, event):
        for composite in composites:
            parent = composite.parent()
            if parent:
                parent.remove_child(composite, event=event)

    def root_items(self):
        return [
            composite
            for composite in self
            if composite.parent() is None or composite.parent() not in self
        ]


class CompositeSet(CompositeCollection, observer.ObservableSet):
    pass
