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

from taskcoachlib import command, widgets
from taskcoachlib.domain import note
from taskcoachlib.gui import uicommand, dialog
from taskcoachlib.gui.icons import image_list_cache
import taskcoachlib.gui.menu
from taskcoachlib.i18n import _
from . import base
from . import mixin
from . import inplace_editor
import wx


class BaseNoteViewer(
    mixin.AttachmentDropTargetMixin,
    mixin.SearchableViewerMixin,
    mixin.SortableViewerForNotesMixin,
    mixin.AttachmentColumnMixin,
    base.CategorizableViewerMixin,
    base.WithAttachmentsViewerMixin,
    base.SortableViewerWithColumns,
    base.TreeViewer,
):
    sorter_class = note.NoteSorter
    default_title = _("Notes")
    default_bitmap = "nuvola_apps_knotes"
    core_object_type = "notes"

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("settings_section", "noteviewer")
        self.notes_to_show = kwargs.get("notes_to_show", None)
        super().__init__(*args, **kwargs)
        for event_type in (
            note.Note.subject_changed_event_type(),
            *note.Note.effective_style_event_types(),
        ):
            self.register_observer(self.on_attribute_changed, event_type)

    def domain_objects_to_view(self):
        return (
            self.task_file.notes()
            if self.notes_to_show is None
            else self.notes_to_show
        )

    def get_supported_paste_types(self):
        return (note.Note,)

    def create_widget(self):
        image_list = self.create_image_list()  # Has side-effects
        self._columns = self.ordered_columns(self._create_columns())
        item_popup_menu = taskcoachlib.gui.menu.NotePopupMenu(
            self.parent,
            self.task_file.categories(),
            self,
            notes=self.task_file.notes(),
        )
        column_popup_menu = taskcoachlib.gui.menu.ColumnPopupMenu(self)
        self._popup_menus.extend([item_popup_menu, column_popup_menu])
        widget = widgets.TreeListCtrl(
            self,
            self.columns(),
            self.on_select,
            uicommand.Edit(viewer=self),
            uicommand.NoteDragAndDrop(viewer=self, notes=self.presentation()),
            item_popup_menu,
            column_popup_menu,
            resizeable_column=0,  # The subject's place once shown
            validate_drag=self.validate_drag,
            **self.widget_creation_keyword_arguments()
        )
        widget.SetImageList(image_list)
        return widget

    def create_filter(self, notes):
        return super().create_filter(notes)

    def create_creation_toolbar_ui_commands(self):
        return (
            uicommand.NoteNew(notes=self.presentation(), viewer=self),
            uicommand.NewSubItem(viewer=self),
        ) + super().create_creation_toolbar_ui_commands()

    def create_column_ui_commands(self):
        return [
            uicommand.ToggleAutoColumnResizing(viewer=self),
            uicommand.Separator(),
            uicommand.ViewColumn(
                menu_text=_("&Manual ordering"),
                help_text=_("Show/hide the manual ordering column"),
                setting="ordering",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menu_text=_("&Description"),
                help_text=_("Show/hide description column"),
                setting="description",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menu_text=_("&Attachments"),
                help_text=_("Show/hide attachments column"),
                setting="attachments",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menu_text=_("&Categories"),
                help_text=_("Show/hide categories column"),
                setting="categories",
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

    def _create_columns(self):
        ordering_column = widgets.Column(
            "ordering",
            "",
            width=self.get_column_width("ordering"),
            resize_callback=self.on_resize_column,
            render_callback=lambda note: "",
            image_indices_callback=self.ordering_image_indices,
            sort_callback=uicommand.ViewerSortByCommand(
                viewer=self,
                value="ordering",
                menu_text=_("&Manual ordering"),
                help_text=_("Sort notes manually"),
            ),
        )
        subject_column = widgets.Column(
            "subject",
            _("Subject"),
            width=self.get_column_width("subject"),
            resize_callback=self.on_resize_column,
            render_callback=lambda note: note.subject(),
            sort_callback=uicommand.ViewerSortByCommand(
                viewer=self,
                value="subject",
                menu_text=_("&Subject"),
                help_text=_("Sort notes by subject"),
            ),
            image_indices_callback=self.subject_image_indices,
            edit_callback=self.on_edit_subject,
            edit_control=inplace_editor.SubjectCtrl,
        )
        description_column = widgets.Column(
            "description",
            _("Description"),
            note.Note.description_changed_event_type(),
            width=self.get_column_width("description"),
            resize_callback=self.on_resize_column,
            render_callback=lambda note: note.description(),
            sort_callback=uicommand.ViewerSortByCommand(
                viewer=self,
                value="description",
                menu_text=_("&Description"),
                help_text=_("Sort notes by description"),
            ),
            edit_callback=self.on_edit_description,
            edit_control=inplace_editor.DescriptionCtrl,
        )
        attachments_column = widgets.Column(
            "attachments",
            _("Attachments"),
            note.Note.attachments_changed_event_type(),
            width=self.get_column_width("attachments"),
            alignment=wx.LIST_FORMAT_LEFT,
            image_indices_callback=self.attachment_image_indices,
            header_image_index=image_list_cache.get_index(
                "nuvola_status_mail-attachment"
            ),
            render_callback=lambda note: "",
        )
        categories_column = widgets.Column(
            "categories",
            _("Categories"),
            note.Note.category_added_event_type(),
            note.Note.category_removed_event_type(),
            note.Note.category_subject_changed_event_type(),
            note.Note.expansion_changed_event_type(),
            width=self.get_column_width("categories"),
            resize_callback=self.on_resize_column,
            render_callback=self.render_categories,
            sort_callback=uicommand.ViewerSortByCommand(
                viewer=self,
                value="categories",
                menu_text=_("&Categories"),
                help_text=_("Sort notes by categories"),
            ),
        )
        creation_date_time_column = widgets.Column(
            "creationDateTime",
            _("Creation date"),
            width=self.get_column_width("creationDateTime"),
            resize_callback=self.on_resize_column,
            render_callback=self.render_creation_date_time,
            sort_callback=uicommand.ViewerSortByCommand(
                viewer=self,
                value="creationDateTime",
                menu_text=_("&Creation date"),
                help_text=_("Sort notes by creation date"),
            ),
        )
        modification_date_time_column = widgets.Column(
            "modificationDateTime",
            _("Modification date"),
            note.Note.modification_datetime_changed_event_type(),
            width=self.get_column_width("modificationDateTime"),
            resize_callback=self.on_resize_column,
            render_callback=self.render_modification_date_time,
            sort_callback=uicommand.ViewerSortByCommand(
                viewer=self,
                value="modificationDateTime",
                menu_text=_("&Modification date"),
                help_text=_("Sort notes by last modification date"),
            ),
        )
        id_column = widgets.Column(
            "id",
            _("ID"),
            width=self.get_column_width("id"),
            resize_callback=self.on_resize_column,
            render_callback=lambda note: note.id(),
            sort_callback=uicommand.ViewerSortByCommand(
                viewer=self,
                value="id",
                menu_text=_("&ID"),
                help_text=_("Sort notes by ID"),
            ),
        )
        return [
            ordering_column,
            subject_column,
            description_column,
            attachments_column,
            categories_column,
            creation_date_time_column,
            modification_date_time_column,
            id_column,
        ]

    def is_showing_notes(self):
        return True

    def status_messages(self):
        status1 = _("Notes: %d selected, %d total") % (
            len(self.curselection()),
            len(self.presentation()),
        )
        status2 = _("Status: n/a")
        return status1, status2

    def new_item_dialog(self, *args, **kwargs):
        kwargs["categories"] = (
            self.task_file.categories().filtered_categories()
        )
        return super().new_item_dialog(*args, **kwargs)

    def delete_item_command(self):
        return command.DeleteNoteCommand(
            self.presentation(),
            self.curselection(),
        )

    def item_editor_class(self):
        return dialog.editor.NoteEditor

    def new_item_command_class(self):
        return command.NewNoteCommand

    def new_sub_item_command_class(self):
        return command.NewSubNoteCommand


class NoteViewer(mixin.FilterableViewerForCategorizablesMixin, BaseNoteViewer):
    pass
