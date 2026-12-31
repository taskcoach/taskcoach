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

from taskcoachlib.tools import wxhelper
import wx
import datetime
from taskcoachlib.i18n import _
from wx.lib import sized_controls
from wx.lib.agw import hypertreelist, customtreectrl
from taskcoachlib import meta
from taskcoachlib import patterns
from taskcoachlib.config import settings


class ExportDialog(sized_controls.SizedDialog):
    """Base class for all export dialogs. Use control classes below to
    add features."""

    title = "Override in subclass"
    section = "export"

    def __init__(self, *args, **kwargs):
        self.window = args[0]
        super().__init__(
            title=self.title,
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
            *args,
            **kwargs
        )
        pane = self.GetContentsPane()
        pane.SetSizerType("vertical")
        self.components = self.create_interior(pane)
        button_sizer = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
        self.SetButtonSizer(button_sizer)
        wxhelper.get_dialog_button(button_sizer, wx.ID_OK).Bind(
            wx.EVT_BUTTON, self.on_ok
        )
        self.Fit()
        # Set starting size to 600x700 for better usability
        self.SetSize(600, 700)
        self.SetMinSize((500, 400))
        wxhelper.centre_on_parent(self)

    def create_interior(self, pane):
        raise NotImplementedError

    def options(self):
        result = dict()
        for component in self.components:
            result.update(component.options())
        return result

    def on_ok(self, event):
        event.Skip()
        for component in self.components:
            component.save_settings()


# Controls for adding behavior to the base export dialog:

ViewerPickedEvent, EVT_VIEWERPICKED = wx.lib.newevent.NewEvent()


class ColumnPicker(sized_controls.SizedPanel):
    """Control that lets the user select which columns should be used
    for exporting. Uses HyperTreeList with checkboxes for consistent
    UI."""

    def __init__(self, parent, viewer):
        super().__init__(parent)
        self.SetSizerType("vertical")
        self.SetSizerProps(expand=True, proportion=1)
        self._column_map = {}  # Maps tree item to Column object
        self.create_column_picker()
        self.populate_from_viewer(viewer)

    def create_column_picker(self):
        label = wx.StaticText(self, label=_("Columns to export:"))
        label.SetSizerProps(valign="top")

        agw_style = (
            wx.TR_DEFAULT_STYLE
            | wx.TR_HIDE_ROOT
            | wx.TR_NO_BUTTONS
            | wx.TR_FULL_ROW_HIGHLIGHT
        )

        self.tree = hypertreelist.HyperTreeList(self, agwStyle=agw_style)
        self.tree.SetSizerProps(expand=True, proportion=1)
        self.tree.AddColumn(_("Field"))

    # Indicator-only columns excluded from export per object type.
    # These columns only show icons (e.g. paperclip, note icon) and
    # render as empty strings - they have no meaningful data to export.
    EXCLUDED_EXPORT_COLUMNS = {
        "tasks": {
            "ordering",
            "notes",
            "attachments",
            "statusIcon",
            "statusIconText",
        },
        "efforts": set(),
        "categories": {"ordering", "notes", "attachments"},
        "notes": {"ordering", "attachments"},
        "attachments": {"notes"},
    }

    def populate_from_viewer(self, viewer, check_all=False):
        """Populate columns from a viewer.

        Args:
            viewer: The viewer to get columns from
            checkAll: If True, check ALL columns (for 'All' exports).
                     If False, only check currently visible columns.
        """
        self.tree.DeleteAllItems()
        self._column_map.clear()
        if viewer is None or not viewer.has_hideable_columns():
            self.tree.SetColumnWidth(0, 150)
            return
        root = self.tree.AddRoot("")
        visible_columns = viewer.visible_columns()
        object_type = getattr(viewer, "core_object_type", "")
        excluded = self.EXCLUDED_EXPORT_COLUMNS.get(object_type, set())
        headers = []
        for column in viewer.selectable_columns():
            if column.name() in excluded:
                continue
            item = self.tree.AppendItem(root, column.header(), ct_type=1)
            self._column_map[id(item)] = column
            headers.append(column.header())
            if check_all or column in visible_columns:
                self.tree.CheckItem(item, True)
        self._size_columns_from_content(headers)

    def selected_columns(self):
        columns = []
        root = self.tree.GetRootItem()
        if not root or not root.IsOk():
            return columns
        item, cookie = self.tree.GetFirstChild(root)
        while item and item.IsOk():
            if self.tree.IsItemChecked(item):
                col = self._column_map.get(id(item))
                if col:
                    columns.append(col)
            item, cookie = self.tree.GetNextChild(root, cookie)
        return columns

    def _size_columns_from_content(self, headers):
        """Calculate column width from header text using DC text
        measurement."""
        dc = wx.ScreenDC()
        dc.SetFont(self.tree.GetMainWindow().GetFont())
        checkbox_pad = 24
        col_pad = 16
        max_width = 0
        for header in headers:
            w, _ = dc.GetTextExtent(header)
            max_width = max(max_width, w)
        self.tree.SetColumnWidth(
            0, max(max_width + checkbox_pad + col_pad, 150)
        )

    def options(self):
        return dict(columns=self.selected_columns())

    def save_settings(self):
        pass  # No settings to save


