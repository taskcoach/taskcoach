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
from taskcoachlib.domain.date import Timestamp
from taskcoachlib.patterns.snapshot import is_restoring, register_item
from taskcoachlib.tools import text
from . import attribute
from .appearance import FIELD_DEFAULTS, FIELD_NO_VALUE_SOURCE, shown
import functools
import uuid
import re


def new_id():
    """A new item's ID: a random UUID (version 4) from the operating
    system's cryptographic source, no machine data
    (docs/PERSISTENCE_XML.md, IDs)."""
    return str(uuid.uuid4())


@functools.total_ordering
class Object:
    rx_attributes = re.compile(r"\[(\w+):(.+)\]")

    _long_zero = 0

    def __init__(self, *args, **kwargs):
        self.__creation_date_time = (
            kwargs.pop("creation_date_time", None) or Timestamp.now()
        )
        # A new item was last modified when it was created. The date
        # itself dates nothing
        self.__modification_date_time = attribute.Attribute(
            kwargs.pop("modification_date_time", None)
            or self.__creation_date_time,
            self,
            self._on_modification_datetime_changed,
            dates=False,
        )
        self.__subject = attribute.Attribute(
            kwargs.pop("subject", ""),
            self,
            self.subject_changed_event,
            normalize=text.single_line,
        )
        self.__description = attribute.Attribute(
            kwargs.pop("description", ""),
            self,
            self.description_changed_event,
            normalize=text.multi_line,
        )
        self.__fg_color = attribute.Attribute(
            kwargs.pop("fg_color", None), self, self.appearance_changed_event
        )
        self.__bg_color = attribute.Attribute(
            kwargs.pop("bg_color", None), self, self.appearance_changed_event
        )
        self.__font = attribute.Attribute(
            kwargs.pop("font", None), self, self.appearance_changed_event
        )
        from taskcoachlib.gui.icons.icon_library import icon_catalog

        self.__icon_id = attribute.Attribute(
            icon_catalog.normalize_icon_id(kwargs.pop("icon", "")),
            self,
            self.appearance_changed_event,
        )
        self.__ordering = attribute.Attribute(
            kwargs.pop("ordering", Object._long_zero),
            self,
            self.ordering_changed_event,
        )
        self.__preview_shown = kwargs.pop("preview_shown", False)
        self.__id = kwargs.pop("id", None) or new_id()

        # Derived SSOT fields (value + source for each appearance type)
        self.__derived_fg_color_value = attribute.Attribute(
            None, self, self._on_derived_fg_color_changed, volatile=True
        )
        self.__derived_fg_color_source = attribute.Attribute(
            None, self, self._on_derived_fg_color_changed, volatile=True
        )
        self.__derived_bg_color_value = attribute.Attribute(
            None, self, self._on_derived_bg_color_changed, volatile=True
        )
        self.__derived_bg_color_source = attribute.Attribute(
            None, self, self._on_derived_bg_color_changed, volatile=True
        )
        self.__derived_icon_value = attribute.Attribute(
            None, self, self._on_derived_icon_changed, volatile=True
        )
        self.__derived_icon_source = attribute.Attribute(
            None, self, self._on_derived_icon_changed, volatile=True
        )
        self.__derived_font_value = attribute.Attribute(
            None, self, self._on_derived_font_changed, volatile=True
        )
        self.__derived_font_source = attribute.Attribute(
            None, self, self._on_derived_font_changed, volatile=True
        )

        # Effective SSOT fields (value + source + default for
        # colors/font, value + source for icon)
        self.__effective_fg_color_value = attribute.Attribute(
            None, self, self._on_effective_fg_color_changed, volatile=True
        )
        self.__effective_fg_color_source = attribute.Attribute(
            None, self, self._on_effective_fg_color_changed, volatile=True
        )
        self.__effective_fg_color_default = attribute.Attribute(
            None, self, self._on_effective_fg_color_changed, volatile=True
        )
        self.__effective_bg_color_value = attribute.Attribute(
            None, self, self._on_effective_bg_color_changed, volatile=True
        )
        self.__effective_bg_color_source = attribute.Attribute(
            None, self, self._on_effective_bg_color_changed, volatile=True
        )
        self.__effective_bg_color_default = attribute.Attribute(
            None, self, self._on_effective_bg_color_changed, volatile=True
        )
        self.__effective_icon_value = attribute.Attribute(
            None, self, self._on_effective_icon_changed, volatile=True
        )
        self.__effective_icon_source = attribute.Attribute(
            None, self, self._on_effective_icon_changed, volatile=True
        )
        self.__effective_font_value = attribute.Attribute(
            None, self, self._on_effective_font_changed, volatile=True
        )
        self.__effective_font_source = attribute.Attribute(
            None, self, self._on_effective_font_changed, volatile=True
        )
        self.__effective_font_default = attribute.Attribute(
            None, self, self._on_effective_font_changed, volatile=True
        )

        super().__init__(*args, **kwargs)
        # Its stored fields are in the undo log's snapshots
        register_item(self)

    def __repr__(self):
        return self.subject()

    def __eq__(self, other):
        if not isinstance(other, Object):
            return NotImplemented
        return self.id() == other.id()

    def __lt__(self, other):
        if not isinstance(other, Object):
            return NotImplemented
        return self.id() < other.id()

    def __hash__(self):
        return hash(self.id())

    def __getcopystate__(self):
        """Return a dictionary that can be passed to __init__ when
        creating a copy of the object.

        E.g. copy = obj.__class__(**original.__getcopystate__())"""
        # Only invoke super if another class in the MRO provides it
        if hasattr(super(), "__getcopystate__"):
            state = super().__getcopystate__()
        else:
            state = dict()
        # Note that we don't put the id and the creation date/time in
        # the state dict, because a copy should get a new id and a new
        # creation date/time
        state.update(
            dict(
                subject=self.__subject.get(),
                description=self.__description.get(),
                fg_color=self.__fg_color.get(),
                bg_color=self.__bg_color.get(),
                font=self.__font.get(),
                icon=self.__icon_id.get(),
                ordering=self.__ordering.get(),
            )
        )
        return state

    def copy(self):
        state = self.__getcopystate__()
        return self.__class__(**state)

    # Id:

    def id(self):
        return self.__id

    # Custom attributes
    def custom_attributes(self, section_name):
        attributes = set()
        for line in self.description().split("\n"):
            match = self.rx_attributes.match(line.strip())
            if match and match.group(1) == section_name:
                attributes.add(match.group(2))
        return attributes

    # Editing date/time:

    def creation_date_time(self):
        return self.__creation_date_time

    def modification_date_time(self):
        return self.__modification_date_time.get()

    def set_modification_datetime(self, date_time, event=None):
        """Set by the stored fields' Attributes when they change, and
        restored from the file when loading."""
        self.__modification_date_time.set(date_time, event=event)

    def modified_now(self, event=None):
        """A stored field changed: the item is dated now, except while
        values are put back (undo, redo, merging), which edits
        nothing."""
        if not is_restoring():
            self.set_modification_datetime(Timestamp.now(), event=event)

    def _on_modification_datetime_changed(self, event):
        event.add_source(
            self,
            self.modification_date_time(),
            type=self.modification_datetime_changed_event_type(),
        )

    @classmethod
    def modification_datetime_changed_event_type(cls):
        """Not a stored field's change: it does not mark the file
        unsaved."""
        return "%s.modificationDateTime" % cls

    @classmethod
    def modification_date_time_sort_event_types(cls):
        # Found by name, from the sort key
        # (Sorter._get_sort_event_types)
        return (cls.modification_datetime_changed_event_type(),)

    @staticmethod
    def modification_date_time_sort_function(**kwargs):
        return lambda item: item.modification_date_time()

    @staticmethod
    def creation_date_time_sort_function(**kwargs):
        return lambda item: item.creation_date_time()

    # Subject:

    def subject(self):
        return self.__subject.get()

    def set_subject(self, subject, event=None):
        self.__subject.set(subject, event=event)

    def subject_changed_event(self, event):
        event.add_source(
            self, self.subject(), type=self.subject_changed_event_type()
        )

    @classmethod
    def subject_changed_event_type(cls):
        return "%s.subject" % cls

    @staticmethod
    def subject_sort_function(**kwargs):
        """Function to pass to list.sort when sorting by subject."""
        if kwargs.get("sort_case_sensitive", False):
            return lambda item: item.subject()
        else:
            return lambda item: item.subject().lower()

    @classmethod
    def subject_sort_event_types(cls):
        """The event types that influence the subject sort order."""
        return (cls.subject_changed_event_type(),)

    # Ordering:

    def ordering(self):
        return self.__ordering.get()

    def set_ordering(self, ordering, event=None):
        self.__ordering.set(ordering, event=event)

    def ordering_changed_event(self, event):
        event.add_source(
            self, self.ordering(), type=self.ordering_changed_event_type()
        )

    @classmethod
    def ordering_changed_event_type(cls):
        return "%s.ordering" % cls

    @staticmethod
    def ordering_sort_function(**kwargs):
        return lambda item: item.ordering()

    @classmethod
    def ordering_sort_event_types(cls):
        return (cls.ordering_changed_event_type(),)

    # Description:

    def description(self):
        return self.__description.get()

    def set_description(self, description, event=None):
        self.__description.set(description, event=event)

    def description_changed_event(self, event):
        event.add_source(
            self,
            self.description(),
            type=self.description_changed_event_type(),
        )

    @classmethod
    def description_changed_event_type(cls):
        return "%s.description" % cls

    @staticmethod
    def description_sort_function(**kwargs):
        """Function to pass to list.sort when sorting by description."""
        if kwargs.get("sort_case_sensitive", False):
            return lambda item: item.description()
        else:
            return lambda item: item.description().lower()

    @classmethod
    def description_sort_event_types(cls):
        """The event types that influence the description sort order."""
        return (cls.description_changed_event_type(),)

    # Preview state:

    def is_preview_shown(self):
        """Whether a description editor opens in Markdown preview
        (docs/MARKDOWN.md)."""
        return self.__preview_shown

    def show_preview(self, show=True, notify=True):
        """Show the Markdown preview for this item's descriptions.
        Saved view state like the expansion state: it marks the file
        unsaved, sets no modification date and has no undo."""
        if show == self.__preview_shown:
            return
        self.__preview_shown = show
        if notify:
            patterns.Event(
                self.preview_shown_changed_event_type(), self, show
            ).send()

    @classmethod
    def preview_shown_changed_event_type(cls):
        return "%s.previewShown" % cls.__name__.lower()

    # Color:

    def set_foreground_color(self, color, event=None):
        self.__fg_color.set(color, event=event)

    def foreground_color(self):
        return self.__fg_color.get()

    def set_background_color(self, color, event=None):
        self.__bg_color.set(color, event=event)

    def background_color(self):
        return self.__bg_color.get()

    # Font:

    def font(self):
        return self.__font.get()

    def set_font(self, font, event=None):
        self.__font.set(font, event=event)

    # Icons:

    def icon_id(self):
        return self.__icon_id.get()

    def set_icon_id(self, icon_id, event=None):
        from taskcoachlib.gui.icons.icon_library import icon_catalog

        self.__icon_id.set(
            icon_catalog.normalize_icon_id(icon_id), event=event
        )

    # Event types:

    @classmethod
    def appearance_changed_event_type(cls):
        return "%s.appearance" % cls

    def appearance_changed_event(self, event):
        event.add_source(self, type=self.appearance_changed_event_type())
        # What the item shows follows at once, when set and when undo
        # or redo puts a style back
        from . import appearance

        for field_type in appearance.FIELD_TYPES:
            appearance.compute_effective(self, field_type)

    # --- Derived SSOT Getters ---

    def derived_fg_color(self):
        return self.__derived_fg_color_value.get() or FIELD_DEFAULTS["fgColor"]

    def derived_fg_color_source(self):
        return (
            self.__derived_fg_color_source.get()
            or FIELD_NO_VALUE_SOURCE["fgColor"]
        )

    def derived_bg_color(self):
        return self.__derived_bg_color_value.get() or FIELD_DEFAULTS["bgColor"]

    def derived_bg_color_source(self):
        return (
            self.__derived_bg_color_source.get()
            or FIELD_NO_VALUE_SOURCE["bgColor"]
        )

    def derived_icon(self):
        return self.__derived_icon_value.get() or FIELD_DEFAULTS["icon"]

    def derived_icon_source(self):
        return (
            self.__derived_icon_source.get() or FIELD_NO_VALUE_SOURCE["icon"]
        )

    def derived_font(self):
        return self.__derived_font_value.get() or FIELD_DEFAULTS["font"]

    def derived_font_source(self):
        return (
            self.__derived_font_source.get() or FIELD_NO_VALUE_SOURCE["font"]
        )

    # --- Derived SSOT Setters (for use by compute_derived) ---
    # Each sends one event for its value and source together

    @patterns.computed_event_source
    def set_derived_fg_color(self, value, source, event=None):
        self.__derived_fg_color_value.set(value, event=event)
        self.__derived_fg_color_source.set(source, event=event)

    @patterns.computed_event_source
    def set_derived_bg_color(self, value, source, event=None):
        self.__derived_bg_color_value.set(value, event=event)
        self.__derived_bg_color_source.set(source, event=event)

    @patterns.computed_event_source
    def set_derived_icon(self, value, source, event=None):
        self.__derived_icon_value.set(value, event=event)
        self.__derived_icon_source.set(source, event=event)

    @patterns.computed_event_source
    def set_derived_font(self, value, source, event=None):
        self.__derived_font_value.set(value, event=event)
        self.__derived_font_source.set(source, event=event)

    # --- Derived Event Handlers ---

    def _on_derived_fg_color_changed(self, event):
        event.add_source(self, type=self.derived_fg_color_changed_event_type())

    def _on_derived_bg_color_changed(self, event):
        event.add_source(self, type=self.derived_bg_color_changed_event_type())

    def _on_derived_icon_changed(self, event):
        event.add_source(self, type=self.derived_icon_changed_event_type())

    def _on_derived_font_changed(self, event):
        event.add_source(self, type=self.derived_font_changed_event_type())

    # --- Derived Event Types ---

    @classmethod
    def derived_fg_color_changed_event_type(cls):
        return "derived.fgColor"

    @classmethod
    def derived_bg_color_changed_event_type(cls):
        return "derived.bgColor"

    @classmethod
    def derived_icon_changed_event_type(cls):
        return "derived.icon"

    @classmethod
    def derived_font_changed_event_type(cls):
        return "derived.font"

    # --- Effective SSOT Getters ---

    def effective_fg_color(self):
        return (
            self.__effective_fg_color_value.get() or FIELD_DEFAULTS["fgColor"]
        )

    def effective_fg_color_source(self):
        return (
            self.__effective_fg_color_source.get()
            or FIELD_NO_VALUE_SOURCE["fgColor"]
        )

    def effective_fg_color_default(self):
        return (
            self.__effective_fg_color_default.get()
            or FIELD_DEFAULTS["fgColor"]
        )

    def effective_bg_color(self):
        return (
            self.__effective_bg_color_value.get() or FIELD_DEFAULTS["bgColor"]
        )

    def effective_bg_color_source(self):
        return (
            self.__effective_bg_color_source.get()
            or FIELD_NO_VALUE_SOURCE["bgColor"]
        )

    def effective_bg_color_default(self):
        return (
            self.__effective_bg_color_default.get()
            or FIELD_DEFAULTS["bgColor"]
        )

    def effective_icon(self):
        return self.__effective_icon_value.get() or FIELD_DEFAULTS["icon"]

    def effective_icon_source(self):
        return (
            self.__effective_icon_source.get() or FIELD_NO_VALUE_SOURCE["icon"]
        )

    def effective_font(self):
        return self.__effective_font_value.get() or FIELD_DEFAULTS["font"]

    def effective_font_source(self):
        return (
            self.__effective_font_source.get() or FIELD_NO_VALUE_SOURCE["font"]
        )

    def effective_font_default(self):
        return self.__effective_font_default.get() or FIELD_DEFAULTS["font"]

    # --- Shown styles: what every view draws, the effective styles the
    # master loop computes (docs/MASTER_SCHEDULER_REFACTOR.md, To Do 35)

    def shown_fg_color(self):
        return shown(self.effective_fg_color())

    def shown_bg_color(self):
        return shown(self.effective_bg_color())

    def shown_font(self):
        return shown(self.effective_font())

    def shown_icon_id(self):
        return self.effective_icon()

    # --- Effective SSOT Setters (for use by compute_effective) ---
    # Each sends one event for its value, default and source together

    @patterns.computed_event_source
    def set_effective_fg_color(self, value, default, source, event=None):
        self.__effective_fg_color_value.set(value, event=event)
        self.__effective_fg_color_default.set(default, event=event)
        self.__effective_fg_color_source.set(source, event=event)

    @patterns.computed_event_source
    def set_effective_bg_color(self, value, default, source, event=None):
        self.__effective_bg_color_value.set(value, event=event)
        self.__effective_bg_color_default.set(default, event=event)
        self.__effective_bg_color_source.set(source, event=event)

    @patterns.computed_event_source
    def set_effective_icon(self, value, source, event=None):
        # Icon has no default
        self.__effective_icon_value.set(value, event=event)
        self.__effective_icon_source.set(source, event=event)

    @patterns.computed_event_source
    def set_effective_font(self, value, default, source, event=None):
        self.__effective_font_value.set(value, event=event)
        self.__effective_font_default.set(default, event=event)
        self.__effective_font_source.set(source, event=event)

    # --- Effective Event Handlers ---

    def _on_effective_fg_color_changed(self, event):
        event.add_source(
            self, type=self.effective_fg_color_changed_event_type()
        )

    def _on_effective_bg_color_changed(self, event):
        event.add_source(
            self, type=self.effective_bg_color_changed_event_type()
        )

    def _on_effective_icon_changed(self, event):
        event.add_source(self, type=self.effective_icon_changed_event_type())

    def _on_effective_font_changed(self, event):
        event.add_source(self, type=self.effective_font_changed_event_type())

    # --- Effective Event Types ---

    @classmethod
    def effective_fg_color_changed_event_type(cls):
        return "effective.fgColor"

    @classmethod
    def effective_bg_color_changed_event_type(cls):
        return "effective.bgColor"

    @classmethod
    def effective_icon_changed_event_type(cls):
        return "effective.icon"

    @classmethod
    def effective_font_changed_event_type(cls):
        return "effective.font"

    @classmethod
    def effective_style_event_types(cls):
        """The events of the styles the views draw."""
        return (
            cls.effective_fg_color_changed_event_type(),
            cls.effective_bg_color_changed_event_type(),
            cls.effective_font_changed_event_type(),
            cls.effective_icon_changed_event_type(),
        )

    @classmethod
    def modification_event_types(cls):
        # Only invoke super if another class in the MRO provides it
        parent = super()
        if hasattr(parent, "modification_event_types"):
            event_types = parent.modification_event_types()
        else:
            event_types = []
        return event_types + [
            cls.subject_changed_event_type(),
            cls.description_changed_event_type(),
            cls.appearance_changed_event_type(),
            cls.ordering_changed_event_type(),
        ]


