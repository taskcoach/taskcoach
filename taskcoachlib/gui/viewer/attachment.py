"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2008 Rob McMullen <rob.mcmullen@gmail.com>
Copyright (C) 2008 Thomas Sonne Olesen <tpo@sonnet.dk>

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

import os
import wx
from taskcoachlib import render, widgets
from taskcoachlib.config import settings
from taskcoachlib.domain import attachment
from taskcoachlib.i18n import _
from taskcoachlib.gui import uicommand, dialog
from taskcoachlib.gui.icons import image_list_cache
import taskcoachlib.gui.menu
from . import base, mixin


class AttachmentViewer(
    mixin.AttachmentDropTargetMixin,
    base.SortableViewerWithColumns,
    mixin.SortableViewerForAttachmentsMixin,
    mixin.SearchableViewerMixin,
    mixin.NoteColumnMixin,
    base.ListViewer,
):
    sorter_class = attachment.AttachmentSorter
    default_title = _("Attachments")
    core_object_type = "attachments"

    # Map type_ values to human-readable names
    TYPE_NAMES = {
        "file": _("File"),
        "folder": _("Folder"),
        "uri": _("Link"),
        "mail": _("Email"),
        "unknown": _("Unknown"),
    }

    def __init__(self, *args, **kwargs):
        self.attachments = kwargs.pop("attachments_to_show")
        kwargs.setdefault("settings_section", "attachmentviewer")
        super().__init__(*args, **kwargs)

    def _is_folder_uri(self, an_attachment):
        """Check if a URI attachment points to a local folder."""
        if an_attachment.type_ != "uri":
            return False
        location = an_attachment.location()
        if location.startswith("file://"):
            import urllib.request

            try:
                path = urllib.request.url2pathname(location[7:])
                return os.path.isdir(path)
            except Exception:
                return False
        return False

    def get_type_name(self, an_attachment):
        """Return human-readable type name for an attachment."""
        if self._is_folder_uri(an_attachment):
            return self.TYPE_NAMES.get("folder", _("Folder"))
        return self.TYPE_NAMES.get(an_attachment.type_, an_attachment.type_)

    def get_item_tooltip_data(self, item):
        """Return tooltip data showing type and location."""
        result = [
            (None, [self.get_type_name(item)]),
            (None, [item.location()]),
        ]
        if item.description():
            lines = [
                line.rstrip("\r") for line in item.description().split("\n")
            ]
            if lines and lines != [""]:
                result.append((None, lines))
        return result

    @staticmethod
    def render_sent_datetime(item, human_readable=True):
        return render.date_time(
            item.sent_datetime(), human_readable=human_readable
        )

    def _add_attachments(self, attachments, item, **item_dialog_kwargs):
        # Don't try to add attachments to attachments.
        super()._add_attachments(attachments, None, **item_dialog_kwargs)

    def domain_objects_to_view(self):
        return self.attachments

    def is_showing_attachments(self):
        return True

    def get_supported_paste_types(self):
        return (attachment.Attachment,)

    def create_widget(self):
        image_list = self.create_image_list()
        item_popup_menu = taskcoachlib.gui.menu.AttachmentPopupMenu(
            self.parent, self.presentation(), self
        )
        column_popup_menu = taskcoachlib.gui.menu.ColumnPopupMenu(self)
        self._popup_menus.extend([item_popup_menu, column_popup_menu])
        self._columns = self.ordered_columns(self._create_columns())
        widget = widgets.VirtualListCtrl(
            self,
            self.columns(),
            self.on_select,
            uicommand.Edit(viewer=self),
            item_popup_menu,
            column_popup_menu,
            resizeable_column=1,
            **self.widget_creation_keyword_arguments(),
        )
        # The type column, wherever the user moved it
        names = [column.name() for column in self.columns()]
        if "type" in names:
            widget.SetColumnWidth(names.index("type"), 150)
        widget.SetImageList(image_list, wx.IMAGE_LIST_SMALL)
        return widget

    def _create_columns(self):
        return [
            widgets.Column(
                "type",
                _("Type"),
                width=self.get_column_width("type"),
                image_indices_callback=self.type_image_indices,
                render_callback=self.get_type_name,
                resize_callback=self.on_resize_column,
            ),
            widgets.Column(
                "subject",
                _("Subject"),
                attachment.FileAttachment.subject_changed_event_type(),
                attachment.URIAttachment.subject_changed_event_type(),
                attachment.MailAttachment.subject_changed_event_type(),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self,
                    value="subject",
                    menu_text=_("Sub&ject"),
                    help_text=_("Sort by subject"),
                ),
                width=self.get_column_width("subject"),
                render_callback=lambda item: item.subject(),
                resize_callback=self.on_resize_column,
            ),
            widgets.Column(
                "location",
                _("Location"),
                attachment.Attachment.location_changed_event_type(),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self,
                    value="location",
                    menu_text=_("&Location"),
                    help_text=_("Sort by location"),
                ),
                width=self.get_column_width("location"),
                render_callback=lambda item: item.location(),
                resize_callback=self.on_resize_column,
            ),
            # A mail's fields (docs/EMAIL_ATTACHMENTS.md)
            widgets.Column(
                "fromName",
                _("From"),
                attachment.MailAttachment.mail_changed_event_type(),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self,
                    value="fromName",
                    menu_text=_("&From"),
                    help_text=_("Sort by sender"),
                ),
                width=self.get_column_width("fromName"),
                render_callback=lambda item: item.from_name(),
                resize_callback=self.on_resize_column,
            ),
            widgets.Column(
                "fromAddress",
                _("From address"),
                attachment.MailAttachment.mail_changed_event_type(),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self,
                    value="fromAddress",
                    menu_text=_("From &address"),
                    help_text=_("Sort by sender address"),
                ),
                width=self.get_column_width("fromAddress"),
                render_callback=lambda item: item.from_address(),
                resize_callback=self.on_resize_column,
            ),
            widgets.Column(
                "sentDateTime",
                _("Sent"),
                attachment.MailAttachment.mail_changed_event_type(),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self,
                    value="sentDateTime",
                    menu_text=_("&Sent"),
                    help_text=_("Sort by sent date"),
                ),
                width=self.get_column_width("sentDateTime"),
                render_callback=self.render_sent_datetime,
                resize_callback=self.on_resize_column,
            ),
            widgets.Column(
                "description",
                _("Description"),
                attachment.FileAttachment.description_changed_event_type(),
                attachment.URIAttachment.description_changed_event_type(),
                attachment.MailAttachment.description_changed_event_type(),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self,
                    value="description",
                    menu_text=_("&Description"),
                    help_text=_("Sort by description"),
                ),
                width=self.get_column_width("description"),
                render_callback=lambda item: item.description(),
                resize_callback=self.on_resize_column,
            ),
            widgets.Column(
                "notes",
                _("Notes"),
                attachment.FileAttachment.notes_changed_event_type(),
                attachment.URIAttachment.notes_changed_event_type(),
                attachment.MailAttachment.notes_changed_event_type(),
                width=self.get_column_width("notes"),
                alignment=wx.LIST_FORMAT_LEFT,
                image_indices_callback=self.note_image_indices,
                header_image_index=image_list_cache.get_index(
                    "nuvola_apps_knotes"
                ),
                render_callback=lambda item: "",
                resize_callback=self.on_resize_column,
            ),
            widgets.Column(
                "creationDateTime",
                _("Creation date"),
                width=self.get_column_width("creationDateTime"),
                render_callback=self.render_creation_date_time,
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self,
                    value="creationDateTime",
                    menu_text=_("&Creation date"),
                    help_text=_("Sort by creation date"),
                ),
                resize_callback=self.on_resize_column,
            ),
            widgets.Column(
                "modificationDateTime",
                _("Modification date"),
                *[
                    each.modification_datetime_changed_event_type()
                    for each in (
                        attachment.FileAttachment,
                        attachment.URIAttachment,
                        attachment.MailAttachment,
                    )
                ],
                width=self.get_column_width("modificationDateTime"),
                render_callback=self.render_modification_date_time,
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self,
                    value="modificationDateTime",
                    menu_text=_("&Modification date"),
                    help_text=_("Sort by last modification date"),
                ),
                resize_callback=self.on_resize_column,
            ),
            widgets.Column(
                "id",
                _("ID"),
                width=self.get_column_width("id"),
                render_callback=lambda item: item.id(),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self,
                    value="id",
                    menu_text=_("&ID"),
                    help_text=_("Sort by ID"),
                ),
                resize_callback=self.on_resize_column,
            ),
        ]

    def create_column_ui_commands(self):
        return [
            uicommand.ToggleAutoColumnResizing(viewer=self),
            uicommand.Separator(),
            uicommand.ViewColumn(
                menu_text=_("&Location"),
                help_text=_("Show/hide location column"),
                setting="location",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menu_text=_("&From"),
                help_text=_("Show/hide sender column"),
                setting="fromName",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menu_text=_("From &address"),
                help_text=_("Show/hide sender address column"),
                setting="fromAddress",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menu_text=_("&Sent"),
                help_text=_("Show/hide sent date column"),
                setting="sentDateTime",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menu_text=_("&Description"),
                help_text=_("Show/hide description column"),
                setting="description",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menu_text=_("&Notes"),
                help_text=_("Show/hide notes column"),
                setting="notes",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menu_text=_("&Creation date"),
                help_text=_("Show/hide creation date column"),
                setting="creationDateTime",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menu_text=_("&Modification date"),
                help_text=_("Show/hide last modification date column"),
                setting="modificationDateTime",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menu_text=_("&ID"),
                help_text=_("Show/hide ID column"),
                setting="id",
                viewer=self,
            ),
        ]

    def create_creation_toolbar_ui_commands(self):
        return (
            uicommand.AttachmentNew(
                attachments=self.presentation(),
                viewer=self,
            ),
        ) + super().create_creation_toolbar_ui_commands()

    def create_action_toolbar_ui_commands(self):
        return (
            uicommand.AttachmentOpen(
                attachments=attachment.AttachmentList(),
                viewer=self,
            ),
        ) + super().create_action_toolbar_ui_commands()

    def type_image_indices(self, an_attachment, exists=os.path.exists):
        if an_attachment.type_ == "file":
            attachment_base = settings.file.attachmentbase
            if exists(an_attachment.normalized_location(attachment_base)):
                index = image_list_cache.get_index(
                    "nuvola_mimetypes_application-x-dvi"
                )
            else:
                index = image_list_cache.get_index(
                    "taskcoach_actions_fileopen_red"
                )
        elif self._is_folder_uri(an_attachment):
            # Folder URI - use folder icon
            index = image_list_cache.get_index(
                "nuvola_mimetypes_inode-directory"
            )
        else:
            try:
                index = image_list_cache.get_index(
                    {
                        "uri": "nuvola_categories_applications-internet",
                        "mail": "nuvola_apps_email",
                    }[an_attachment.type_]
                )
            except KeyError:
                index = -1
        return {wx.TreeItemIcon_Normal: index}

    def item_editor_class(self):
        return dialog.editor.AttachmentEditor

    def new_item_command_class(self):
        raise NotImplementedError

    def new_sub_item_command_class(self):
        return None

    def delete_item_command_class(self):
        raise NotImplementedError

    def cut_item_command_class(self):
        raise NotImplementedError