class SeparateDateAndTimeColumnsCheckBox(wx.CheckBox):
    """Control that lets the user decide whether dates and times should
    be separated or kept together."""

    def __init__(self, parent, section, setting):
        super().__init__(
            parent, label=_("Put task dates and times in separate columns")
        )
        self.section = section
        self.setting = setting
        self.initialize_check_box()

    def initialize_check_box(self):
        self.SetValue(settings.get(self.section, self.setting))

    def options(self):
        return dict(separate_date_and_time_columns=self.GetValue())

    def save_settings(self):
        settings.set(self.section, self.setting, self.GetValue())


class SeparateCSSCheckBox(sized_controls.SizedPanel):
    """Control to let the user write CSS style information to a
    separate file instead of including it into the HTML file."""

    def __init__(self, parent, section, setting):
        super().__init__(parent)
        self.SetSizerProps(expand=True)
        self.section = section
        self.setting = setting
        self.create_check_box()
        self.create_help_information()

    def create_check_box(self):
        self.separate_css_check_box = wx.CheckBox(
            self,
            label=_("Write style information to a separate CSS file"),
        )
        self.separate_css_check_box.SetValue(
            settings.get(self.section, self.setting)
        )

    def create_help_information(self):
        self._help_text = (
            _(
                "If a CSS file exists for the exported file, %(name)s "
                "will not overwrite it. This allows you to change the "
                "style information without losing your changes on the "
                "next export."
            )
            % meta.meta_dict
        )
        self.info_text = wx.StaticText(self, label=self._help_text)
        self.info_text.SetSizerProps(expand=True)
        self.info_text.Wrap(380)
        self.Bind(wx.EVT_SIZE, self.on_size)

    def on_size(self, event):
        event.Skip()
        if hasattr(self, "info_text") and hasattr(self, "_help_text"):
            width = self.GetClientSize().GetWidth()
            if width > 50:
                self.info_text.SetLabel(self._help_text)
                self.info_text.Wrap(width - 10)
                self.Layout()

    def options(self):
        return dict(separate_css=self.separate_css_check_box.GetValue())

    def save_settings(self):
        settings.set(
            self.section, self.setting, self.separate_css_check_box.GetValue()
        )


# Export dialogs for different file types:


