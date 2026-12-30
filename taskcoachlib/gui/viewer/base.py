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

import contextlib
import wx
from taskcoachlib import patterns, widgets, command, render
from taskcoachlib.config import settings
from taskcoachlib.i18n import _
from taskcoachlib.gui import uicommand, toolbar
from taskcoachlib.gui.icons import image_list_cache
from wx.lib.agw import hypertreelist
from taskcoachlib.meta.debug import log_step
from taskcoachlib.widgets import balloontip
from . import mixin


class ViewerMeta(type(wx.Panel), patterns.NumberedInstances):
    pass


class Viewer(wx.Panel, patterns.Observer, metaclass=ViewerMeta):
    """A Viewer shows domain objects (e.g. tasks or efforts) by means of
    a widget (e.g. a ListCtrl or a TreeListCtrl)."""

    default_title = "Subclass responsibility"
    default_bitmap = "Subclass responsibility"
    core_object_type = None

    def __init__(self, parent, task_file, *args, **kwargs):
        patterns.Observer.__init__(self)
        super().__init__(parent, -1)
        self.parent = parent
        self.task_file = task_file
        self.__settings_section = kwargs.pop("settings_section")
        self.__freeze_count = 0
        self.__in_pass = False
        # Items changed during a bulk operation or a scheduler pass
        self.__pending_refresh_items = set()
        # The how maniest of this viewer type are we? Used for settings
        self.__instance_number = kwargs.pop("instance_number")
        self.__use_separate_settings_section = kwargs.pop(
            "use_separate_settings_section", True
        )
        # Flag so that we don't notify observers while we're selecting
        # all items
        self.__selecting_all_items = False
        # Flag set once the viewer is detached, so that selection events
        # fired by the widget while it is being destroyed (e.g. hidden
        # viewers in the export dialog) are ignored before touching any
        # dead wx object.
        self.__detached = False
        # Popup menus we have to destroy before closing the viewer to
        # prevent memory leakage:
        self._popup_menus = []
        # What are we presenting:
        self.__presentation = self.create_sorter(
            self.create_filter(self.domain_objects_to_view())
        )
        # The widget used to present the presentation:
        self.widget = self.create_widget()
        self.widget.SetBackgroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW)
        )
        self.toolbar = toolbar.ToolBar(self, (toolbar.TOOLBAR_ICON_SIZE,) * 2)
        self.init_layout()
        self.register_presentation_observers()
        # Re-center when auto-scroll is turned back on
        self.register_observer(
            self.on_auto_scroll_changed,
            event_type="view.autoscrollselection",
        )
        # Times are drawn as decimal hours or not: redraw on a change
        self.register_observer(
            self.__on_decimal_time_changed, event_type="feature.decimal_time"
        )
        self.refresh()

        for event_type, handler in (
            ("taskfile.aboutToRead", self.on_begin_io),
            ("taskfile.aboutToClear", self.on_begin_io),
            ("taskfile.justRead", self.on_end_io),
            ("taskfile.justCleared", self.on_end_io),
        ):
            self.register_observer(
                handler, event_type=event_type, event_source=self.task_file
            )
        # Frozen during a command's bulk changes, refreshed once after
        self.register_observer(
            self.on_begin_bulk_operation,
            event_type="command.aboutToBulkModify",
        )
        self.register_observer(
            self.on_end_bulk_operation, event_type="command.justBulkModified"
        )
        # Also refreshed once after a scheduler pass, which can change
        # every row (a file merged, the theme changed)
        self.register_observer(
            self.on_begin_pass, event_type="scheduler.aboutToPass"
        )
        self.register_observer(self.on_end_pass, event_type="scheduler.pass")

        patterns.later.soon(self, self.__display_balloon)

    def is_closing(self):
        """Whether the viewer is detached or its window is going."""
        return self.__detached or not self or self.IsBeingDeleted()

    def __display_balloon(self):
        # Run later: the viewer may be closing by then
        if self.is_closing():
            return
        # AuiFloatingFrame is instantiated from framemanager, we can't
        # derive it from BalloonTipManager
        if self.toolbar.IsShownOnScreen() and hasattr(
            wx.GetTopLevelParent(self), "add_balloon_tip"
        ):
            wx.GetTopLevelParent(self).add_balloon_tip(
                "customizabletoolbars",
                self.toolbar,
                title=_("Toolbars are customizable"),
                get_rect=lambda: self.toolbar.GetToolRect(
                    self.toolbar.get_tool_id_by_command(
                        "EditToolBarPerspective"
                    )
                ),
                message=_(
                    "Click on the gear icon on the right to add buttons and "
                    "rearrange them."
                ),
            )

    def on_begin_io(self, event):
        self.__freeze_count += 1
        self.__presentation.freeze()

    def on_end_io(self, event):
        self.__freeze_count -= 1
        self.__presentation.thaw()
        if self.__freeze_count == 0:
            # Every row redrawn, those changed meanwhile too (the first
            # pass runs as the file is read)
            self.__pending_refresh_items = set()
            self.refresh()

    def on_begin_bulk_operation(self, event=None):
        """Freeze viewer and presentation to batch updates during bulk
        operations."""
        self.__freeze_count += 1
        self.__presentation.freeze()

    def on_end_bulk_operation(self, event=None):
        """Thaw viewer and presentation after bulk operation, refresh
        only changed items."""
        self.__freeze_count -= 1
        self.__presentation.thaw()
        self.__refresh_pending_items()

    def on_begin_pass(self, event):
        self.__in_pass = True

    def on_end_pass(self, event):
        self.__in_pass = False
        self.__refresh_pending_items()

    def __refresh_pending_items(self):
        if self.__freeze_count or self.__in_pass:
            return
        items, self.__pending_refresh_items = (
            self.__pending_refresh_items,
            set(),
        )
        if items:
            self.refresh_changed_items(items)

    def activate(self):
        pass

    def _bind_activation_events(self, window):
        """A click anywhere in the viewer, with either button, makes its
        pane the active one. Text controls handle their own focus."""
        if isinstance(window, (wx.TextCtrl, wx.SearchCtrl, wx.ComboBox)):
            return
        if window is self.widget:
            self.__bind_widget_clicks(window)
            return
        for event_type in (wx.EVT_LEFT_DOWN, wx.EVT_RIGHT_DOWN):
            window.Bind(event_type, self._on_viewer_click)
        for child in window.GetChildren():
            self._bind_activation_events(child)

    def __bind_widget_clicks(self, window):
        # A list takes the focus on a click, which activates its pane;
        # the calendars, timeline and square map take none
        for event_type in (wx.EVT_LEFT_DOWN, wx.EVT_RIGHT_DOWN):
            window.Bind(event_type, self.__on_widget_click)
        for child in window.GetChildren():
            if not child.IsTopLevel():
                self.__bind_widget_clicks(child)

    def _on_viewer_click(self, event):
        """Handle clicks on the viewer to activate its pane."""
        wx.PostEvent(self, wx.ChildFocusEvent(self))
        self.SetFocus()  # Clear focus from other controls (e.g., search box)
        event.Skip()

    def __on_widget_click(self, event):
        event.Skip()
        focus = wx.Window.FindFocus()
        while focus is not None and focus is not self:
            focus = focus.GetParent()
        if focus is None:
            # Activating the pane gives the viewer the focus
            wx.PostEvent(self, wx.ChildFocusEvent(self))

    def domain_objects_to_view(self):
        """Return the domain objects that this viewer should display.
        For global viewers this will be part of the task file,
        e.g. self.task_file.tasks(), for local viewers this will be a
        list of objects passed to the viewer constructor."""
        raise NotImplementedError

    def register_presentation_observers(self):
        self.remove_observer(self.on_presentation_changed)
        self.register_observer(
            self.on_presentation_changed,
            event_type=self.presentation().add_item_event_type(),
            event_source=self.presentation(),
        )
        self.register_observer(
            self.on_presentation_changed,
            event_type=self.presentation().remove_item_event_type(),
            event_source=self.presentation(),
        )
        self.register_observer(self.on_new_item, event_type="newitem")

    def detach(self):
        """Should be called by viewer.container before closing the
        viewer"""
        self.__detached = True
        balloontip.close_tips_of(self)
        observers = [self, self.presentation()]
        observable = self.presentation()
        while True:
            try:
                observable = observable.observable()
            except AttributeError:
                break
            else:
                observers.append(observable)
        for observer in observers:
            if hasattr(observer, "remove_instance"):
                observer.remove_instance()

        for popup_menu in self._popup_menus:
            try:
                popup_menu.clear_menu()
                popup_menu.Destroy()
            except RuntimeError:
                log_step(
                    "detach: popup menu already dead %x" % id(popup_menu),
                    prefix="DEAD-OBJ",
                    exc=True,
                )

        for handler in (
            self.on_begin_io,
            self.on_end_io,
            self.on_begin_bulk_operation,
            self.on_end_bulk_operation,
            self.on_begin_pass,
            self.on_end_pass,
        ):
            self.remove_observer(handler)

        self.presentation().detach()
        self.toolbar.detach()

    def viewer_status_event_type(self):
        return "viewer%s.status" % id(self)

    def selection_changed_event_type(self):
        return "viewer%s.selection" % id(self)

    def view_settings_changed_event_type(self):
        return "viewer%s.view_settings" % id(self)

    @property
    def has_selection(self):
        w = self.widget
        if hasattr(w, "has_selection"):
            return w.has_selection
        return bool(w.curselection())

    @property
    def has_single_selection(self):
        w = self.widget
        if hasattr(w, "has_single_selection"):
            return w.has_single_selection
        return len(w.curselection()) == 1

    @property
    def is_task(self):
        return self.core_object_type == "tasks"

    @property
    def is_note(self):
        return self.core_object_type == "notes"

    @property
    def is_category(self):
        return self.core_object_type == "categories"

    @property
    def is_effort(self):
        return self.core_object_type == "efforts"

    @property
    def is_attachment(self):
        return self.core_object_type == "attachments"

    @property
    def has_filter(self):
        """Whether any filter is active. Overridden by filterable viewer
        mixins."""
        return False

    def send_viewer_status_event(self):
        patterns.Event(self.viewer_status_event_type(), self).send()

    def status_messages(self):
        return "", ""

    def title(self):
        return self.options.title or self.default_title

    def set_title(self, title):
        title_to_save_in_settings = (
            "" if title == self.default_title else title
        )
        self.options.title = title_to_save_in_settings
        self.parent.set_pane_title(self, title)
        self.parent.manager.Update()

    def init_layout(self):
        self._sizer = wx.BoxSizer(wx.VERTICAL)
        self._sizer.Add(self.toolbar, flag=wx.EXPAND)
        self._sizer.Add(self.widget, proportion=1, flag=wx.EXPAND)
        self.SetSizer(
            self._sizer
        )  # Changed from SetSizerAndFit to prevent locking MinSize
        # Prevent GetEffectiveMinSize() from returning child's BestSize
        self.SetMinSize((100, 50))
        self._bind_activation_events(self)

    def create_widget(self, *args):
        raise NotImplementedError

    def create_image_list(self):
        return image_list_cache.image_list

    def get_widget(self):
        return self.widget

    def SetFocus(self, *args, **kwargs):
        try:
            self.widget.SetFocus(*args, **kwargs)
        except RuntimeError as e:
            log_step(
                "SetFocus on dead widget %s: %s"
                % (self.__class__.__name__, e),
                prefix="DEAD-OBJ",
                exc=True,
            )

    def create_sorter(self, collection):
        """This method can be overridden to decorate the presentation
        with a sorter."""
        return collection

    def create_filter(self, collection):
        """This method can be overridden to decorate the presentation
        with a filter."""
        return collection

    def on_attribute_changed(self, event):
        if self.__freeze_count or self.__in_pass:
            # Refreshed once, after the bulk operation or the pass
            self.__pending_refresh_items.update(event.sources())
        else:
            self.refresh_changed_items(event.sources())

    def refresh_changed_items(self, items):
        """Refresh the rows of the changed items. A viewer whose rows
        show other items' values refreshes those rows instead."""
        self.refresh_items(*items)

    def on_new_item(self, event):
        self.select(
            [item for item in event.values() if item in self.presentation()]
        )

    def on_presentation_changed(self, event):
        """Whenever our presentation is changed (items added, items
        removed) the viewer refreshes itself."""

        def items_removed():
            return event.type() == self.presentation().remove_item_event_type()

        # BEFORE refresh - capture selection info while widget has old
        # state
        selection_info = None
        if items_removed():
            selection_info = self._capture_selection_info()

        self.refresh()

        # AFTER refresh - select next if selection became empty
        if (
            items_removed()
            and hasattr(self.widget, "curselection")
            and not self.widget.curselection()
            and selection_info
        ):
            # Selecting scrolls the widget, which "stable" mode must not
            keep_viewport = getattr(
                self.widget, "stable_viewport", contextlib.nullcontext
            )
            with keep_viewport():
                self.select_next_items_after_removal(selection_info)
        # Center on selected item - tree views use
        # scroll_to_selection_centered, list views use
        # ensure_selection_visible (native wx scrollbar management)
        if hasattr(self.widget, "scroll_to_selection_centered"):
            self.widget.scroll_to_selection_centered()
        elif hasattr(self.widget, "ensure_selection_visible"):
            self.widget.ensure_selection_visible()
        self.send_viewer_status_event()

    def __on_decimal_time_changed(self, event):
        self.refresh()

    def on_auto_scroll_changed(self, event=None):
        """Re-center on the selection when auto-scroll is turned back
        on."""
        if not settings.view.autoscrollselection:
            return
        if hasattr(self.widget, "scroll_to_selection_centered"):
            self.widget.scroll_to_selection_centered()
        elif hasattr(self.widget, "ensure_selection_visible"):
            self.widget.ensure_selection_visible()

    def _capture_selection_info(self):
        """Capture the rows around the selection before refresh.

        The removed items are already gone from the presentation by the
        time this runs, so the neighbouring rows can only be read from
        the widget, which still shows the old contents.
        """
        if not hasattr(self.widget, "selection_neighbours"):
            return None
        above, below = self.widget.selection_neighbours()
        if above or below:
            return {"above": above, "below": below}
        return None

    def select_next_items_after_removal(self, selection_info):
        """Select the row that moved into the removed rows' place, so
        the selection stays on the same line; the row above when they
        were the last (docs/LIST_MANAGEMENT.md, Which Row Gets
        Selected: ruled, the same in every view)."""
        new_selection = self.__first_survivor(
            selection_info["below"]
        ) or self.__first_survivor(selection_info["above"])
        if new_selection:
            self.select([new_selection])

    def __first_survivor(self, items):
        """The first of items still in the presentation."""
        presentation = self.presentation()
        for item in items:
            if item in presentation:
                return item
        return None

    def on_select(self, event=None):
        """The selection of items in the widget has been changed. Notify
        our observers."""

        if self.__detached or not self:
            # The widget fired a selection event while the viewer is
            # being torn down (e.g. hidden viewers in the export
            # dialog); "not self" is false once the C++ object is
            # deleted
            return

        if self.IsBeingDeleted() or self.__selecting_all_items:
            # Some widgets send selection events while deleting all
            # items as they are destroyed
            return

        # Toolbar buttons follow the selection (_SelectionSync)
        patterns.Event(self.selection_changed_event_type(), self).send()

        # The status bar reads the selection itself, 500 ms later
        patterns.later.soon(self, self.send_viewer_status_event)

    def freeze(self):
        self.widget.Freeze()

    def thaw(self):
        self.widget.Thaw()

    def needs_second_refresh(self):
        """Whether tracked items must be redrawn every second (see
        SecondRefresher). Viewers that show nothing that changes every
        second override this."""
        return True

    def refresh(self):
        if self and not self.__freeze_count:
            self.widget.refresh_all_items(len(self.presentation()))

    def refresh_order(self):
        """The rows' order changed, not what they show: a widget that
        can moves its rows (a tree), else the whole refresh."""
        reorder = getattr(self.widget, "reorder_items", None)
        if self and not self.__freeze_count and reorder and reorder():
            return
        self.refresh()

    def refresh_items(self, *items):
        if not self.__freeze_count:
            shown = set(self.presentation())
            items = [item for item in items if item in shown]
            self.widget.RefreshItems(*items)

    def select(self, items):
        self.widget.select(items)

    def curselection(self):
        """Return currently selected domain objects. Always fresh from
        widget.

        SSOT principle: Always query widget live, no cache for reads.
        Commands get fresh selection when user triggers action.
        Status bar queries fresh after its 500ms debounce.
        """
        return self.widget.curselection()

    def isselected(self, item):
        """Returns True if the given item is selected. See
        L{EffortViewer} for an explanation of why this may be
        different than 'if item in viewer.curselection()'."""
        return item in self.curselection()

    def select_all(self):
        """Select all items in the presentation. Since some of the
        widgets we use may send events for each individual item (!) we
        stop processing selection events while we select all items."""
        self.__selecting_all_items = True
        self.widget.select_all()
        # Later, to make sure we start processing selection events
        # after all selection events have been fired (and ignored):
        patterns.later.soon(self, self.end_of_select_all)

    def end_of_select_all(self):
        # Run later: the viewer may be closing by then
        if self.is_closing():
            return
        self.__selecting_all_items = False
        # Pretend we received one selection event for the select_all()
        # call:
        self.on_select()

    def clear_selection(self):
        self.widget.clear_selection()

    def size(self):
        return self.widget.GetItemCount()

    def presentation(self):
        """Return the domain objects that this viewer is currently
        displaying."""
        return self.__presentation

    def set_presentation(self, presentation):
        """Change the presentation of the viewer."""
        self.__presentation = presentation

    def widget_creation_keyword_arguments(self):
        return {}

    def is_showing_tasks(self):
        return False

    def is_showing_effort(self):
        return False

    def is_showing_categories(self):
        return False

    def is_showing_notes(self):
        return False

    def is_showing_attachments(self):
        return False

    def visible_columns(self):
        return [widgets.Column("subject", _("Subject"))]

    def bitmap(self):
        """Return the bitmap that represents this viewer. Used for the
        'Viewer->New viewer' menu item, for example."""
        return self.default_bitmap  # Class attribute of concrete viewers

    @property
    def options(self):
        """This viewer's own section of the settings, its options as
        attributes."""
        return settings.section(self.settings_section())

    def settings_section(self):
        """Return the settings section of this viewer."""
        section = self.__settings_section
        if self.__use_separate_settings_section and self.__instance_number > 0:
            # We're not the first viewer of our class, so we need a
            # different settings section than the default one.
            section += str(self.__instance_number)
            if not settings.has_section(section):
                # Our section does not exist yet. Create it and copy the
                # settings from the previous section as starting point.
                # We're copying from the previous section instead of the
                # default section so that when the user closes a viewer
                # and then opens a new one, the settings of that closed
                # viewer are reused.
                settings.add_section(
                    section, copy_from=self.previous_settings_section()
                )
        return section

    def previous_settings_section(self):
        """Return the settings section of the previous viewer of this
        class."""
        previous_section_number = self.__instance_number - 1
        while previous_section_number > 0:
            previous_section = self.__settings_section + str(
                previous_section_number
            )
            if settings.has_section(previous_section):
                return previous_section
            previous_section_number -= 1
        return self.__settings_section

    def has_modes(self):
        return False

    def get_mode_ui_commands(self):
        return []

    def is_sortable(self):
        return False

    def get_sort_ui_commands(self):
        return []

    def is_searchable(self):
        return False

    def has_hideable_columns(self):
        return False

    def get_column_ui_commands(self):
        return []

    def is_filterable(self):
        return False

    def get_filter_ui_commands(self):
        return []

    def supports_rounding(self):
        return False

    def get_rounding_ui_commands(self):
        return []

    def create_toolbar_ui_commands(self):
        """UI commands to put on the toolbar of this viewer."""
        # On the list, not the viewer: an accelerator table takes its
        # keys from every child first, so the toolbar's search box
        # would lose Enter and its clipboard keys
        table = wx.AcceleratorTable(
            [
                (wx.ACCEL_CMD, ord("X"), wx.ID_CUT),
                (wx.ACCEL_CMD, ord("C"), wx.ID_COPY),
                (wx.ACCEL_CMD, ord("V"), wx.ID_PASTE),
                (wx.ACCEL_NORMAL, wx.WXK_RETURN, wx.ID_EDIT),
                (wx.ACCEL_NORMAL, wx.WXK_NUMPAD_ENTER, wx.ID_EDIT),
                (wx.ACCEL_CTRL, wx.WXK_DELETE, wx.ID_DELETE),
            ]
        )
        self.widget.SetAcceleratorTable(table)

        clipboard_toolbar_ui_commands = (
            self.create_clipboard_toolbar_ui_commands()
        )
        creation_toolbar_ui_commands = (
            self.create_creation_toolbar_ui_commands()
        )
        edit_toolbar_ui_commands = self.create_edit_toolbar_ui_commands()
        action_toolbar_ui_commands = self.create_action_toolbar_ui_commands()
        mode_toolbar_ui_commands = self.create_mode_toolbar_ui_commands()

        def separator(ui_commands, *other_ui_commands):
            return (
                (uicommand.Separator(),)
                if (ui_commands and any(other_ui_commands))
                else ()
            )

        clipboard_separator = separator(
            clipboard_toolbar_ui_commands,
            creation_toolbar_ui_commands,
            edit_toolbar_ui_commands,
            action_toolbar_ui_commands,
            mode_toolbar_ui_commands,
        )
        creation_separator = separator(
            creation_toolbar_ui_commands,
            edit_toolbar_ui_commands,
            action_toolbar_ui_commands,
            mode_toolbar_ui_commands,
        )
        edit_separator = separator(
            edit_toolbar_ui_commands,
            action_toolbar_ui_commands,
            mode_toolbar_ui_commands,
        )
        action_separator = separator(
            action_toolbar_ui_commands, mode_toolbar_ui_commands
        )

        return (
            clipboard_toolbar_ui_commands
            + clipboard_separator
            + creation_toolbar_ui_commands
            + creation_separator
            + edit_toolbar_ui_commands
            + edit_separator
            + action_toolbar_ui_commands
            + action_separator
            + mode_toolbar_ui_commands
        )

    def get_toolbar_perspective(self):
        return self.options.toolbarperspective

    def save_toolbar_perspective(self, perspective):
        self.options.toolbarperspective = perspective

    def create_clipboard_toolbar_ui_commands(self):
        """UI commands for manipulating the clipboard (cut, copy,
        paste)."""
        cut_command = uicommand.EditCut(viewer=self)
        copy_command = uicommand.EditCopy(viewer=self)
        paste_command = uicommand.EditPaste(viewer=self)
        cut_command.bind(self, wx.ID_CUT)
        copy_command.bind(self, wx.ID_COPY)
        paste_command.bind(self, wx.ID_PASTE)
        return cut_command, copy_command, paste_command

    def create_creation_toolbar_ui_commands(self):
        """UI commands for creating new items."""
        return ()

    def create_edit_toolbar_ui_commands(self):
        """UI commands for editing items."""
        edit_command = uicommand.Edit(viewer=self)
        self.delete_ui_command = uicommand.Delete(viewer=self)  # For unittests
        edit_command.bind(self, wx.ID_EDIT)
        self.delete_ui_command.bind(self, wx.ID_DELETE)
        return edit_command, self.delete_ui_command

    def create_action_toolbar_ui_commands(self):
        """UI commands for actions."""
        return ()

    def create_mode_toolbar_ui_commands(self):
        """UI commands for mode switches (e.g. list versus tree
        mode)."""
        return ()

    def new_item_dialog(self, *args, **kwargs):
        icon_id = kwargs.pop("icon_id")
        new_item_command = self.new_item_command(*args, **kwargs)
        new_item_command.do()
        return self.edit_item_dialog(
            new_item_command.items, icon_id, items_are_new=True
        )

    def new_sub_item_dialog(self, icon_id):
        parents = self.curselection()
        new_sub_item_command = self.new_sub_item_command()
        new_sub_item_command.do()
        # Expand parent notes so the newly created subnotes are visible
        for parent in parents:
            parent.expand(True, context=self.settings_section())
        return self.edit_item_dialog(
            new_sub_item_command.items, icon_id, items_are_new=True
        )

    def edit_item_dialog(
        self, items, icon_id, column_name="", items_are_new=False
    ):
        self.cancel_tip()
        parent = wx.GetTopLevelParent(self)
        # If the viewer is inside an Editor dialog (e.g. EffortViewer
        # inside TaskEditor), parent to main window instead. Otherwise
        # Destroy() on the parent editor cascades to this editor without
        # EVT_CLOSE, leaving dangling observers/subscriptions and
        # causing C++ segfaults.
        if isinstance(parent, wx.Dialog):
            parent = wx.GetApp().TopWindow
        editor_class = self.item_editor_class()
        return editor_class(
            parent,
            items,
            self.presentation(),
            self.task_file,
            icon_id=icon_id,
            column_name=column_name,
            items_are_new=items_are_new,
        )

    def cancel_tip(self):
        """No list tooltip over an editor opened from the list."""
        cancel_tip = getattr(self.widget, "cancel_tip", None)
        if cancel_tip:
            cancel_tip()

    def item_editor_class(self):
        raise NotImplementedError

    def new_item_command(self, *args, **kwargs):
        return self.new_item_command_class()(
            self.presentation(), *args, **kwargs
        )

    def new_item_command_class(self):
        raise NotImplementedError

    def new_sub_item_command(self):
        return self.new_sub_item_command_class()(
            self.presentation(), self.curselection()
        )

    def new_sub_item_command_class(self):
        raise NotImplementedError

    def delete_item_command(self):
        return self.delete_item_command_class()(
            self.presentation(), self.curselection()
        )

    def delete_item_command_class(self):
        return command.DeleteCommand

    def cut_item_command(self):
        return self.cut_item_command_class()(
            self.presentation(), self.curselection()
        )

    def cut_item_command_class(self):
        return command.CutCommand

    def paste_item_command(self):
        return self.paste_item_command_class()(self.presentation())

    def paste_item_command_class(self):
        return command.PasteCommand

    def get_supported_paste_types(self):
        """Return tuple of domain object types that can be pasted into
        this viewer.

        Override in subclasses to restrict paste to specific types.
        Return None to accept any type (default behavior).
        """
        return None

    def on_edit_subject(self, item, new_value):
        command.EditSubjectCommand(items=[item], new_value=new_value).do()

    def on_edit_description(self, item, new_value):
        command.EditDescriptionCommand(items=[item], new_value=new_value).do()

    def get_item_tooltip_data(self, item):
        lines = [line.rstrip("\r") for line in item.description().split("\n")]
        return [(None, lines)] if lines and lines != [""] else []


