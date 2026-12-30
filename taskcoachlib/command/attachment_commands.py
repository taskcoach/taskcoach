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
from taskcoachlib.domain import attachment
from . import base


class EditAttachmentLocationCommand(base.BaseCommand):
    plural_name = _("Edit location of attachments")
    singular_name = _('Edit attachment "%s" location')

    def __init__(self, *args, **kwargs):
        self.__new_location = kwargs.pop("new_value")
        super().__init__(*args, **kwargs)

    @patterns.event_source
    def do_command(self, event=None):
        super().do_command()
        for item in self.items:
            item.set_location(self.__new_location)


class AddAttachmentCommand(base.BaseCommand):
    plural_name = _("Add attachment")
    singular_name = _('Add attachment to "%s"')

    def __init__(self, *args, **kwargs):
        self.owners = []
        self.__attachments = kwargs.get(
            "attachments",
            [attachment.FileAttachment("", subject=_("New attachment"))],
        )
        super().__init__(*args, **kwargs)
        self.owners = self.items
        self.items = self.__attachments

    @patterns.event_source
    def add_attachments(self, event=None):
        kwargs = dict(event=event)
        for owner in self.owners:
            owner.add_attachments(*self.__attachments, **kwargs)

    def do_command(self):
        super().do_command()
        self.add_attachments()


class RemoveAttachmentCommand(base.BaseCommand):
    plural_name = _("Remove attachment")
    singular_name = _('Remove attachment to "%s"')

    def __init__(self, *args, **kwargs):
        self._attachments = kwargs.pop("attachments")
        super().__init__(*args, **kwargs)

    @patterns.event_source
    def remove_attachments(self, event=None):
        kwargs = dict(event=event)
        for item in self.items:
            item.remove_attachments(*self._attachments, **kwargs)

    def do_command(self):
        super().do_command()
        self.remove_attachments()


class CutAttachmentCommand(base.CutCommandMixin, RemoveAttachmentCommand):
    def items_to_cut(self):
        return self._attachments

    def source_of_items_to_cut(self):
        class Wrapper:
            def __init__(self, items):
                self.__items = items

            def extend(self, attachments):
                for item in self.__items:
                    item.add_attachments(*attachments)

            def remove_items(self, attachments):
                for item in self.__items:
                    item.remove_attachments(*attachments)

        return Wrapper(self.items)
