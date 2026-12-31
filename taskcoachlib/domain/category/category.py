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

from weakref import WeakSet

from taskcoachlib import patterns
from taskcoachlib.domain import base, note, attachment


class Category(
    attachment.AttachmentOwner, note.NoteOwner, base.CompositeObject
):
    """Category class for organizing tasks and notes.

    Appearance (derived and effective values) is handled by the base
    class and the master loop. No explicit calls needed.
    """

    def __init__(
        self,
        subject,
        members=None,
        children=None,
        filtered=False,
        parent=None,
        description="",
        exclusive_subcategories=False,
        style_priority=0,
        *args,
        **kwargs
    ):
        super().__init__(
            subject=subject,
            children=children or [],
            parent=parent,
            description=description,
            *args,
            **kwargs
        )
        # Membership is the items' own data, their categories; this is
        # its index, kept by them alone (docs/ATTRIBUTE_PATTERN.md,
        # Modification Date). Every item that claims the category, in
        # the file or not (a copy, a deleted item kept for undo)
        self.__members = WeakSet()
        # Outside the file (a copy, a deleted category), the members
        # that rejoin it when it enters
        self.__rejoining = list(members or [])
        self.__filtered = filtered
        self.__exclusive_subcategories = base.Attribute(
            exclusive_subcategories,
            self,
            self._on_exclusive_subcategories_changed,
        )
        self.__style_priority = base.Attribute(
            style_priority, self, self.style_priority_changed_event
        )
        # Note: Effective appearance is computed by the master loop

    @classmethod
    def filter_changed_event_type(cls):
        """Event type to notify observers that the items belonging to
        this category are filtered or not."""
        return "category.filter"

    @classmethod
    def member_added_event_type(cls):
        """An item's categories now hold this one."""
        return "category.member.added"

    @classmethod
    def member_removed_event_type(cls):
        """An item's categories no longer hold this one."""
        return "category.member.removed"

    @classmethod
    def exclusive_subcategories_changed_event_type(cls):
        """Event type to notify observers that subcategories have become
        exclusive (or vice versa)."""
        return "category.exclusiveSubcategories"

    @classmethod
    def style_priority_changed_event_type(cls):
        """Event type to notify observers that style priority has
        changed."""
        return "category.stylePriority"

    @classmethod
    def modification_event_types(cls):
        event_types = super().modification_event_types()
        return event_types + [
            cls.filter_changed_event_type(),
            cls.member_added_event_type(),
            cls.member_removed_event_type(),
            cls.exclusive_subcategories_changed_event_type(),
            cls.style_priority_changed_event_type(),
        ]

    def __getcopystate__(self):
        state = super().__getcopystate__()
        state.update(
            dict(
                # A copy's members join it when it is pasted
                members=list(self.__members) + self.__rejoining,
                filtered=self.__filtered,
                style_priority=self.style_priority(),
            )
        )
        return state

    def subject_changed_event(self, event):
        super().subject_changed_event(event)
        self.category_subject_changed_event(event)

    def category_subject_changed_event(self, event):
        subject = self.subject()
        for member in self.members(recursive=True):
            member.category_subject_changed_event(event, subject)

    def members(self, recursive=False):
        """The items that claim this category (their categories hold
        it); whether each is in the file is the file's to say."""
        result = set(self.__members)
        if recursive:
            for child in self.children():
                result |= child.members(recursive)
        return result

    def member_joined(self, item, event=None):
        """Called by an item whose categories now hold it."""
        self.__members.add(item)
        if event is not None:
            self.member_added_event(event, item)

    def member_left(self, item, event=None):
        """Called by an item whose categories no longer hold it."""
        self.__members.discard(item)
        if event is not None:
            self.member_removed_event(event, item)

    def leave_file(self, event=None):
        """Deleted or cut: the members lose it, and it remembers them
        to rejoin if it comes back (paste)."""
        self.__rejoining = list(self.__members)
        for each in self.__rejoining:
            each.remove_category(self, event=event)

    def enter_file(self, event=None):
        """Added (paste): the members it remembers, a copy's too,
        rejoin it. Undo puts the members' categories back itself."""
        rejoining, self.__rejoining = self.__rejoining, []
        for each in rejoining:
            each.add_category(self, event=event)

    def member_added_event(self, event, *members):
        event.add_source(self, *members, type=self.member_added_event_type())

    def member_removed_event(self, event, *members):
        event.add_source(self, *members, type=self.member_removed_event_type())

    def is_filtered(self):
        return self.__filtered

    @patterns.event_source
    def set_filtered(self, filtered=True, event=None):
        if filtered == self.__filtered:
            return
        self.__filtered = filtered
        self.filter_changed_event(event)

    def filter_changed_event(self, event):
        event.add_source(
            self, self.is_filtered(), type=self.filter_changed_event_type()
        )

    def _on_effective_icon_changed(self, event):
        """Its items show this icon in their Category icons column, so
        the event names them too."""
        super()._on_effective_icon_changed(event)
        for member in self.members():
            event.add_source(
                member, type=member.effective_icon_changed_event_type()
            )

    def has_exclusive_subcategories(self):
        return self.__exclusive_subcategories.get()

    def is_mutual_exclusive(self):
        parent = self.parent()
        return parent and parent.has_exclusive_subcategories()

    def make_subcategories_exclusive(self, exclusive=True, event=None):
        self.__exclusive_subcategories.set(exclusive, event=event)

    def _on_exclusive_subcategories_changed(self, event):
        self.exclusive_subcategories_event(event)
        if not base.is_restoring():
            for child in self.children():
                child.set_filtered(False, event=event)

    def exclusive_subcategories_event(self, event):
        event.add_source(
            self,
            self.has_exclusive_subcategories(),
            type=self.exclusive_subcategories_changed_event_type(),
        )

    # Style Priority - determines which category's style wins when a
    # task has multiple categories
    # Higher priority wins. Default is 0.

    def style_priority(self):
        """Return the style priority for this category."""
        return self.__style_priority.get()

    def set_style_priority(self, priority, event=None):
        """Set the style priority for this category."""
        self.__style_priority.set(priority, event=event)

    def style_priority_changed_event(self, event):
        event.add_source(
            self,
            self.style_priority(),
            type=self.style_priority_changed_event_type(),
        )