class CategorizableViewerMixin:
    def get_item_tooltip_data(self, item):
        return [
            (
                "nuvola_places_folder-downloads",
                (
                    [
                        ", ".join(
                            sorted(
                                [cat.subject() for cat in item.categories()]
                            )
                        )
                    ]
                    if item.categories()
                    else []
                ),
            )
        ] + super().get_item_tooltip_data(item)


class WithAttachmentsViewerMixin:
    def get_item_tooltip_data(self, item):
        return [
            (
                "nuvola_status_mail-attachment",
                sorted([str(attachment) for attachment in item.attachments()]),
            )
        ] + super().get_item_tooltip_data(item)


class ListViewer(Viewer):
    def is_tree_viewer(self):
        return False

    def visible_items(self):
        """Iterate over the items in the presentation."""
        for item in self.presentation():
            yield item

    def get_item_with_index(self, index):
        try:
            return self.presentation()[index]
        except IndexError:
            return None


class TreeViewer(Viewer):
    def __init__(self, *args, **kwargs):
        self.__selection_before = None
        super().__init__(*args, **kwargs)
        self.widget.Bind(wx.EVT_TREE_ITEM_EXPANDING, self.__remember_selection)
        self.widget.Bind(
            wx.EVT_TREE_ITEM_COLLAPSING, self.__remember_selection
        )
        self.widget.Bind(wx.EVT_TREE_ITEM_EXPANDED, self.on_item_expanded)
        self.widget.Bind(wx.EVT_TREE_ITEM_COLLAPSED, self.on_item_collapsed)

    def __remember_selection(self, event):
        event.Skip()
        self.__selection_before = self.widget.GetSelections()

    def __announce_selection_change(self):
        # Collapsing drops the hidden children from the selection and
        # expanding brings them back, without a selection event: the
        # status bar and the toolbar would keep the old selection
        if self.widget.GetSelections() != self.__selection_before:
            self.on_select()
        self.__selection_before = None

    def on_item_expanded(self, event):
        self.__handle_expanded_or_collapsed_item(event, expanded=True)
        self.__announce_selection_change()
        self.widget._schedule_scrollbar_adjustment()

    def on_item_collapsed(self, event):
        self.__handle_expanded_or_collapsed_item(event, expanded=False)
        self.__announce_selection_change()
        self.widget._schedule_scrollbar_adjustment()

    def __handle_expanded_or_collapsed_item(self, event, expanded):
        event.Skip()
        tree_item = event.GetItem()
        # If we get an expanded or collapsed event for the root item,
        # ignore it
        if tree_item == self.widget.GetRootItem():
            return
        item = self.widget.GetItemPyData(tree_item)
        item.expand(expanded, context=self.settings_section())

    def expand_all(self):
        """Expand all items, recursively."""
        # Since the widget does not send EVT_TREE_ITEM_EXPANDED when
        # expanding all items, we have to do the bookkeeping ourselves:
        for item in self.visible_items():
            item.expand(True, context=self.settings_section(), notify=False)
        self.refresh()
        self.widget._schedule_scrollbar_adjustment()

    def collapse_all(self):
        """Collapse all items, recursively."""
        # Since the widget does not send EVT_TREE_ITEM_COLLAPSED when
        # collapsing all items, we have to do the bookkeeping ourselves:
        for item in self.visible_items():
            item.expand(False, context=self.settings_section(), notify=False)
        self.refresh()
        self.widget._schedule_scrollbar_adjustment()

    def create_mode_toolbar_ui_commands(self):
        return super().create_mode_toolbar_ui_commands() + (
            uicommand.ViewExpandAll(viewer=self),
            uicommand.ViewCollapseAll(viewer=self),
        )

    def is_tree_viewer(self):
        return True

    def select(self, items):
        for item in items:
            self.__expand_item_recursively(item)
        self.refresh()
        super().select(items)

    def __expand_item_recursively(self, item):
        parent = self.get_item_parent(item)
        if parent:
            parent.expand(True, context=self.settings_section(), notify=False)
            self.__expand_item_recursively(parent)

    def _capture_selection_info(self):
        """Widgets without a row order (timeline, calendar, square map)
        give the selected item's parent and place among its siblings."""
        if not hasattr(self.widget, "curselection"):
            return None
        if hasattr(self.widget, "selection_neighbours"):
            return super()._capture_selection_info()
        curselection = self.widget.curselection()
        if curselection and curselection[0] is not None:
            selected_item = curselection[0]
            parent = self.get_item_parent(selected_item)
            siblings = self.children(parent)
            index = (
                siblings.index(selected_item)
                if selected_item in siblings
                else 0
            )
            return {"parent": parent, "index": index}
        return None

    def select_next_items_after_removal(self, selection_info):
        if "above" in selection_info:
            super().select_next_items_after_removal(selection_info)
            return
        parent = selection_info["parent"]
        index = selection_info["index"]
        # Parent might have been deleted too - check if still in
        # presentation
        if parent is not None and parent not in self.presentation():
            parent = None
        siblings = self.children(parent)
        new_selection = (
            siblings[min(len(siblings) - 1, index)] if siblings else parent
        )
        if new_selection:
            self.select([new_selection])

    def visible_items(self):
        """Iterate over the items in the presentation."""

        def yield_items_and_children(items):
            sorted_items = [
                item for item in self.presentation() if item in items
            ]
            for item in sorted_items:
                yield item
                children = self.children(item)
                if children:
                    for child in yield_items_and_children(children):
                        yield child

        for item in yield_items_and_children(self.get_root_items()):
            yield item

    def get_root_items(self):
        """Allow for overriding what the root_items are."""
        return self.presentation().root_items()

    def get_item_parent(self, item):
        """Allow for overriding what the parent of an item is."""
        return item.parent() if item is not None else None

    def get_item_expanded(self, item):
        return item.is_expanded(context=self.settings_section())

    def children(self, parent=None):
        if parent:
            # The parent's own subitems the view shows, in its order
            presentation = self.presentation()
            if hasattr(presentation, "children_of"):
                return presentation.children_of(parent)
            children = set(parent.children())
            if children:
                return [
                    child for child in self.presentation() if child in children
                ]
            else:
                return []
        else:
            return self.get_root_items()

    def get_item_text(self, item):
        return item.subject()


