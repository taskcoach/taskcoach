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

from taskcoachlib import command
from taskcoachlib.config import settings
from taskcoachlib.domain import base, task, category, attachment
from taskcoachlib.gui import uicommand
from taskcoachlib.gui.icons import image_list_cache
from taskcoachlib.i18n import _
import wx
from taskcoachlib import patterns


class SearchableViewerMixin:
    """A viewer that is searchable. This is a mixin class."""

    def is_searchable(self):
        return True

    def create_filter(self, presentation):
        presentation = super().create_filter(presentation)
        return base.SearchFilter(presentation, **self.search_options())

    def search_options(self):
        (
            search_string,
            match_case,
            include_sub_items,
            search_description,
            regular_expression,
        ) = self.get_search_filter()
        return dict(
            search_string=search_string,
            match_case=match_case,
            include_sub_items=include_sub_items,
            search_description=search_description,
            regular_expression=regular_expression,
            tree_mode=self.is_tree_viewer(),
        )

    def set_search_filter(
        self,
        search_string,
        match_case=False,
        include_sub_items=False,
        search_description=False,
        regular_expression=False,
    ):
        options = self.options
        options.searchfilterstring = search_string
        options.searchfiltermatchcase = match_case
        options.searchfilterincludesubitems = include_sub_items
        options.searchdescription = search_description
        options.regularexpression = regular_expression
        self.presentation().set_search_filter(
            search_string,
            match_case=match_case,
            include_sub_items=include_sub_items,
            search_description=search_description,
            regular_expression=regular_expression,
        )

    def get_search_filter(self):
        options = self.options
        return (
            options.searchfilterstring,
            options.searchfiltermatchcase,
            options.searchfilterincludesubitems,
            options.searchdescription,
            options.regularexpression,
        )

    def create_toolbar_ui_commands(self):
        """UI commands to put on the toolbar of this viewer."""
        search_command = uicommand.Search(viewer=self)
        return super().create_toolbar_ui_commands() + (
            uicommand.Spacer(),
            search_command,
        )


class FilterableViewerMixin:
    """A viewer that is filterable. This is a mixin class."""

    def __init__(self, *args, **kwargs):
        self.__filter_ui_commands = None
        super().__init__(*args, **kwargs)

    def is_filterable(self):
        return True

    def get_filter_ui_commands(self):
        if not self.__filter_ui_commands:
            self.__filter_ui_commands = self.create_filter_ui_commands()
        # Recreate the category filter commands every time because the
        # category filter menu depends on what categories there are
        return (
            self.__filter_ui_commands[:2]
            + self.create_category_filter_commands()
            + self.__filter_ui_commands[2:]
        )

    def create_filter_ui_commands(self):
        return [
            uicommand.ResetFilter(viewer=self),
            uicommand.CategoryViewerFilterChoice(),
            uicommand.Separator(),
        ]

    def create_toolbar_ui_commands(self):
        if not self.is_filterable():
            return super().create_toolbar_ui_commands()
        clear_ui_command = uicommand.ResetFilter(viewer=self)
        return super().create_toolbar_ui_commands() + (clear_ui_command,)

    def reset_filter(self):
        self.task_file.categories().reset_all_filtered_categories()

    def has_filter(self):
        return self.task_file.categories().has_category_filters

    def create_category_filter_commands(self):
        categories = self.task_file.categories()
        commands = [uicommand.ResetCategoryFilter(categories=categories)]
        if categories:
            commands.append(uicommand.Separator())
            commands.extend(
                self.create_toggle_category_filter_commands(
                    categories.root_items()
                )
            )
        return [uicommand.SubMenu(_("&Categories"), *commands)]

    def create_toggle_category_filter_commands(self, categories):
        categories = list(categories)
        categories.sort(key=lambda category: category.subject())
        commands = [
            uicommand.ToggleCategoryFilter(category=each_category)
            for each_category in categories
        ]
        categories_with_children = [
            each_category
            for each_category in categories
            if each_category.children()
        ]
        if categories_with_children:
            commands.append(uicommand.Separator())
            for each_category in categories_with_children:
                commands.append(
                    uicommand.SubMenu(
                        _("%s (subcategories)") % each_category.subject(),
                        *self.create_toggle_category_filter_commands(
                            each_category.children()
                        ),
                    )
                )
        return commands


