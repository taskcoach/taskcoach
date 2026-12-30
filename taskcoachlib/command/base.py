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
from taskcoachlib.i18n import _
from .clipboard import Clipboard, copies_of, link_pasted


class BaseCommand(patterns.Command):
    def __init__(self, list=None, items=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.list = list
        self.items = [item for item in items] if items else []

    def __str__(self):
        return self.name()

    singular_name = "Do something with %s"  # Override in subclass
    plural_name = "Do something"  # Override in subclass

    def name(self):
        return (
            self.singular_name % self.name_subject(self.items[0])
            if len(self.items) == 1
            else self.plural_name
        )

    def name_subject(self, item):
        subject = item.subject()
        return subject if len(subject) < 60 else subject[:57] + "..."

    def items_are_new(self):
        return False

    def can_do(self):
        return bool(self.items)

    def do(self):
        if self.can_do():
            super().do()


class CompositeMixin:
    """Mixin class for commands that deal with composites."""

    def get_all_children(self, composites):
        all_children = []
        for composite in composites:
            all_children.extend(composite.children(recursive=True))
        return all_children

    def get_all_parents(self, composites):
        return [
            composite.parent()
            for composite in composites
            if composite.parent() is not None
        ]


class NewItemCommand(BaseCommand):
    def name(self):
        # Override to always return the singular name without a subject.
        # The subject would be something like "New task", so not very
        # interesting.
        return self.singular_name

    def items_are_new(self):
        return True

    @patterns.event_source
    def do_command(self, event=None):
        super().do_command()
        self.list.extend(
            self.items
        )  # Don't use the event to force this change to be notified first
        event.add_source(self, type="newitem", *self.items)


class NewSubItemCommand(NewItemCommand):
    def name_subject(self, subitem):
        # Override to use the subject of the parent of the new subitem
        # instead of the subject of the new subitem itself, which
        # wouldn't be very interesting because it's something like 'New
        # subitem'.
        return subitem.parent().subject()


class CopyCommand(BaseCommand):
    plural_name = _("Copy")
    singular_name = _('Copy "%s"')

    def do_command(self):
        Clipboard().put(copies_of(self.items), self.list)


class DeleteCommand(BaseCommand):
    plural_name = _("Delete")
    singular_name = _('Delete "%s"')

    def do_command(self):
        super().do_command()
        self.list.remove_items(self.items)


class CutCommandMixin:
    plural_name = _("Cut")
    singular_name = _('Cut "%s"')

    def do_command(self):
        Clipboard().put(
            self.items_to_cut(), self.source_of_items_to_cut(), cut=True
        )
        super().do_command()


class CutCommand(CutCommandMixin, DeleteCommand):
    def items_to_cut(self):
        return self.items

    def source_of_items_to_cut(self):
        return self.list


class PasteCommand(BaseCommand):
    """Command to paste items from the clipboard.

    When a destination container is provided via the constructor, items
    are pasted into that container. Otherwise, items are pasted back
    into the clipboard's source container. This allows viewers to
    specify a different destination for paste operations, such as when
    pasting between tasks in the task editor dialog.
    """

    plural_name = _("Paste")
    singular_name = _('Paste "%s"')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.__items_to_paste, self.__source_of_items_to_paste = (
            self.get_items_to_paste()
        )

    def can_do(self):
        return bool(self.__items_to_paste)

    def do_command(self):
        self.set_parent_of_pasted_items()
        self.__source_of_items_to_paste.extend(self.__items_to_paste)
        link_pasted(self.__items_to_paste)

    def set_parent_of_pasted_items(self, new_parent=None):
        for item in self.__items_to_paste:
            item.set_parent(new_parent)

    def get_items_to_paste(self):
        _items, source = Clipboard().get()
        # Use provided destination container, or fall back to
        # clipboard's source container
        target = self.list if self.list is not None else source
        return Clipboard().items_to_paste(), target


class PasteAsSubItemCommand(PasteCommand, CompositeMixin):
    plural_name = _("Paste as subitem")
    singular_name = _('Paste as subitem of "%s"')

    def set_parent_of_pasted_items(self):
        new_parent = self.items[0]
        super().set_parent_of_pasted_items(new_parent)


class DragAndDropCommand(BaseCommand, CompositeMixin):
    plural_name = _("Drag and drop")
    singular_name = _('Drag and drop "%s"')

    def __init__(self, *args, **kwargs):
        drop_targets = kwargs.pop("drop")
        self._item_to_drop_on = drop_targets[0] if drop_targets else None
        super().__init__(*args, **kwargs)

    def can_do(self):
        return self._item_to_drop_on not in (
            self.items
            + self.get_all_children(self.items)
            + self.get_all_parents(self.items)
        )

    def do_command(self):
        super().do_command()
        self.list.remove_items(self.items)
        for item in self.items:
            item.set_parent(self._item_to_drop_on)
        self.list.extend(self.items)


class OrderingDragAndDropCommand(DragAndDropCommand):
    def __init__(self, *args, **kwargs):
        self.column = kwargs.pop("column", None)
        self.is_tree_mode = kwargs.pop("is_tree", True)
        self.part = kwargs.pop("part", 0)
        self.drop_column = kwargs.pop("drop_column", -1)
        self.drop_column_name = kwargs.pop("drop_column_name", None)
        super().__init__(*args, **kwargs)

    def is_ordering(self):
        return self.column is not None and self.column.name() == "ordering"

    def get_siblings(self):
        siblings = []
        for item in self.list:
            if (
                item.parent() == self._item_to_drop_on.parent()
                and item not in self.items
            ):
                siblings.append(item)
        return siblings

    def get_ordering_siblings(self):
        if self.is_tree_mode:
            return self.get_siblings()
        # Everything, almost
        return [item for item in self.list if item not in self.items]

    def can_do(self):
        if self.is_ordering():
            return True  # Already checked when drag and droppin
        return super().can_do()

    def do_command(self):
        if self.is_ordering():
            siblings = self.get_ordering_siblings()

            orderings = [item.ordering() for item in self.items]
            min_ordering = min(orderings)
            max_ordering = max(orderings)

            insert_index = (
                siblings.index(self._item_to_drop_on) + (self.part + 1) // 2
            )

            # Simple special cases
            if insert_index == 0:
                min_ordering_of_siblings = min(
                    [item.ordering() for item in siblings]
                )
                for item in self.items:
                    item.set_ordering(
                        item.ordering()
                        - max_ordering
                        + min_ordering_of_siblings
                        - 1
                    )
            elif insert_index == len(siblings):
                max_ordering_of_siblings = max(
                    [item.ordering() for item in siblings]
                )
                for item in self.items:
                    item.set_ordering(
                        item.ordering()
                        - min_ordering
                        + max_ordering_of_siblings
                        + 1
                    )
            else:
                max_ordering_of_previous_siblings = max(
                    [
                        item.ordering()
                        for idx, item in enumerate(siblings)
                        if idx < insert_index
                    ]
                )
                min_ordering_of_next_siblings = min(
                    [
                        item.ordering()
                        for idx, item in enumerate(siblings)
                        if idx >= insert_index
                    ]
                )
                if insert_index < len(siblings) // 2:
                    for item in self.items:
                        item.set_ordering(
                            item.ordering()
                            - max_ordering
                            - 1
                            + min_ordering_of_next_siblings
                        )
                    for item in siblings[:insert_index]:
                        item.set_ordering(
                            item.ordering()
                            - max_ordering_of_previous_siblings
                            - 1
                            + min_ordering
                            - max_ordering
                            - 1
                            + min_ordering_of_next_siblings
                        )
                else:
                    for item in self.items:
                        item.set_ordering(
                            item.ordering()
                            - min_ordering
                            + 1
                            + max_ordering_of_previous_siblings
                        )
                    for item in siblings[insert_index:]:
                        item.set_ordering(
                            item.ordering()
                            - min_ordering_of_next_siblings
                            + 1
                            + max_ordering
                            - min_ordering
                            + 1
                            + max_ordering_of_previous_siblings
                        )
        else:
            super().do_command()


class EditSubjectCommand(BaseCommand):
    plural_name = _("Edit subjects")
    singular_name = _('Edit subject "%s"')

    def __init__(self, *args, **kwargs):
        self.__new_subject = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    @patterns.event_source
    def do_command(self, event=None):
        super().do_command()
        for item in self.items:
            item.set_subject(self.__new_subject, event=event)


class EditDescriptionCommand(BaseCommand):
    plural_name = _("Edit descriptions")
    singular_name = _('Edit description "%s"')

    def __init__(self, *args, **kwargs):
        self.__new_description = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    @patterns.event_source
    def do_command(self, event=None):
        super().do_command()
        for item in self.items:
            item.set_description(self.__new_description, event=event)


class EditIconCommand(BaseCommand):
    plural_name = _("Change icons")
    singular_name = _('Change icon "%s"')

    def __init__(self, *args, **kwargs):
        self.__new_icon_id = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    @patterns.event_source
    def do_command(self, event=None):
        super().do_command()
        for item in self.items:
            item.set_icon_id(self.__new_icon_id, event=event)


class EditFontCommand(BaseCommand):
    plural_name = _("Change fonts")
    singular_name = _('Change font "%s"')

    def __init__(self, *args, **kwargs):
        self.__new_font = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    @patterns.event_source
    def do_command(self, event=None):
        super().do_command()
        for item in self.items:
            item.set_font(self.__new_font, event=event)


class EditColorCommand(BaseCommand):
    def __init__(self, *args, **kwargs):
        self.__new_color = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    @staticmethod
    def set_item_color(item, color, event):
        raise NotImplementedError

    @patterns.event_source
    def do_command(self, event=None):
        super().do_command()
        for item in self.items:
            self.set_item_color(item, self.__new_color, event)


class EditForegroundColorCommand(EditColorCommand):
    plural_name = _("Change foreground colors")
    singular_name = _('Change foreground color "%s"')

    @staticmethod
    def set_item_color(item, color, event):
        item.set_foreground_color(color, event=event)


class EditBackgroundColorCommand(EditColorCommand):
    plural_name = _("Change background colors")
    singular_name = _('Change background color "%s"')

    @staticmethod
    def set_item_color(item, color, event):
        item.set_background_color(color, event=event)