class ExportAsCSVDialog(ExportDialog):
    """Non-modal CSV export dialog with enhanced viewer picker."""

    title = _("Export as CSV")

    def __init__(self, *args, **kwargs):
        self._export_callback = kwargs.pop("export_callback", None)
        super().__init__(*args, **kwargs)
        self.Bind(wx.EVT_CLOSE, self.on_close)
        cancel_btn = self.FindWindowById(wx.ID_CANCEL)
        if cancel_btn:
            cancel_btn.Bind(wx.EVT_BUTTON, self.on_cancel)

    def create_interior(self, pane):
        from taskcoachlib.gui.viewer import (
            TaskViewer,
            EffortViewer,
            CategoryViewer,
            NoteViewer,
            AttachmentViewer,
        )

        self._hidden_viewers = {}
        self._hidden_panel = None

        self.viewer_picker = EnhancedViewerPicker(
            pane,
            self.window,
            supported_types=[
                TaskViewer,
                EffortViewer,
                CategoryViewer,
                NoteViewer,
                AttachmentViewer,
            ],
        )
        self.viewer_picker.Bind(EVT_VIEWERPICKED, self.on_viewer_changed)

        self.column_picker = ColumnPicker(pane, None)
        self.separate_date_and_time_columns_check_box = (
            SeparateDateAndTimeColumnsCheckBox(
                pane,
                self.section,
                "csv_separatedateandtimecolumns",
            )
        )
        self._update_column_picker_state()

        return (
            self.viewer_picker,
            self.column_picker,
            self.separate_date_and_time_columns_check_box,
        )

    def _get_viewer_for_columns(self, viewer_class):
        """Get a viewer for column definitions. Fallback chain:
        1. Find an existing open viewer matching core_object_type
        2. Use cached hidden viewer
        3. Create a new hidden viewer instance
        """
        object_type = viewer_class.core_object_type

        # 1. Search open viewers by core_object_type
        for v in self.window.viewer:
            if (
                getattr(v, "core_object_type", None) == object_type
                and v.has_hideable_columns()
            ):
                return v

        # 2. Check cached hidden viewers
        if viewer_class in self._hidden_viewers:
            return self._hidden_viewers[viewer_class]

        # 3. Create a hidden viewer
        if self._hidden_panel is None:
            self._hidden_panel = wx.Panel(self)
            self._hidden_panel.Hide()
        kwargs = {}
        if object_type == "attachments":
            from taskcoachlib.domain.attachment import AttachmentList

            kwargs["attachments_to_show"] = AttachmentList()
        hidden_viewer = viewer_class(
            self._hidden_panel, self.window.task_file, **kwargs
        )
        hidden_viewer.Hide()
        self._hidden_viewers[viewer_class] = hidden_viewer
        return hidden_viewer

    def _destroy_hidden_viewers(self):
        """Clean up any hidden viewers created for column
        definitions."""
        for viewer in self._hidden_viewers.values():
            try:
                viewer.detach()
            except Exception:
                pass
            try:
                viewer.Destroy()
            except Exception:
                pass
        self._hidden_viewers.clear()
        if self._hidden_panel is not None:
            try:
                self._hidden_panel.Destroy()
            except Exception:
                pass
            self._hidden_panel = None

    def _update_column_picker_state(self):
        """Update column picker and options based on viewer
        selection."""
        selected = self.viewer_picker.selected_viewer()
        viewer_class = self.viewer_picker.selected_viewer_class()

        if self.viewer_picker.is_all_selected():
            viewer = None
            if viewer_class:
                viewer = self._get_viewer_for_columns(viewer_class)
            self.column_picker.populate_from_viewer(viewer, check_all=True)
        else:
            self.column_picker.populate_from_viewer(selected, check_all=False)

        # Separate date/time only relevant for tasks and efforts
        has_datetime = (
            viewer_class is not None
            and viewer_class.core_object_type in ("tasks", "efforts")
        )
        self.separate_date_and_time_columns_check_box.Enable(has_datetime)

    def on_viewer_changed(self, event):
        event.Skip()
        self._update_column_picker_state()

    def on_ok(self, event):
        for component in self.components:
            component.save_settings()

        if self._export_callback:
            export_options = self.options()
            selected_viewer = export_options.pop("selected_viewer")
            export_options["selection_only"] = (
                not self.viewer_picker.is_all_selected()
            )

            date_str = datetime.date.today().strftime("%Y%m%d")
            export_options["default_filename"] = "%s-%s" % (
                self.viewer_picker.selected_type_name(),
                date_str,
            )
            self._export_callback(selected_viewer, **export_options)

        self._destroy_hidden_viewers()
        self.Destroy()

    def on_cancel(self, event):
        self._destroy_hidden_viewers()
        self.Destroy()

    def on_close(self, event):
        self._destroy_hidden_viewers()
        self.Destroy()