class FilterableViewerForCategorizablesMixin(FilterableViewerMixin):
    def create_filter(self, items):
        items = super().create_filter(items)
        if not self.is_filterable():
            return items
        return category.filter.CategoryFilter(
            items,
            categories=self.task_file.categories(),
            tree_mode=self.is_tree_viewer(),
        )


class FilterableViewerForTasksMixin(FilterableViewerForCategorizablesMixin):
    def create_filter(self, task_list):
        task_list = super().create_filter(task_list)
        return task.filter.ViewFilter(
            task_list,
            tree_mode=self.is_tree_viewer(),
            **self.view_filter_options(),
        )

    def view_filter_options(self):
        return dict(
            hide_composite_tasks=self.is_hiding_composite_tasks(),
            statuses_to_hide=self.hidden_task_statuses(),
        )

    def hide_task_status(self, status, hide=True):
        self.__set_boolean_setting("hide%stasks" % status, hide)
        self.presentation().hide_task_status(status, hide)

    def show_only_task_status(self, status):
        for task_status in task.Task.possible_statuses():
            self.hide_task_status(task_status, hide=status != task_status)

    def is_hiding_task_status(self, status):
        return self.__get_boolean_setting("hide%stasks" % status)

    def hidden_task_statuses(self):
        return [
            status
            for status in task.Task.possible_statuses()
            if self.is_hiding_task_status(status)
        ]

    def hide_composite_tasks(self, hide=True):
        self.__set_boolean_setting("hidecompositetasks", hide)
        self.presentation().hide_composite_tasks(hide)

    def is_hiding_composite_tasks(self):
        return self.__get_boolean_setting("hidecompositetasks")

    def reset_filter(self):
        super().reset_filter()
        for status in task.Task.possible_statuses():
            self.hide_task_status(status, False)
        if not self.is_tree_viewer():
            # Only reset this filter when in list mode, since it only
            # applies to list mode
            self.hide_composite_tasks(False)

    def has_filter(self):
        return super().has_filter() or self.presentation().has_filter()

    def create_filter_ui_commands(self):
        return (
            super().create_filter_ui_commands()
            + [
                uicommand.ViewerHideTasks(task_status, viewer=self)
                for task_status in task.Task.possible_statuses()
            ]
            + [uicommand.ViewerHideCompositeTasks(viewer=self)]
        )

    def __get_boolean_setting(self, setting):
        return getattr(self.options, setting)

    def __set_boolean_setting(self, setting, boolean_value):
        setattr(self.options, setting, boolean_value)