class CompositeObject(Object, patterns.ObservableComposite):
    def __init__(self, *args, **kwargs):
        self.__expanded_contexts = set(kwargs.pop("expanded_contexts", []))
        super().__init__(*args, **kwargs)

    def set_parent(self, parent):
        # The item's own link; its parent's children are the reverse.
        # Changing it sets the item's date (docs/ATTRIBUTE_PATTERN.md,
        # Modification Date)
        changed = parent is not self.parent()
        super().set_parent(parent)
        if changed:
            self.modified_now()

    def __getcopystate__(self):
        state = super().__getcopystate__()
        state.update(dict(expanded_contexts=self.expanded_contexts()))
        return state

    # Subject:

    def subject(self, recursive=False):
        subject = super().subject()
        if recursive and self.parent():
            subject = "%s -> %s" % (
                self.parent().subject(recursive=True),
                subject,
            )
        return subject

    def subject_changed_event(self, event):
        super().subject_changed_event(event)
        for child in self.children():
            child.subject_changed_event(event)

    @staticmethod
    def subject_sort_function(**kwargs):
        """Function to pass to list.sort when sorting by subject."""
        recursive = kwargs.get("tree_mode", False)
        if kwargs.get("sort_case_sensitive", False):
            return lambda item: item.subject(recursive=recursive)
        else:
            return lambda item: item.subject(recursive=recursive).lower()

    # Description:

    def description(self, recursive=False):
        # Allow for the recursive flag, but ignore it
        return super().description()

    # Expansion state:

    # Note: expansion state is stored by context. A context is a simple
    # string identifier (without comma's) to distinguish between
    # different contexts, i.e. viewers. A composite object may be
    # expanded in one context and collapsed in another.

    def is_expanded(self, context="None"):
        """Returns a boolean indicating whether the composite object is
        expanded in the specified context."""
        return context in self.__expanded_contexts

    def expanded_contexts(self):
        """Returns a list of contexts where this composite object is
        expanded."""
        return list(self.__expanded_contexts)

    def expand(self, expand=True, context="None", notify=True):
        """Expands (or collapses) the composite object in the specified
        context."""
        if expand == self.is_expanded(context):
            return
        if expand:
            self.__expanded_contexts.add(context)
        else:
            self.__expanded_contexts.discard(context)
        if notify:
            patterns.Event(
                self.expansion_changed_event_type(), self, expand
            ).send()

    @classmethod
    def expansion_changed_event_type(cls):
        """The event type used for notifying changes in the expansion
        state of a composite object."""
        return "%s.expandedContexts" % cls.__name__.lower()

    # Event types:

    @classmethod
    def modification_event_types(cls):
        return super().modification_event_types() + [
            cls.expansion_changed_event_type()
        ]