class EnhancedViewerPicker(sized_controls.SizedPanel):
    """Enhanced viewer picker with 'All' options and dynamic selection
    counts.

    Each export format declares what object types it supports via
    supportedTypes. The picker builds entries from this list, then
    searches open viewers to match.
    """

    def __init__(self, parent, main_window, supported_types):
        """Initialize the enhanced viewer picker.

        Args:
            parent: Parent window
            main_window: Main application window (for accessing viewers
                and task_file)
            supportedTypes: List of viewer classes declaring what object
                          types this export format supports.
                          Example: [TaskViewer, EffortViewer]
                          Labels derived from cls.default_title.
                          Markers derived from cls.core_object_type.
        """
        super().__init__(parent)
        self.main_window = main_window
        self._supported_types = supported_types
        self.SetSizerType("horizontal")
        # Maps display string to viewer or allMarker string
        self._viewer_map = {}
        self.create_picker()
        self.populate_picker()
        self._subscribe_to_selection_changes()
        top_level = self.GetTopLevelParent()
        if top_level:
            top_level.Bind(wx.EVT_ACTIVATE, self._on_dialog_activate)

    def create_picker(self):
        label = wx.StaticText(self, label=_("Export items from:"))
        label.SetSizerProps(valign="center")
        self.viewer_combo_box = wx.Choice(self)
        self.viewer_combo_box.Bind(wx.EVT_CHOICE, self.on_viewer_changed)

    def _find_open_viewers(self):
        """Find open viewers matching each supported type using
        core_object_type."""
        viewers = list(self.main_window.viewer)
        grouped = {}
        for viewer_class in self._supported_types:
            object_type = viewer_class.core_object_type
            grouped[object_type] = [
                v
                for v in viewers
                if getattr(v, "core_object_type", None) == object_type
                and v.has_hideable_columns()
            ]
        return grouped

    def _get_selection_count(self, viewer):
        """Get selection count for a viewer."""
        try:
            return len(viewer.curselection())
        except (RuntimeError, AttributeError):
            return 0

    def _build_entries(self, grouped_viewers):
        """Build dropdown entries from supported types and open
        viewers."""
        entries = []

        # Section 1: "All" entries - one per supported type, sorted by
        # label
        all_entries = []
        for viewer_class in self._supported_types:
            label = _("%s (All)") % viewer_class.default_title
            marker = "ALL_" + viewer_class.core_object_type.upper()
            all_entries.append((label, marker))
        all_entries.sort(key=lambda x: x[0])
        entries.extend(all_entries)

        # Section 2: Open viewers matching supported types
        viewer_entries = []
        for viewer_class in self._supported_types:
            object_type = viewer_class.core_object_type
            for viewer in grouped_viewers.get(object_type, []):
                count = self._get_selection_count(viewer)
                title = viewer.title()
                display_text = _("%s (%d selected)") % (title, count)
                viewer_entries.append((title, -count, display_text, viewer))

        if viewer_entries:
            entries.append(("---", None))
            viewer_entries.sort(key=lambda x: (x[0], x[1]))
            for title, neg_count, display_text, viewer in viewer_entries:
                entries.append((display_text, viewer))

        return entries

    def populate_picker(self):
        """Populate the dropdown. Default selection is the first 'All'
        entry."""
        self.viewer_combo_box.Clear()
        self._viewer_map.clear()

        grouped_viewers = self._find_open_viewers()
        entries = self._build_entries(grouped_viewers)

        for display_text, viewer_or_marker in entries:
            if display_text == "---":
                self.viewer_combo_box.Append("─" * 20)
            else:
                self.viewer_combo_box.Append(display_text)
                self._viewer_map[display_text] = viewer_or_marker

        if self.viewer_combo_box.GetCount() > 0:
            self.viewer_combo_box.SetSelection(0)

    def _subscribe_to_selection_changes(self):
        """Subscribe to selection change events from all viewers."""
        from taskcoachlib.gui.viewer.container import ViewerContainer

        patterns.Publisher().register_observer(
            self._on_viewer_status_changed,
            event_type=ViewerContainer.status_event_type(),
        )

    def _on_dialog_activate(self, event):
        """Rebuild dropdown when the export dialog gains focus."""
        event.Skip()
        if event.GetActive():
            self._on_viewer_status_changed()

    def _on_viewer_status_changed(self, event=None):
        """Handle viewer status changes (including selection
        changes)."""
        current_selection = self.viewer_combo_box.GetStringSelection()
        current_viewer = self._viewer_map.get(current_selection)

        grouped_viewers = self._find_open_viewers()
        entries = self._build_entries(grouped_viewers)

        self.viewer_combo_box.Clear()
        self._viewer_map.clear()

        new_selection_index = 0
        for display_text, viewer_or_marker in entries:
            if display_text == "---":
                self.viewer_combo_box.Append("─" * 20)
            else:
                self.viewer_combo_box.Append(display_text)
                self._viewer_map[display_text] = viewer_or_marker
                if viewer_or_marker == current_viewer:
                    new_selection_index = self.viewer_combo_box.GetCount() - 1

        if self.viewer_combo_box.GetCount() > 0:
            self.viewer_combo_box.SetSelection(new_selection_index)

    def selected_viewer(self):
        """Return the selected viewer instance or ALL_* marker
        string."""
        display_text = self.viewer_combo_box.GetStringSelection()
        return self._viewer_map.get(display_text)

    def is_all_selected(self):
        """Return True if an 'All' option is selected."""
        selected = self.selected_viewer()
        return isinstance(selected, str)

    def selected_viewer_class(self):
        """Return the viewer class for the current selection."""
        selected = self.selected_viewer()
        for viewer_class in self._supported_types:
            marker = "ALL_" + viewer_class.core_object_type.upper()
            if selected == marker:
                return viewer_class
            if (
                hasattr(selected, "core_object_type")
                and selected.core_object_type == viewer_class.core_object_type
            ):
                return viewer_class
        return None

    def selected_type_name(self):
        """Return the type name for the current selection (for
        filenames)."""
        viewer_class = self.selected_viewer_class()
        if viewer_class:
            return viewer_class.default_title
        return "Export"

    def options(self):
        return dict(selected_viewer=self.selected_viewer())

    def on_viewer_changed(self, event):
        event.Skip()
        # Skip separator selections
        selection = self.viewer_combo_box.GetStringSelection()
        if selection.startswith("─"):
            idx = self.viewer_combo_box.GetSelection()
            if idx + 1 < self.viewer_combo_box.GetCount():
                self.viewer_combo_box.SetSelection(idx + 1)
            elif idx > 0:
                self.viewer_combo_box.SetSelection(idx - 1)
        wx.PostEvent(self, ViewerPickedEvent(viewer=self.selected_viewer()))

    def save_settings(self):
        pass

    def Destroy(self):
        patterns.Publisher().remove_observer(self._on_viewer_status_changed)
        return super().Destroy()