class SortableViewerMixin:
    """A viewer that is sortable. This is a mixin class."""

    def __init__(self, *args, **kwargs):
        self._sort_ui_commands = []
        super().__init__(*args, **kwargs)

    def is_sortable(self):
        return True

    def register_presentation_observers(self):
        super().register_presentation_observers()
        self.remove_observer(self.on_sort_order_changed)
        self.register_observer(
            self.on_sort_order_changed,
            event_type=self.presentation().sort_event_type(),
            event_source=self.presentation(),
        )

    def detach(self):
        super().detach()
        self.remove_observer(self.on_sort_order_changed)

    def on_sort_order_changed(self, event):
        if self.presentation() in event.sources():
            self.refresh_order()
            self.send_viewer_status_event()

    def create_sorter(self, presentation):
        return self.sorter_class(presentation, **self.sorter_options())

    def sorter_options(self):
        return dict(
            sort_by=self.sort_key(),
            sort_case_sensitive=self.is_sort_case_sensitive(),
        )

    def sort_by(self, sort_key):
        self.presentation().sort_by(sort_key)
        self.options.sortby = self.presentation().sort_keys()

    def is_sorted_by(self, sort_key):
        sort_keys = self.presentation().sort_keys()
        return sort_keys and (
            sort_keys[0] == sort_key or sort_keys[0] == "-" + sort_key
        )

    def sort_key(self):
        return self.options.sortby

    def is_sort_order_ascending(self):
        sort_keys = self.presentation().sort_keys()
        return sort_keys and not sort_keys[0].startswith("-")

    def set_sort_order_ascending(self, ascending=True):
        self.presentation().sort_ascending(ascending)
        self.options.sortby = self.presentation().sort_keys()

    def is_sort_case_sensitive(self):
        return self.options.sortcasesensitive

    def set_sort_case_sensitive(self, sort_case_sensitive=True):
        self.options.sortcasesensitive = sort_case_sensitive
        self.presentation().sort_case_sensitive(sort_case_sensitive)

    def get_sort_ui_commands(self):
        if not self._sort_ui_commands:
            self.create_sort_ui_commands()
        return self._sort_ui_commands

    def create_sort_ui_commands(self):
        """(Re)Create the UICommands for sorting. These UICommands are
        put in the View->Sort menu and are used when the user clicks a
        column header."""
        self._sort_ui_commands = self.create_sort_order_ui_commands()
        sort_by_commands = self.create_sort_by_ui_commands()
        if sort_by_commands:
            self._sort_ui_commands.append(uicommand.Separator())
            self._sort_ui_commands.extend(sort_by_commands)

    def create_sort_order_ui_commands(self):
        """Create the UICommands for changing sort order, like
        ascending/ descending, and match case."""
        return [
            uicommand.ViewerSortOrderCommand(viewer=self),
            uicommand.ViewerSortCaseSensitive(viewer=self),
        ]

    def create_sort_by_ui_commands(self):
        """Create the UICommands for changing what the items are sorted
        by, i.e. the columns."""
        return [
            uicommand.ViewerSortByCommand(
                viewer=self,
                value="subject",
                menu_text=_("Sub&ject"),
                help_text=self.sort_by_subject_help_text,
            ),
            uicommand.ViewerSortByCommand(
                viewer=self,
                value="description",
                menu_text=_("&Description"),
                help_text=self.sort_by_description_help_text,
            ),
            uicommand.ViewerSortByCommand(
                viewer=self,
                value="creationDateTime",
                menu_text=_("&Creation date"),
                help_text=self.sort_by_creation_date_time_help_text,
            ),
            uicommand.ViewerSortByCommand(
                viewer=self,
                value="modificationDateTime",
                menu_text=_("&Modification date"),
                help_text=self.sort_by_modification_date_time_help_text,
            ),
        ]


class SortableViewerForEffortMixin(SortableViewerMixin):
    def create_sort_order_ui_commands(self):
        """Create the UICommands for changing sort order. The only
        option for efforts is ascending/descending at the moment."""
        return [uicommand.ViewerSortOrderCommand(viewer=self)]

    def create_sort_by_ui_commands(self):
        """Create the UICommands for changing what the items are sorted
        by, i.e. the columns. Currently, effort is always sorted by
        period."""
        return []

    def sort_key(self):
        """Efforts are always sorted by period at the moment."""
        return ["-period"]


class ManualOrderingMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def create_sort_by_ui_commands(self):
        return [
            uicommand.ViewerSortByCommand(
                viewer=self,
                value="ordering",
                menu_text=_("&Manual ordering"),
                help_text=self.sort_by_ordering_help_text,
            )
        ] + super().create_sort_by_ui_commands()

    def ordering_image_indices(self, item):
        index = image_list_cache.get_index("taskcoach_actions_sort")
        return {wx.TreeItemIcon_Normal: index, wx.TreeItemIcon_Expanded: index}


class SortableViewerForCategoriesMixin(
    ManualOrderingMixin, SortableViewerMixin
):
    sort_by_subject_help_text = _("Sort categories by subject")
    sort_by_description_help_text = _("Sort categories by description")
    sort_by_creation_date_time_help_text = _(
        "Sort categories by creation date"
    )
    sort_by_modification_date_time_help_text = _(
        "Sort categories by last modification date"
    )
    sort_by_ordering_help_text = _("Sort categories manually")


