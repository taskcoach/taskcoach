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

import wx
from taskcoachlib import command, widgets
from taskcoachlib.config import settings
from taskcoachlib.domain import category
from taskcoachlib.i18n import _
from taskcoachlib.gui import uicommand, dialog
from taskcoachlib.gui.icons import image_list_cache
import taskcoachlib.gui.menu
from . import base
from . import mixin
from . import inplace_editor


class BaseCategoryViewer(
    mixin.AttachmentDropTargetMixin,
    mixin.FilterableViewerMixin,
    mixin.SortableViewerForCategoriesMixin,
    mixin.SearchableViewerMixin,
    base.WithAttachmentsViewerMixin,
    mixin.NoteColumnMixin,
    mixin.AttachmentColumnMixin,
    base.SortableViewerWithColumns,
    base.TreeViewer,
):
    sorter_class = category.CategorySorter
    default_title = _("Categories")
    default_bitmap = "nuvola_places_folder-downloads"
    core_object_type = "categories"

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("settings_section", "categoryviewer")
        super().__init__(*args, **kwargs)
        for event_type in [
            category.Category.subject_changed_event_type(),
            category.Category.exclusive_subcategories_changed_event_type(),
            category.Category.filter_changed_event_type(),
            *category.Category.effective_style_event_types(),
        ]:
            self.register_observer(self.on_attribute_changed, event_type)

    def domain_objects_to_view(self):
        return self.task_file.categories()

    def get_supported_paste_types(self):
        return (category.Category,)

    def create_widget(self):
        image_list = self.create_image_list()  # Has side-effects
        self._columns = self.ordered_columns(self._create_columns())
        item_popup_menu = self.create_category_popup_menu()
        column_popup_menu = taskcoachlib.gui.menu.ColumnPopupMenu(self)
        self._popup_menus.extend([item_popup_menu, column_popup_menu])
        widget = widgets.CheckTreeCtrl(
            self,
            self._columns,
            self.on_select,
            self.on_check,
            uicommand.Edit(viewer=self),
            uicommand.CategoryDragAndDrop(
                viewer=self, categories=self.presentation()
            ),
            item_popup_menu,
            column_popup_menu,
            resizeable_column=0,  # The subject's place once shown
            validate_drag=self.validate_drag,
            **self.widget_creation_keyword_arguments()
        )
        widget.SetImageList(image_list)
        return widget

    def create_category_popup_menu(self, local_only=False):
        return taskcoachlib.gui.menu.CategoryPopupMenu(
            self.parent, self.task_file, self, local_only
        )

    def _create_columns(self):
        kwargs = dict(resize_callback=self.on_resize_column)
        columns = [
            widgets.Column(
                "ordering",
                "",
                category.Category.ordering_changed_event_type(),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self, value="ordering"
                ),
                image_indices_callback=self.ordering_image_indices,
                render_callback=lambda category: "",
                width=self.get_column_width("ordering"),
            ),
            widgets.Column(
                "subject",
                _("Subject"),
                category.Category.subject_changed_event_type(),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self, value="subject"
                ),
                image_indices_callback=self.subject_image_indices,
                width=self.get_column_width("subject"),
                edit_callback=self.on_edit_subject,
                edit_control=inplace_editor.SubjectCtrl,
                **kwargs
            ),
            widgets.Column(
                "description",
                _("Description"),
                category.Category.description_changed_event_type(),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self, value="description"
                ),
                render_callback=lambda category: category.description(),
                width=self.get_column_width("description"),
                edit_callback=self.on_edit_description,
                edit_control=inplace_editor.DescriptionCtrl,
                **kwargs
            ),
            widgets.Column(
                "attachments",
                _("Attachments"),
                category.Category.attachments_changed_event_type(),
                width=self.get_column_width("attachments"),
                alignment=wx.LIST_FORMAT_LEFT,
                image_indices_callback=self.attachment_image_indices,
                header_image_index=image_list_cache.get_index(
                    "nuvola_status_mail-attachment"
                ),
                render_callback=lambda category: "",
                **kwargs
            ),
        ]
        columns.append(
            widgets.Column(
                "notes",
                _("Notes"),
                category.Category.notes_changed_event_type(),
                width=self.get_column_width("notes"),
                alignment=wx.LIST_FORMAT_LEFT,
                image_indices_callback=self.note_image_indices,
                header_image_index=image_list_cache.get_index(
                    "nuvola_apps_knotes"
                ),
                render_callback=lambda category: "",
                **kwargs
            )
        )
        columns.append(
            widgets.Column(
                "creationDateTime",
                _("Creation date"),
                width=self.get_column_width("creationDateTime"),
                render_callback=self.render_creation_date_time,
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self, value="creationDateTime"
                ),
                **kwargs
            )
        )
        columns.append(
            widgets.Column(
                "modificationDateTime",
                _("Modification date"),
                category.Category.modification_datetime_changed_event_type(),
                width=self.get_column_width("modificationDateTime"),
                render_callback=self.render_modification_date_time,
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self, value="modificationDateTime"
                ),
                **kwargs
            )
        )
        columns.append(
            widgets.Column(
                "id",
                _("ID"),
                width=self.get_column_width("id"),
                render_callback=lambda category: category.id(),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self, value="id"
                ),
                **kwargs
            )
        )
        return columns

    def create_creation_toolbar_ui_commands(self):
        return (
            uicommand.CategoryNew(categories=self.presentation()),
            uicommand.NewSubItem(viewer=self),
        )

    def check_all_categories(self):
        """Set all categories to filtered (checked) state."""
        for cat in self.presentation():
            cat.set_filtered(True)
        self.refresh()

    def uncheck_all_categories(self):
        """Set all categories to unfiltered (unchecked) state."""
        for cat in self.presentation():
            cat.set_filtered(False)
        self.refresh()

    def create_column_ui_commands(self):
        commands = [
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
        ]
        commands.append(
            uicommand.ViewColumn(
                menu_text=_("&Notes"),
                help_text=_("Show/hide notes column"),
                setting="notes",
                viewer=self,
            )
        )
        commands.append(
            uicommand.ViewColumn(
                menu_text=_("&Creation date"),
                help_text=_("Show/hide creation date column"),
                setting="creationDateTime",
                viewer=self,
            )
        )
        commands.append(
            uicommand.ViewColumn(
                menu_text=_("&Modification date"),
                help_text=_("Show/hide last modification date column"),
                setting="modificationDateTime",
                viewer=self,
            )
        )
        commands.append(
            uicommand.ViewColumn(
                menu_text=_("&ID"),
                help_text=_("Show/hide ID column"),
                setting="id",
                viewer=self,
            )
        )
        return commands

    def on_attribute_changed(self, event):
        if (
            category.Category.exclusive_subcategories_changed_event_type()
            in event.types()
        ):
            # We need to refresh the children of the changed item as
            # well because they have to use radio buttons instead of
            # checkboxes, or vice versa:
            items = event.sources()
            for item in items.copy():
                items |= set(item.children())
            self.widget.RefreshItems(*items)
        else:
            super().on_attribute_changed(event)

    def on_check(self, event, final):
        category_to_filter = self.widget.GetItemPyData(event.GetItem())
        category_to_filter.set_filtered(event.GetItem().IsChecked())
        # Notify status observers like the status bar
        self.send_viewer_status_event()

    def get_is_item_checked(self, item):
        if isinstance(item, category.Category):
            return item.is_filtered()
        return False

    def get_item_parent_has_exclusive_children(self, item):
        parent = item.parent()
        return parent and parent.has_exclusive_subcategories()

    def is_showing_categories(self):
        return True

    def status_messages(self):
        status1 = _("Categories: %d selected, %d total") % (
            len(self.curselection()),
            len(self.presentation()),
        )
        filtered_categories = self.presentation().filtered_categories()
        status2 = _("Status: %d filtered") % len(filtered_categories)
        return status1, status2

    def item_editor_class(self):
        return dialog.editor.CategoryEditor

    def new_item_command_class(self):
        return command.NewCategoryCommand

    def new_sub_item_command_class(self):
        return command.NewSubCategoryCommand

    def delete_item_command_class(self):
        return command.DeleteCategoryCommand


class CategoryViewer(BaseCategoryViewer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.filter_ui_command.set_choice(settings.view.categoryfiltermatchall)

    def create_mode_toolbar_ui_commands(self):
        self.filter_ui_command = uicommand.CategoryViewerFilterChoice()
        return super().create_mode_toolbar_ui_commands() + (
            self.filter_ui_command,
        )