class ICalendarFieldPicker(sized_controls.SizedPanel):
    """Control for selecting which fields to export in iCalendar format.
    Uses HyperTreeList with checkboxes."""

    # Field definitions: (field_key, taskcoach_label, icalendar_field,
    # required, formatting)
    TASK_FIELDS = [
        ("uid", _("ID"), "UID", True, _("Internal identifier")),
        (
            "dtstamp",
            _("(auto-generated)"),
            "DTSTAMP",
            True,
            _("Current UTC timestamp"),
        ),
        ("summary", _("Subject"), "SUMMARY", False, _("Text, quoted")),
        (
            "description",
            _("Description"),
            "DESCRIPTION",
            False,
            _("Text, quoted"),
        ),
        (
            "dtstart",
            _("Planned start date"),
            "DTSTART",
            False,
            _("UTC datetime"),
        ),
        ("due", _("Due date"), "DUE", False, _("UTC datetime")),
        (
            "completed",
            _("Completion date"),
            "COMPLETED",
            False,
            _("UTC datetime"),
        ),
        (
            "categories",
            _("Categories"),
            "CATEGORIES",
            False,
            _("Comma-separated, recursive"),
        ),
        (
            "status",
            _("Status"),
            "STATUS",
            False,
            _("NEEDS-ACTION / IN-PROCESS / COMPLETED"),
        ),
        (
            "priority",
            _("Priority"),
            "PRIORITY",
            False,
            _("Number, capped at 3"),
        ),
        (
            "percent",
            _("Percent complete"),
            "PERCENT-COMPLETE",
            False,
            _("Integer 0-100"),
        ),
        ("created", _("Creation date"), "CREATED", False, _("UTC datetime")),
        (
            "lastmod",
            _("Modification date"),
            "LAST-MODIFIED",
            False,
            _("UTC datetime"),
        ),
    ]

    EFFORT_FIELDS = [
        ("uid", _("ID"), "UID", True, _("Internal identifier")),
        (
            "dtstamp",
            _("(auto-generated)"),
            "DTSTAMP",
            True,
            _("Current UTC timestamp"),
        ),
        ("summary", _("Subject"), "SUMMARY", False, _("Task subject, quoted")),
        (
            "description",
            _("Description"),
            "DESCRIPTION",
            False,
            _("Task description, quoted"),
        ),
        ("dtstart", _("Start"), "DTSTART", False, _("UTC datetime")),
        ("dtend", _("End"), "DTEND", False, _("UTC datetime")),
    ]

    def __init__(self, parent, for_tasks=True):
        super().__init__(parent)
        self.SetSizerType("vertical")
        self.SetSizerProps(expand=True, proportion=1)
        self._for_tasks = for_tasks
        self._checked_fields = set()
        self._item_map = {}  # Maps field_key to tree item
        self.create_field_picker()
        self.populate_fields()

    def create_field_picker(self):
        label = wx.StaticText(self, label=_("Fields to export:"))
        label.SetSizerProps(valign="top")

        agw_style = (
            wx.TR_DEFAULT_STYLE
            | wx.TR_HIDE_ROOT
            | wx.TR_NO_BUTTONS
            | wx.TR_FULL_ROW_HIGHLIGHT
            | customtreectrl.TR_AUTO_CHECK_CHILD
        )

        # Use default border style to match system theme
        self.tree = hypertreelist.HyperTreeList(self, agwStyle=agw_style)
        self.tree.SetSizerProps(expand=True, proportion=1)

        # Add columns - widths will be auto-sized after population
        self.tree.AddColumn(_("Source Field"))
        self.tree.AddColumn(_("Output Field"))
        self.tree.AddColumn(_("Formatting"))

        self.tree.Bind(
            customtreectrl.EVT_TREE_ITEM_CHECKED, self.on_item_checked
        )

    def populate_fields(self):
        """Populate the field list based on whether we're exporting
        tasks or efforts."""
        self.tree.DeleteAllItems()
        self._item_map.clear()
        self._checked_fields.clear()

        root = self.tree.AddRoot("")
        fields = self.TASK_FIELDS if self._for_tasks else self.EFFORT_FIELDS

        for (
            field_key,
            tc_label,
            ical_field,
            required,
            formatting,
        ) in fields:
            item = self.tree.AppendItem(root, tc_label, ct_type=1)
            self.tree.SetItemText(item, ical_field, 1)
            self.tree.SetItemText(item, formatting, 2)
            self._item_map[field_key] = item

            # Check all items by default
            self.tree.CheckItem(item, True)
            self._checked_fields.add(field_key)

            # Disable required fields (greyed out but checked)
            if required:
                self.tree.EnableItem(item, False)

        # Size columns from text content (no deferred sizing needed)
        self._size_columns_from_content()

    def _size_columns_from_content(self):
        """Calculate column widths from field text using DC text
        measurement."""
        fields = self.TASK_FIELDS if self._for_tasks else self.EFFORT_FIELDS
        dc = wx.ScreenDC()
        dc.SetFont(self.tree.GetMainWindow().GetFont())
        num_cols = self.tree.GetColumnCount()
        max_widths = [0] * num_cols
        # Column 0 needs extra padding for checkbox (approx 24px)
        checkbox_pad = 24
        col_pad = 16  # General padding per column
        for field in fields:
            # tc_label, ical_field, formatting
            texts = [field[1], field[2], field[4]]
            for col in range(num_cols):
                w, _ = dc.GetTextExtent(texts[col])
                max_widths[col] = max(max_widths[col], w)
        for col in range(num_cols):
            width = (
                max_widths[col] + col_pad + (checkbox_pad if col == 0 else 0)
            )
            self.tree.SetColumnWidth(col, max(width, 100))

    def set_for_tasks(self, for_tasks):
        """Switch between task and effort field lists."""
        if self._for_tasks != for_tasks:
            self._for_tasks = for_tasks
            self.populate_fields()

    def on_item_checked(self, event):
        """Handle checkbox changes."""
        item = event.GetItem()
        # Find the field key for this item
        for field_key, tree_item in self._item_map.items():
            if tree_item == item:
                if self.tree.IsItemChecked(item):
                    self._checked_fields.add(field_key)
                else:
                    self._checked_fields.discard(field_key)
                break
        event.Skip()

    def selected_fields(self):
        """Return set of selected field keys."""
        return self._checked_fields.copy()

    def options(self):
        return dict(selected_fields=self.selected_fields())

    def save_settings(self):
        pass