class SortableViewerForCategorizablesMixin(SortableViewerMixin):
    """Mixin class to create ui_commands for sorting categorizables."""

    def create_sort_by_ui_commands(self):
        commands = super().create_sort_by_ui_commands()
        commands.append(
            uicommand.ViewerSortByCommand(
                viewer=self,
                value="categories",
                menu_text=_("&Category"),
                help_text=self.sort_by_category_help_text,
            )
        )
        return commands


class SortableViewerForAttachmentsMixin(SortableViewerForCategorizablesMixin):
    sort_by_subject_help_text = _("Sort attachments by subject")
    sort_by_description_help_text = _("Sort attachments by description")
    sort_by_category_help_text = _("Sort attachments by category")
    sort_by_creation_date_time_help_text = _(
        "Sort attachments by creation date"
    )
    sort_by_modification_date_time_help_text = _(
        "Sort attachments by last modification date"
    )


class SortableViewerForNotesMixin(
    ManualOrderingMixin, SortableViewerForCategorizablesMixin
):
    sort_by_subject_help_text = _("Sort notes by subject")
    sort_by_description_help_text = _("Sort notes by description")
    sort_by_category_help_text = _("Sort notes by category")
    sort_by_creation_date_time_help_text = _("Sort notes by creation date")
    sort_by_modification_date_time_help_text = _(
        "Sort notes by last modification date"
    )
    sort_by_ordering_help_text = _("Sort notes manually")


class SortableViewerForTasksMixin(
    ManualOrderingMixin, SortableViewerForCategorizablesMixin
):
    sorter_class = task.sorter.Sorter
    sort_by_subject_help_text = _("Sort tasks by subject")
    sort_by_description_help_text = _("Sort tasks by description")
    sort_by_category_help_text = _("Sort tasks by category")
    sort_by_creation_date_time_help_text = _("Sort tasks by creation date")
    sort_by_modification_date_time_help_text = _(
        "Sort tasks by last modification date"
    )
    sort_by_ordering_help_text = _("Sort tasks manually")

    def __init__(self, *args, **kwargs):
        self.__sort_key_unchanged_count = 0
        super().__init__(*args, **kwargs)

    def sort_by(self, sort_key):
        # If the user clicks the same column for the third time, toggle
        # the SortyByTaskStatusFirst setting:
        if self.is_sorted_by(sort_key):
            self.__sort_key_unchanged_count += 1
        else:
            self.__sort_key_unchanged_count = 0
        if self.__sort_key_unchanged_count > 1:
            self.set_sort_by_task_status_first(
                not self.is_sort_by_task_status_first()
            )
            self.__sort_key_unchanged_count = 0
        super().sort_by(sort_key)

    def is_sort_by_task_status_first(self):
        return self.options.sortbystatusfirst

    def set_sort_by_task_status_first(self, sort_by_status_first):
        self.options.sortbystatusfirst = sort_by_status_first
        self.presentation().sort_by_task_status_first(sort_by_status_first)

    def sorter_options(self):
        options = super().sorter_options()
        options.update(
            tree_mode=self.is_tree_viewer(),
            sort_by_task_status_first=self.is_sort_by_task_status_first(),
        )
        return options

    def create_sort_order_ui_commands(self):
        commands = super().create_sort_order_ui_commands()
        commands.append(uicommand.ViewerSortByTaskStatusFirst(viewer=self))
        return commands

    def create_sort_by_ui_commands(self):
        commands = super().create_sort_by_ui_commands()
        for menu_text, help_text, value in [
            (
                _("&Planned start date"),
                _("Sort tasks by planned start date"),
                "plannedStartDateTime",
            ),
            (_("&Due date"), _("Sort tasks by due date"), "dueDateTime"),
            (
                _("&Completion date"),
                _("Sort tasks by completion date"),
                "completionDateTime",
            ),
            (
                _("&Prerequisites"),
                _("Sort tasks by prerequisite tasks"),
                "prerequisites",
            ),
            (
                _("&Dependents"),
                _("Sort tasks by dependent tasks"),
                "dependencies",
            ),
            (_("&Time left"), _("Sort tasks by time left"), "timeLeft"),
            (
                _("&Percentage complete"),
                _("Sort tasks by percentage complete"),
                "percentageComplete",
            ),
            (_("&Recurrence"), _("Sort tasks by recurrence"), "recurrence"),
            (_("&Budget"), _("Sort tasks by budget"), "budget"),
            (_("&Time spent"), _("Sort tasks by time spent"), "timeSpent"),
            (_("Budget &left"), _("Sort tasks by budget left"), "budgetLeft"),
            (_("&Priority"), _("Sort tasks by priority"), "priority"),
            (_("&Hourly fee"), _("Sort tasks by hourly fee"), "hourlyFee"),
            (_("&Fixed fee"), _("Sort tasks by fixed fee"), "fixedFee"),
            (_("&Revenue"), _("Sort tasks by revenue"), "revenue"),
            (
                _("&Reminder"),
                _("Sort tasks by reminder date and time"),
                "reminder",
            ),
        ]:
            commands.append(
                uicommand.ViewerSortByCommand(
                    viewer=self,
                    value=value,
                    menu_text=menu_text,
                    help_text=help_text,
                )
            )
        return commands