class ViewerWithColumns(Viewer):
    def __init__(self, *args, **kwargs):
        self.__init_done = False
        self._columns = []
        self.__visible_columns = []
        self.__column_ui_commands = []
        super().__init__(*args, **kwargs)
        self.init_columns()
        self.__init_done = True
        self.refresh()
        # Relative dates ("Today", "Yesterday") change at midnight;
        # removed by detach()
        self.register_observer(
            self.__on_date_changed, event_type="scheduler.date"
        )

    def __on_date_changed(self, event):
        self.refresh()

    def has_hideable_columns(self):
        return True

    def get_column_ui_commands(self):
        if not self.__column_ui_commands:
            self.__column_ui_commands = self.create_column_ui_commands()
        return self.__column_ui_commands

    def create_column_ui_commands(self):
        raise NotImplementedError

    def refresh(self, *args, **kwargs):
        if self and self.__init_done:
            super().refresh(*args, **kwargs)

    def init_columns(self):
        for column in self.columns():
            self.init_column(column)
        self.__place_anchor_columns()

    def ordered_columns(self, columns):
        """The columns in the order the user gave them (the option
        columnorder, by name). A column it does not name, new in a later
        release, follows the one before it in the view's own order
        (docs/LIST_MANAGEMENT.md, Moving Columns)."""
        by_name = {column.name(): column for column in columns}
        ordered = [
            by_name[name]
            for name in dict.fromkeys(self.options.columnorder)
            if name in by_name
        ]
        for index, column in enumerate(columns):
            if column not in ordered:
                previous = columns[index - 1] if index else None
                place = 0 if previous is None else ordered.index(previous) + 1
                ordered.insert(place, column)
        return ordered

    def move_column(self, column, slot):
        """Move a shown column to slot, a place between the shown
        columns: 0 before the first, their count after the last; the
        order is saved."""
        if not self.widget.move_column(column, slot):
            return
        self._columns[:] = self.widget.all_columns()
        self.__visible_columns = [
            each for each in self.columns() if each in self.__visible_columns
        ]
        self.__place_anchor_columns()
        self.options.columnorder = [each.name() for each in self.columns()]
        self.options.columns = [each.name() for each in self.__visible_columns]
        self.widget.refresh_all_items(len(self.presentation()))

    def fill_column_name(self):
        """The column that takes the width left when the columns fit the
        window."""
        return "subject"

    def __place_anchor_columns(self):
        """The tree's hierarchy is drawn in the subject column and the
        width left goes to the fill column, wherever they are."""
        names = [column.name() for column in self.__visible_columns]
        if self.fill_column_name() in names:
            self.widget.set_resize_column(names.index(self.fill_column_name()))
        if "subject" in names and hasattr(self.widget, "SetMainColumn"):
            self.widget.SetMainColumn(names.index("subject"))

    def init_column(self, column):
        if column.name() in self.options.columnsalwaysvisible:
            show = True
        else:
            show = column.name() in self.options.columns
            self.widget.show_column(column, show=show)
        if show:
            self.__visible_columns.append(column)
            self.__start_observing(column.event_types())

    def show_column_by_name(self, column_name, show=True):
        for column in self.hideable_columns():
            if column_name == column.name():
                is_visible_column = self.is_visible_column(column)
                if (show and not is_visible_column) or (
                    not show and is_visible_column
                ):
                    self.show_column(column, show)
                break

    def show_column(self, column, show=True, refresh=True):
        if show:
            self.__visible_columns.append(column)
            # Make sure we keep the columns in the right order:
            self.__visible_columns = [
                c for c in self.columns() if c in self.__visible_columns
            ]
            self.__start_observing(column.event_types())
        else:
            self.__visible_columns.remove(column)
            self.__stop_observing(column.event_types())
        self.widget.show_column(column, show)
        self.__place_anchor_columns()
        self.options.columns = [
            column.name() for column in self.__visible_columns
        ]
        if refresh:
            self.widget.refresh_all_items(len(self.presentation()))

    def hide_column(self, visible_column_index):
        column = self.visible_columns()[visible_column_index]
        self.show_column(column, show=False)

    def columns(self):
        return self._columns

    def selectable_columns(self):
        return self._columns

    def is_visible_column_by_name(self, column_name):
        return column_name in [
            column.name() for column in self.__visible_columns
        ]

    def is_visible_column(self, column):
        return column in self.__visible_columns

    def visible_columns(self):
        return self.__visible_columns

    def hideable_columns(self):
        return [
            column
            for column in self._columns
            if column.name() not in self.options.columnsalwaysvisible
        ]

    def is_hideable_column(self, visible_column_index):
        column = self.visible_columns()[visible_column_index]
        unhideable_columns = self.options.columnsalwaysvisible
        return column.name() not in unhideable_columns

    def get_column_width(self, column_name):
        column_widths = self.options.columnwidths
        default_width = (
            28
            if column_name == "ordering"
            else hypertreelist._DEFAULT_COL_WIDTH
        )
        return int(column_widths.get(column_name, default_width))

    def on_resize_column(self, column, width):
        column_widths = self.options.columnwidths
        column_widths[column.name()] = int(width)
        self.options.columnwidths = column_widths

    def validate_drag(self, drop_item, drag_items, column_index):
        if (
            column_index == -1
            or self.visible_columns()[column_index].name() != "ordering"
        ):
            return None  # Normal behavior

        # Ordering

        if not self.is_tree_viewer():
            return True

        # Tree mode. Only allow drag if all selected items are siblings.
        if len(set([item.parent() for item in drag_items])) >= 2:
            wx.GetTopLevelParent(self).add_balloon_tip(
                "treemanualordering",
                self,
                title=_("Reordering in tree mode"),
                get_rect=lambda: wx.Rect(0, 0, 28, 16),
                message=_(
                    "When in tree mode, manual ordering is only possible when "
                    "all selected items are siblings."
                ),
            )
            return False

        # If they are, only allow drag at the same level
        if drag_items[0].parent() != (
            None if drop_item is None else drop_item.parent()
        ):
            wx.GetTopLevelParent(self).add_balloon_tip(
                "treechildrenmanualordering",
                self,
                title=_("Reordering in tree mode"),
                get_rect=lambda: wx.Rect(0, 0, 28, 16),
                message=_(
                    "When in tree mode, you can only put objects at the same "
                    "level (parent)."
                ),
            )
            return False

        return True

    def get_item_text(self, item, column=None):
        if column is None:  # The subject, wherever it is
            names = [each.name() for each in self.visible_columns()]
            column = names.index("subject") if "subject" in names else 0
        column = self.visible_columns()[column]
        return column.render(item)

    def get_item_images(self, item, column=0):
        column = self.visible_columns()[column]
        return column.image_indices(item)

    def has_column_images(self, column):
        return self.visible_columns()[column].has_images()

    def get_item_multi_images(self, item, column=0):
        column = self.visible_columns()[column]
        return column.multi_image_indices(item)

    def has_column_multi_images(self, column):
        return self.visible_columns()[column].has_multi_images()

    def subject_image_indices(self, item):
        # One icon, expanded or not
        icon_id = item.shown_icon_id()
        index = image_list_cache.get_index(icon_id) if icon_id else -1
        return {
            wx.TreeItemIcon_Normal: index,
            wx.TreeItemIcon_Expanded: index,
        }

    def __start_observing(self, event_types):
        # Columns observe with their own callback, so hiding one never
        # drops an event type the viewer observes for every row
        for event_type in event_types:
            self.register_observer(
                self.__on_column_changed, event_type=event_type
            )

    def __stop_observing(self, event_types):
        # Keep observing the event types the visible columns still need
        visible_event_types = []
        for column in self.visible_columns():
            visible_event_types.extend(column.event_types())
        for event_type in event_types:
            if event_type not in visible_event_types:
                self.remove_observer(
                    self.__on_column_changed, event_type=event_type
                )

    def __on_column_changed(self, event):
        self.on_attribute_changed(event)

    def render_categories(self, item):
        return self.render_subjects_of_related_items(item, item.categories)

    def render_subjects_of_related_items(self, item, get_items):
        subjects = []
        own_items = get_items(recursive=False)
        if own_items:
            subjects.append(self.render_subjects(own_items))
        is_list_viewer = not self.is_tree_viewer()
        if is_list_viewer or self.is_item_collapsed(item):
            child_items = [
                the_item
                for the_item in get_items(
                    recursive=True, upwards=is_list_viewer
                )
                if the_item not in own_items
            ]
            if child_items:
                subjects.append("(%s)" % self.render_subjects(child_items))
        return " ".join(subjects)

    @staticmethod
    def render_subjects(items):
        subjects = [item.subject(recursive=True) for item in items]
        return ", ".join(sorted(subjects))

    @staticmethod
    def render_creation_date_time(item, human_readable=True):
        return render.date_time(
            item.creation_date_time(), human_readable=human_readable
        )

    @staticmethod
    def render_modification_date_time(item, human_readable=True):
        return render.date_time(
            item.modification_date_time(), human_readable=human_readable
        )

    def is_item_collapsed(self, item):
        return (
            not self.get_item_expanded(item)
            if self.is_tree_viewer() and item.children()
            else False
        )


class SortableViewerWithColumns(mixin.SortableViewerMixin, ViewerWithColumns):
    def init_column(self, column):
        super().init_column(column)
        if self.is_sorted_by(column.name()):
            self.widget.show_sort_column(column)
            self.show_sort_order()

    def set_sort_order_ascending(self, *args, **kwargs):
        super().set_sort_order_ascending(*args, **kwargs)
        self.show_sort_order()

    def sort_by(self, *args, **kwargs):
        super().sort_by(*args, **kwargs)
        self.show_sort_column()
        self.show_sort_order()

    def show_sort_column(self):
        for column in self.columns():
            if self.is_sorted_by(column.name()):
                self.widget.show_sort_column(column)
                break

    def show_sort_order(self):
        self.widget.show_sort_order(
            image_list_cache.get_index(self.get_sort_order_image())
        )

    def get_sort_order_image(self):
        # Arrow points in direction of sort: down for A->Z/old->new, up
        # for Z->A/new->old
        return (
            "nuvola_actions_go-down"
            if self.is_sort_order_ascending()
            else "nuvola_actions_go-up"
        )