class ExportAsICalendarDialog(ExportDialog):
    """Non-modal export dialog for iCalendar format.

    This dialog is non-modal to allow users to change selections in the
    main window while the export dialog is open."""

    title = _("Export as iCalendar")

    def __init__(self, *args, **kwargs):
        self._export_callback = kwargs.pop("export_callback", None)
        # Use non-modal style (no DIALOG_MODAL)
        super().__init__(*args, **kwargs)
        # Bind cancel button and close event
        self.Bind(wx.EVT_CLOSE, self.on_close)
        cancel_btn = self.FindWindowById(wx.ID_CANCEL)
        if cancel_btn:
            cancel_btn.Bind(wx.EVT_BUTTON, self.on_cancel)

    def create_interior(self, pane):
        from taskcoachlib.gui.viewer import TaskViewer, EffortViewer

        self.viewer_picker = EnhancedViewerPicker(
            pane, self.window, supported_types=[TaskViewer, EffortViewer]
        )
        self.viewer_picker.Bind(EVT_VIEWERPICKED, self.on_viewer_changed)

        # Determine initial field type based on active viewer
        for_tasks = self.viewer_picker.selected_viewer_class() is TaskViewer
        self.field_picker = ICalendarFieldPicker(pane, for_tasks=for_tasks)

        return self.viewer_picker, self.field_picker

    def on_ok(self, event):
        """Handle OK button - perform export and close dialog."""
        for component in self.components:
            component.save_settings()

        if self._export_callback:
            export_options = self.options()
            selected_viewer = export_options.pop("selected_viewer")
            export_options["selection_only"] = (
                not self.viewer_picker.is_all_selected()
            )

            date_str = datetime.date.today().strftime("%Y%m%d")
            export_options["default_filename"] = "%s-%s" % (
                self.viewer_picker.selected_type_name(),
                date_str,
            )
            self._export_callback(selected_viewer, **export_options)

        self.Destroy()

    def on_cancel(self, event):
        self.Destroy()

    def on_close(self, event):
        self.Destroy()

    def on_viewer_changed(self, event):
        event.Skip()
        from taskcoachlib.gui.viewer import TaskViewer

        for_tasks = self.viewer_picker.selected_viewer_class() is TaskViewer
        self.field_picker.set_for_tasks(for_tasks)