class AttachmentDropTargetMixin:
    """Mixin class for viewers that are drop targets for attachments."""

    def widget_creation_keyword_arguments(self):
        kwargs = super().widget_creation_keyword_arguments()
        kwargs["on_drop_url"] = self.on_drop_url
        kwargs["on_drop_files"] = self.on_drop_files
        kwargs["on_drop_mail"] = self.on_drop_mail
        return kwargs

    def _add_attachments(self, attachments, item, **item_dialog_kwargs):
        """Add attachments. If item refers to an existing domain object,
        add the attachments to that object. If item is None, use the
        new_item_dialog to create a new domain object and add the
        attachments to that new object."""
        if item is None:
            item_dialog_kwargs["subject"] = attachments[0].subject()
            if settings.view.defaultplannedstartdatetime.startswith("preset"):
                item_dialog_kwargs["planned_start_date_time"] = (
                    task.Task.suggested_planned_start_date_time()
                )
            if settings.view.defaultduedatetime.startswith("preset"):
                item_dialog_kwargs["due_date_time"] = (
                    task.Task.suggested_due_date_time()
                )
            if settings.view.defaultactualstartdatetime.startswith("preset"):
                item_dialog_kwargs["actual_start_date_time"] = (
                    task.Task.suggested_actual_start_date_time()
                )
            if settings.view.defaultreminderdatetime.startswith("preset"):
                item_dialog_kwargs["reminder"] = (
                    task.Task.suggested_reminder_date_time()
                )
            new_item_dialog = self.new_item_dialog(
                icon_id="nuvola_actions_document-new",
                attachments=attachments,
                **item_dialog_kwargs,
            )
            new_item_dialog.Show()
            # Later, so the dialog has the focus once the drop completes
            patterns.later.soon(new_item_dialog, new_item_dialog.Raise)
            patterns.later.soon(new_item_dialog, new_item_dialog.SetFocus)
        else:
            add_attachment = command.AddAttachmentCommand(
                self.presentation(), [item], attachments=attachments
            )
            add_attachment.do()
            # Open the item's editor on attachments tab, then open
            # attachment editor
            self._open_item_editor_on_attachments_tab(item, attachments)

    def _open_item_editor_on_attachments_tab(self, item, new_attachments=None):
        """Open the item's editor on the attachments tab.

        If an editor for this item is already open, bring it to front
        and switch to the attachments tab. Otherwise, create a new
        editor. If new_attachments is provided, also open the
        AttachmentEditor for them.
        """
        from taskcoachlib.gui.dialog import editor
        from taskcoachlib.domain import note

        # Determine editor class based on item type
        if isinstance(item, task.Task):
            editor_class = editor.TaskEditor
            container = self.task_file.tasks()
        elif isinstance(item, category.Category):
            editor_class = editor.CategoryEditor
            container = self.task_file.categories()
        elif isinstance(item, note.Note):
            editor_class = editor.NoteEditor
            container = self.task_file.notes()
        else:
            return

        # Search for an existing open editor for this item
        existing_editor = None
        for window in wx.GetTopLevelWindows():
            if isinstance(window, editor_class):
                # Check if this editor is editing our item
                if hasattr(window, "_items") and item in window._items:
                    existing_editor = window
                    break

        if existing_editor:
            # Bring to front and switch to attachments tab
            existing_editor.Raise()
            existing_editor.SetFocus()
            if hasattr(existing_editor, "_interior"):
                existing_editor._interior.set_focus("attachments")
            item_editor = existing_editor
        else:
            # Create a new editor with column_name="attachments"
            item_editor = editor_class(
                wx.GetTopLevelParent(self),
                [item],
                container,
                self.task_file,
                icon_id="nuvola_actions_edit",
                column_name="attachments",
            )
            item_editor.Show()
            patterns.later.soon(item_editor, item_editor.Raise)
            patterns.later.soon(item_editor, item_editor.SetFocus)

        # Also open the AttachmentEditor for the new attachments
        if new_attachments:
            # Later, once the item editor is shown
            def open_attachment_editor():
                # Wrap attachments in AttachmentList container for
                # Editor (item.attachments() returns a plain list)
                attachment_container = attachment.AttachmentList(
                    item.attachments()
                )
                attachment_editor = editor.AttachmentEditor(
                    item_editor,  # Parent to the item editor
                    new_attachments,
                    attachment_container,
                    self.task_file,
                    icon_id="nuvola_actions_edit",
                    # Open on Description tab, not Notes
                    column_name="subject",
                )
                attachment_editor.Show()
                attachment_editor.Raise()
                attachment_editor.SetFocus()

            patterns.later.soon(item_editor, open_attachment_editor)

    def on_drop_url(self, item, url, **kwargs):
        """This method is called by the widget when a URL is dropped on
        an item."""
        attachments = [attachment.URIAttachment(url)]
        self._add_attachments(attachments, item, **kwargs)

    def on_drop_files(self, item, filenames, **kwargs):
        """This method is called by the widget when one or more files
        are dropped on an item."""
        import os
        import pathlib

        attachment_base = settings.file.attachmentbase
        attachments = []
        for filename in filenames:
            if os.path.isdir(filename):
                # Folders become URI attachments that open in the file
                # manager. "file://" + pathname2url() gave Windows
                # "file://///C:/...", a network path
                folder_url = pathlib.Path(filename).as_uri()
                attachments.append(attachment.URIAttachment(folder_url))
            else:
                # Regular files become file attachments
                if attachment_base:
                    filename = attachment.get_relative_path(
                        filename, attachment_base
                    )
                attachments.append(attachment.FileAttachment(filename))
        self._add_attachments(attachments, item, **kwargs)

    def on_drop_mail(self, item, mails, **kwargs):
        """Called by the widget when mails are dropped on an item, with
        each mail's fields (mailer.mail_fields())."""
        self._add_attachments(
            [attachment.MailAttachment(**mail) for mail in mails],
            item,
            **kwargs,
        )


class NoteColumnMixin:
    def note_image_indices(self, item):
        index = (
            image_list_cache.get_index("nuvola_apps_knotes")
            if item.notes()
            else -1
        )
        return {wx.TreeItemIcon_Normal: index}


class AttachmentColumnMixin:
    def attachment_image_indices(self, item):
        index = (
            image_list_cache.get_index("nuvola_status_mail-attachment")
            if item.attachments()
            else -1
        )
        return {wx.TreeItemIcon_Normal: index}