class ExportAsHTMLDialog(ExportDialog):
    """Non-modal HTML export dialog with enhanced viewer picker."""

    title = _("Export as HTML")

    def __init__(self, *args, **kwargs):
        self._export_callback = kwargs.pop("export_callback", None)
        super().__init__(*args, **kwargs)
        self.Bind(wx.EVT_CLOSE, self.on_close)
        cancel_btn = self.FindWindowById(wx.ID_CANCEL)
        if cancel_btn:
            cancel_btn.Bind(wx.EVT_BUTTON, self.on_cancel)

    def create_interior(self, pane):
        from taskcoachlib.gui.viewer import (
            TaskViewer,
            EffortViewer,
            CategoryViewer,
            NoteViewer,
            AttachmentViewer,
        )

        self._hidden_viewers = {}
        self._hidden_panel = None

        self.viewer_picker = EnhancedViewerPicker(
            pane,
            self.window,
            supported_types=[
                TaskViewer,
                EffortViewer,
                CategoryViewer,
                NoteViewer,
                AttachmentViewer,
            ],
        )
        self.viewer_picker.Bind(EVT_VIEWERPICKED, self.on_viewer_changed)

        self.column_picker = ColumnPicker(pane, None)
        separate_css_chooser = SeparateCSSCheckBox(
            pane, self.section, "html_separatecss"
        )
        self._update_column_picker_state()

        return (
            self.viewer_picker,
            self.column_picker,
            separate_css_chooser,
        )

    def _get_viewer_for_columns(self, viewer_class):
        """Get a viewer for column definitions. Fallback chain:
        1. Find an existing open viewer matching core_object_type
        2. Use cached hidden viewer
        3. Create a new hidden viewer instance
        """
        object_type = viewer_class.core_object_type

        for v in self.window.viewer:
            if (
                getattr(v, "core_object_type", None) == object_type
                and v.has_hideable_columns()
            ):
                return v

        if viewer_class in self._hidden_viewers:
            return self._hidden_viewers[viewer_class]

        if self._hidden_panel is None:
            self._hidden_panel = wx.Panel(self)
            self._hidden_panel.Hide()
        kwargs = {}
        if object_type == "attachments":
            from taskcoachlib.domain.attachment import AttachmentList

            kwargs["attachments_to_show"] = AttachmentList()
        hidden_viewer = viewer_class(
            self._hidden_panel, self.window.task_file, **kwargs
        )
        hidden_viewer.Hide()
        self._hidden_viewers[viewer_class] = hidden_viewer
        return hidden_viewer

    def _destroy_hidden_viewers(self):
        """Clean up any hidden viewers created for column
        definitions."""
        for viewer in self._hidden_viewers.values():
            try:
                viewer.detach()
            except Exception:
                pass
            try:
                viewer.Destroy()
            except Exception:
                pass
        self._hidden_viewers.clear()
        if self._hidden_panel is not None:
            try:
                self._hidden_panel.Destroy()
            except Exception:
                pass
            self._hidden_panel = None

    def _update_column_picker_state(self):
        """Update column picker based on viewer selection."""
        selected = self.viewer_picker.selected_viewer()
        viewer_class = self.viewer_picker.selected_viewer_class()

        if self.viewer_picker.is_all_selected():
            viewer = None
            if viewer_class:
                viewer = self._get_viewer_for_columns(viewer_class)
            self.column_picker.populate_from_viewer(viewer, check_all=True)
        else:
            self.column_picker.populate_from_viewer(selected, check_all=False)

    def on_viewer_changed(self, event):
        event.Skip()
        self._update_column_picker_state()

    def on_ok(self, event):
        for component in self.components:
            component.save_settings()

        if self._export_callback:
            export_options = self.options()
            selected_viewer = export_options.pop("selected_viewer")
            export_options["selection_only"] = (
                not self.viewer_picker.is_all_selected()
            )

            date_str = datetime.date.today().strftime("%Y%m%d")
            export_options["default_filename"] = "%s-%s" % (
                self.viewer_picker.selected_type_name(),
                date_str,
            )
            self._export_callback(selected_viewer, **export_options)

        self._destroy_hidden_viewers()
        self.Destroy()

    def on_cancel(self, event):
        self._destroy_hidden_viewers()
        self.Destroy()

    def on_close(self, event):
        self._destroy_hidden_viewers()
        self.Destroy()
