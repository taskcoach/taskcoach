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

from taskcoachlib import patterns, persistence, help
from taskcoachlib.meta.debug import log_step
from taskcoachlib.domain import category
from taskcoachlib.i18n import _
from taskcoachlib.gui.newid import IdProvider
from taskcoachlib.gui.icons.icon_library import icon_catalog, LIST_ICON_SIZE
from taskcoachlib.config import settings
from taskcoachlib.config.defaults import (
    MAIN_TOOLBAR_ICON_SIZE_SMALL,
    MAIN_TOOLBAR_ICON_SIZE_MEDIUM,
    MAIN_TOOLBAR_ICON_SIZE_LARGE,
)
from . import uicommand
import taskcoachlib.gui.viewer
import wx
import os


class Menu(wx.Menu, uicommand.UICommandContainerMixin):
    def __init__(self, window):
        super().__init__()
        self._window = window
        self._accels = list()
        self._observers = list()
        # Commands shown only while their visible() says so, with the
        # place they take: [(command, position)]
        self._optional = list()

    def __len__(self):
        return self.GetMenuItemCount()

    def DestroyItem(self, menu_item):
        submenu = menu_item.GetSubMenu()
        if submenu:
            submenu.clear_menu()
            # Its own subscriptions end with it, like a window's
            patterns.Publisher().remove_observers_of(submenu)
        self._window.Unbind(wx.EVT_MENU, id=menu_item.GetId())
        self._window.Unbind(wx.EVT_UPDATE_UI, id=menu_item.GetId())
        super().DestroyItem(menu_item)

    def Destroy(self):
        patterns.Publisher().remove_observers_of(self)
        return super().Destroy()

    def clear_menu(self):
        """Remove all menu items."""
        for menu_item in self.MenuItems:
            self.DestroyItem(menu_item)
        for observer in self._observers:
            observer.remove_instance()
        self._observers = list()

    def accelerators(self):
        return self._accels

    def show_visible_items(self):
        """Add or remove the commands shown only while visible() says
        so; called before the menu pops up."""
        hidden = 0
        for ui_command, position in self._optional:
            shown = any(
                item.GetMenu() == self for item in ui_command.menu_items
            )
            visible = ui_command.visible()
            if visible and not shown:
                ui_command.add_to_menu(self, self._window, position - hidden)
            elif shown and not visible:
                ui_command.remove_from_menu(self, self._window)
            if not visible:
                hidden += 1

    def append_ui_command(self, ui_command):
        if hasattr(ui_command, "visible"):
            # Placed when the menu pops up (show_visible_items()):
            # what it depends on may not exist yet
            self._optional.append((ui_command, self.GetMenuItemCount()))
            ui_command.menu = self
            return None
        cmd = ui_command.add_to_menu(self, self._window)
        ui_command.menu = self
        self._accels.extend(ui_command.accelerators())
        if isinstance(ui_command, patterns.Observer):
            self._observers.append(ui_command)
        return cmd

    def append_menu(self, text, sub_menu, icon_id=None):
        sub_menu_item = wx.MenuItem(
            self, id=IdProvider.get(), text=text, subMenu=sub_menu
        )
        if icon_id:
            sub_menu_item.SetBitmap(
                icon_catalog.get_bitmap(icon_id, LIST_ICON_SIZE)
            )
        self._accels.extend(sub_menu.accelerators())
        self.Append(sub_menu_item)

    def invoke_menu_item(self, menu_item):
        """Programmatically invoke the menu_item. This is mainly for
        testing purposes."""
        self._window.ProcessEvent(
            wx.CommandEvent(wx.wxEVT_COMMAND_MENU_SELECTED, menu_item.GetId())
        )

    def open_menu(self):
        """Programmatically open the menu. This is mainly for testing
        purposes."""
        # On Mac OSX, an explicit UpdateWindowUI is needed to ensure
        # that menu items are updated before the menu is opened. This is
        # not needed on other platforms, but it doesn't hurt either.
        self._window.UpdateWindowUI()
        self._window.ProcessEvent(wx.MenuEvent(wx.wxEVT_MENU_OPEN, menu=self))


class DynamicMenu(Menu):
    """A menu that registers for events and then updates itself whenever
    the event is fired."""

    def __init__(self, window, parent_menu=None):
        """Initialize the menu. With a parent menu, the menu enables or
        disables its entry there."""
        super().__init__(window)
        self._parent_menu = parent_menu
        self.register_for_menu_update()
        self.update_menu()

    def register_for_menu_update(self):
        """Subclasses are responsible for binding an event to
        on_update_menu so that the menu gets a chance to update itself
        at the right time."""
        raise NotImplementedError

    def on_update_menu(self, event=None):
        """This event handler should be called at the right times so
        that the menu has a chance to update itself."""
        # If this is called by wx, 'skip' the event so that other event
        # handlers get a chance too:
        if event and hasattr(event, "Skip"):
            event.Skip()
            if event.GetMenu() != self._parent_menu:
                return

        try:  # Prepare for menu or window to be destroyed
            self.update_menu()
        except (RuntimeError, wx.wxAssertionError):
            log_step("on_update_menu: menu/window dead", prefix="DEAD-OBJ")

    def update_menu(self):
        """Updating the menu consists of two steps: updating the menu
        item of this menu in its parent menu, e.g. to enable or disable
        it, and updating the menu items of this menu."""
        self.update_menu_item_in_parent_menu()
        self.update_menu_items()

    def update_menu_item_in_parent_menu(self):
        """Enable or disable the menu item in the parent menu, depending
        on what enabled() returns."""
        if self._parent_menu:
            my_id = self.my_id()
            if my_id != wx.NOT_FOUND:
                self._parent_menu.Enable(my_id, self.enabled())

    def my_id(self):
        """The id of this menu's entry in its parent menu: the entry
        whose submenu it is."""
        for item in self._parent_menu.GetMenuItems():
            if item.GetSubMenu() is self:
                return item.GetId()
        return wx.NOT_FOUND

    def update_menu_items(self):
        """Update the menu items of this menu."""
        pass

    def enabled(self):
        """Return a boolean indicating whether this menu should be
        enabled in its parent menu. This method is called by
        update_menu_item_in_parent_menu(). It returns True by default.
        Override in a subclass as needed."""
        return True


class DynamicMenuThatGetsUICommandsFromViewer(DynamicMenu):
    def __init__(self, viewer, parent_menu=None):
        self._ui_commands = None
        super().__init__(viewer, parent_menu)

    def register_for_menu_update(self):
        # Refill the menu whenever the menu is opened, because the menu
        # might depend on the status of the viewer:
        self._window.Bind(wx.EVT_MENU_OPEN, self.on_update_menu)

    def update_menu_items(self):
        new_commands = self.get_ui_commands()
        try:
            if new_commands == self._ui_commands:
                return
        except wx._core.PyDeadObjectError:
            pass  # Old viewer was closed
        self.clear_menu()
        self.fill_menu(new_commands)
        self._ui_commands = new_commands

    def fill_menu(self, ui_commands):
        self.append_ui_commands(*ui_commands)

    def get_ui_commands(self):
        raise NotImplementedError


class MainMenu(wx.MenuBar):
    def __init__(self, mainwindow, iocontroller, viewer_container, task_file):
        super().__init__()
        accels = list()
        for menu, text in [
            (
                FileMenu(mainwindow, iocontroller, viewer_container),
                _("&File"),
            ),
            (
                EditMenu(mainwindow, iocontroller, viewer_container),
                _("&Edit"),
            ),
            (
                ViewMenu(mainwindow, viewer_container, task_file),
                _("&View"),
            ),
            (
                NewMenu(mainwindow, task_file, viewer_container),
                _("&New"),
            ),
            (
                ActionMenu(mainwindow, task_file, viewer_container),
                _("&Actions"),
            ),
            (HelpMenu(mainwindow, iocontroller), _("&Help")),
        ]:
            self.Append(menu, text)
            accels.extend(menu.accelerators())
        mainwindow.SetAcceleratorTable(wx.AcceleratorTable(accels))


class FileMenu(Menu, patterns.Observer):
    """File menu with recent files list.

    DESIGN NOTE (GTK3 Dynamic Menu Item Sizing):

    Menus with dynamic items (recent files, undo/redo labels) must be
    populated at init time and updated via Publisher events when the
    underlying data changes - never during EVT_MENU_OPEN.

    GTK3 calculates menu popup size from the item count at open time.
    If items are added/removed inside EVT_MENU_OPEN, the size is wrong
    on first popup (scroll arrows appear with plenty of space). Second
    open sizes correctly because GTK caches the updated count.

    See PUBLISHER_OBSERVER.md, GTK3 Dynamic Menu Item Sizing, for the
    full pattern and affected menus.
    """

    def __init__(self, mainwindow, iocontroller, viewer_container):
        super().__init__(mainwindow)
        patterns.Observer.__init__(self)
        self.__iocontroller = iocontroller
        self.__recent_file_ui_commands = []
        self.__separator = None
        self.append_ui_commands(
            uicommand.FileOpen(iocontroller=iocontroller),
            uicommand.FileMerge(iocontroller=iocontroller),
            uicommand.FileClose(iocontroller=iocontroller),
            uicommand.Separator(),
            uicommand.FileSave(iocontroller=iocontroller),
            uicommand.FileSaveAs(iocontroller=iocontroller),
            uicommand.FileSaveSelection(
                iocontroller=iocontroller, viewer=viewer_container
            ),
        )
        self.append_ui_commands(
            uicommand.Separator(),
            uicommand.FileSaveSelectedTaskAsTemplate(
                iocontroller=iocontroller, viewer=viewer_container
            ),
            uicommand.FileImportTemplate(iocontroller=iocontroller),
            uicommand.FileEditTemplates(),
            uicommand.Separator(),
            uicommand.PrintPageSetup(),
            uicommand.PrintPreview(viewer=viewer_container),
            uicommand.Print(viewer=viewer_container),
            uicommand.Separator(),
        )
        self.append_menu(
            _("&Import"),
            ImportMenu(mainwindow, iocontroller),
            "oxygen_actions_document-import",
        )
        self.append_menu(
            _("&Export"),
            ExportMenu(mainwindow, iocontroller),
            "oxygen_actions_document-export",
        )
        self.append_ui_commands(
            uicommand.Separator(),
            uicommand.FileManageBackups(iocontroller=iocontroller),
        )
        self.__recent_files_start_position = len(self)
        self.append_ui_commands(uicommand.Separator(), uicommand.FileQuit())

        # Populate recent files at init (fixes GTK3 dynamic menu sizing)
        self.__insert_recent_file_menu_items()

        # Update recent files when settings change
        self.register_observer(
            self.__on_recent_files_changed,
            event_type="file.recentfiles",
        )

    def __on_recent_files_changed(self, event):
        """Update recent files menu when settings change."""
        self.__remove_recent_file_menu_items()
        self.__insert_recent_file_menu_items()

    def __insert_recent_file_menu_items(self):
        recent_files = settings.file.recentfiles
        if not recent_files:
            return
        max_recent = settings.file.maxrecentfiles
        recent_files = recent_files[:max_recent]
        self.__separator = self.InsertSeparator(
            self.__recent_files_start_position
        )
        for index, recent_file in enumerate(recent_files):
            file_number = index + 1
            menu_position = self.__recent_files_start_position + 1 + index
            ui_command = uicommand.RecentFileOpen(
                filename=recent_file,
                index=file_number,
                iocontroller=self.__iocontroller,
            )
            ui_command.add_to_menu(self, self._window, menu_position)
            self.__recent_file_ui_commands.append(ui_command)

    def __remove_recent_file_menu_items(self):
        for ui_command in self.__recent_file_ui_commands:
            ui_command.remove_from_menu(self, self._window)
        self.__recent_file_ui_commands = []
        if self.__separator:
            self.Remove(self.__separator)
            self.__separator = None

    def clear_menu(self):
        super().clear_menu()
        self.remove_instance()


class ExportMenu(Menu):
    def __init__(self, mainwindow, iocontroller):
        super().__init__(mainwindow)
        kwargs = dict(iocontroller=iocontroller)
        self.append_ui_commands(
            uicommand.FileExportAsHTML(**kwargs),
            uicommand.FileExportAsCSV(**kwargs),
            uicommand.FileExportAsICalendar(**kwargs),
        )


class ImportMenu(Menu):
    def __init__(self, mainwindow, iocontroller):
        super().__init__(mainwindow)
        self.append_ui_commands(
            uicommand.FileImportCSV(iocontroller=iocontroller),
        )


class TaskTemplateMenu(DynamicMenu):
    """Refilled when it is about to show, so it needs no message when
    the templates change: in the menu bar when its parent menu opens,
    in the tray and on the toolbar before they pop it up."""

    def __init__(
        self,
        mainwindow,
        task_list,
        parent_menu=None,
    ):
        self.task_list = task_list
        super().__init__(mainwindow, parent_menu)

    def register_for_menu_update(self):
        if self._parent_menu is not None:
            # The parent's open, not our own: GTK3 sizes a menu before
            # its own EVT_MENU_OPEN handlers run
            self._window.Bind(wx.EVT_MENU_OPEN, self.on_update_menu)

    def update_menu_items(self):
        self.clear_menu()
        self.fill_menu(self.get_ui_commands())

    def fill_menu(self, ui_commands):
        self.append_ui_commands(*ui_commands)

    def get_ui_commands(self):
        path = settings.templates_dir()
        commands = [
            uicommand.TaskNewFromTemplate(
                os.path.join(path, name),
                task_list=self.task_list,
            )
            for name in persistence.TemplateList(path).names()
        ]
        return commands


class EditMenu(Menu):
    def __init__(self, mainwindow, iocontroller, viewer_container):
        super().__init__(mainwindow)
        self.append_ui_commands(
            uicommand.EditUndo(),
            uicommand.EditRedo(),
            uicommand.Separator(),
            uicommand.EditCut(viewer=viewer_container, id=wx.ID_CUT),
            uicommand.EditCopy(viewer=viewer_container, id=wx.ID_COPY),
            uicommand.EditPaste(viewer=viewer_container),
            uicommand.EditPasteAsSubItem(viewer=viewer_container),
            uicommand.Separator(),
            uicommand.Edit(viewer=viewer_container, id=wx.ID_EDIT),
            uicommand.Delete(viewer=viewer_container, id=wx.ID_DELETE),
            uicommand.Separator(),
            uicommand.SelectAll(viewer=viewer_container),
            uicommand.ClearSelection(viewer=viewer_container),
            uicommand.Separator(),
            uicommand.EditPreferences(),
        )


class ViewMenu(Menu):
    def __init__(self, mainwindow, viewer_container, task_file):
        super().__init__(mainwindow)
        self.append_menu(
            _("&New viewer"),
            ViewViewerMenu(mainwindow, viewer_container, task_file),
            "nuvola_actions_tab-new-background",
        )
        activate_next_viewer = uicommand.ActivateViewer(
            viewer=viewer_container,
            menu_text=_("&Activate next viewer\tCtrl+PgDn"),
            help_text=help.view_next_viewer,
            forward=True,
            icon_id="nuvola_actions_tab-duplicate",
        )
        activate_previous_viewer = uicommand.ActivateViewer(
            viewer=viewer_container,
            menu_text=_("Activate &previous viewer\tCtrl+PgUp"),
            help_text=help.view_previous_viewer,
            forward=False,
            icon_id="taskcoach_actions_tab-duplicate-left",
        )
        self.append_ui_commands(
            activate_next_viewer,
            activate_previous_viewer,
            uicommand.RenameViewer(viewer=viewer_container),
            uicommand.Separator(),
        )
        self.append_menu(_("&Mode"), ModeMenu(mainwindow, self))
        self.append_menu(_("&Filter"), FilterMenu(mainwindow, self))
        self.append_menu(_("&Sort"), SortMenu(mainwindow, self))
        self.append_menu(_("&Columns"), ColumnMenu(mainwindow, self))
        self.append_menu(_("&Rounding"), RoundingMenu(mainwindow, self))
        self.append_ui_commands(
            uicommand.Separator(),
            uicommand.ViewExpandAll(viewer=viewer_container),
            uicommand.ViewCollapseAll(viewer=viewer_container),
            uicommand.Separator(),
        )
        self.append_menu(_("T&oolbar"), ToolBarMenu(mainwindow))
        self.append_ui_commands(
            uicommand.UICheckCommand(
                menu_text=_("Status&bar"),
                help_text=_("Show/hide status bar"),
                setting="statusbar",
            ),
            uicommand.ToggleAutoScroll(),
            uicommand.Separator(),
            uicommand.ResetWindowLayout(),
        )


class ViewViewerMenu(Menu):
    def __init__(self, mainwindow, viewer_container, task_file):
        super().__init__(mainwindow)
        view_viewer = uicommand.ViewViewer
        kwargs = dict(viewer=viewer_container, task_file=task_file)
        view_viewer_commands = [
            view_viewer(
                menu_text=_("&Task"),
                help_text=_(
                    "Open a new tab with a viewer that displays tasks"
                ),
                viewer_class=taskcoachlib.gui.viewer.TaskViewer,
                **kwargs
            ),
            view_viewer(
                menu_text=_("Task &statistics"),
                help_text=_(
                    "Open a new tab with a viewer that displays task "
                    "statistics"
                ),
                viewer_class=taskcoachlib.gui.viewer.TaskStatsViewer,
                **kwargs
            ),
        ]
        # Add square map viewer only if squaremap is available
        if taskcoachlib.gui.viewer.SquareTaskViewer is not None:
            view_viewer_commands.append(
                view_viewer(
                    menu_text=_("Task &square map"),
                    help_text=_(
                        "Open a new tab with a viewer that displays tasks in "
                        "a square map"
                    ),
                    viewer_class=taskcoachlib.gui.viewer.SquareTaskViewer,
                    **kwargs
                )
            )
        view_viewer_commands += [
            view_viewer(
                menu_text=_("T&imeline"),
                help_text=_(
                    "Open a new tab with a viewer that displays a timeline of "
                    "tasks and effort"
                ),
                viewer_class=taskcoachlib.gui.viewer.TimelineViewer,
                **kwargs
            ),
            view_viewer(
                menu_text=_("&Calendar"),
                help_text=_(
                    "Open a new tab with a viewer that displays tasks in a "
                    "calendar"
                ),
                viewer_class=taskcoachlib.gui.viewer.CalendarViewer,
                **kwargs
            ),
            view_viewer(
                menu_text=_("&Hierarchical calendar"),
                help_text=_(
                    "Open a new tab with a viewer that displays task "
                    "hierarchy in a calendar"
                ),
                viewer_class=(
                    taskcoachlib.gui.viewer.HierarchicalCalendarViewer
                ),
                **kwargs
            ),
            view_viewer(
                menu_text=_("&Category"),
                help_text=_(
                    "Open a new tab with a viewer that displays categories"
                ),
                viewer_class=taskcoachlib.gui.viewer.CategoryViewer,
                **kwargs
            ),
            view_viewer(
                menu_text=_("&Effort"),
                help_text=_(
                    "Open a new tab with a viewer that displays efforts"
                ),
                viewer_class=taskcoachlib.gui.viewer.EffortViewer,
                **kwargs
            ),
            uicommand.ViewEffortViewerForSelectedTask(
                menu_text=_("Eff&ort for selected task(s)"),
                help_text=_(
                    "Open a new tab with a viewer that displays efforts for "
                    "the selected task"
                ),
                viewer_class=taskcoachlib.gui.viewer.EffortViewer,
                **kwargs
            ),
            view_viewer(
                menu_text=_("&Note"),
                help_text=_(
                    "Open a new tab with a viewer that displays notes"
                ),
                viewer_class=taskcoachlib.gui.viewer.NoteViewer,
                **kwargs
            ),
        ]
        self.append_ui_commands(*view_viewer_commands)


class ModeMenu(DynamicMenuThatGetsUICommandsFromViewer):
    def enabled(self):
        return self._window.viewer.has_modes() and bool(
            self._window.viewer.get_mode_ui_commands()
        )

    def get_ui_commands(self):
        return self._window.viewer.get_mode_ui_commands()


class FilterMenu(DynamicMenuThatGetsUICommandsFromViewer):
    def enabled(self):
        return self._window.viewer.is_filterable() and bool(
            self._window.viewer.get_filter_ui_commands()
        )

    def get_ui_commands(self):
        return self._window.viewer.get_filter_ui_commands()


class ColumnMenu(DynamicMenuThatGetsUICommandsFromViewer):
    def enabled(self):
        return self._window.viewer.has_hideable_columns()

    def get_ui_commands(self):
        return self._window.viewer.get_column_ui_commands()


class SortMenu(DynamicMenuThatGetsUICommandsFromViewer):
    def enabled(self):
        return self._window.viewer.is_sortable()

    def get_ui_commands(self):
        return self._window.viewer.get_sort_ui_commands()


class RoundingMenu(DynamicMenuThatGetsUICommandsFromViewer):
    def enabled(self):
        return self._window.viewer.supports_rounding()

    def get_ui_commands(self):
        return self._window.viewer.get_rounding_ui_commands()


class ToolBarMenu(Menu):
    def __init__(self, mainwindow):
        super().__init__(mainwindow)
        toolbar_commands = []
        _s = MAIN_TOOLBAR_ICON_SIZE_SMALL
        _m = MAIN_TOOLBAR_ICON_SIZE_MEDIUM
        _l = MAIN_TOOLBAR_ICON_SIZE_LARGE
        for value, menu_text, help_text in [
            (None, _("&Hide"), _("Hide the toolbar")),
            (
                (_s, _s),
                _("&Small images"),
                _("Small images (%dx%d) on the toolbar") % (_s, _s),
            ),
            (
                (_m, _m),
                _("&Medium-sized images"),
                _("Medium-sized images (%dx%d) on the toolbar") % (_m, _m),
            ),
            (
                (_l, _l),
                _("&Large images"),
                _("Large images (%dx%d) on the toolbar") % (_l, _l),
            ),
        ]:
            toolbar_commands.append(
                uicommand.UIRadioCommand(
                    setting="toolbar",
                    value=value,
                    menu_text=menu_text,
                    help_text=help_text,
                )
            )
        self.append_ui_commands(*toolbar_commands)


class NewMenu(Menu):
    def __init__(self, mainwindow, task_file, viewer_container):
        super().__init__(mainwindow)
        tasks = task_file.tasks()
        self.append_ui_commands(
            uicommand.TaskNew(task_list=tasks),
            uicommand.NewTaskWithSelectedTasksAsPrerequisites(
                task_list=tasks, viewer=viewer_container
            ),
            uicommand.NewTaskWithSelectedTasksAsDependencies(
                task_list=tasks, viewer=viewer_container
            ),
        )
        label = _("New task from &template")
        self.append_menu(
            label,
            TaskTemplateMenu(
                mainwindow,
                task_list=tasks,
                parent_menu=self,
            ),
            "taskcoach_actions_newtmpl",
        )
        self.append_ui_commands(
            uicommand.Separator(),
            uicommand.EffortNew(
                viewer=viewer_container,
                effort_list=task_file.efforts(),
                task_list=tasks,
            ),
            uicommand.CategoryNew(categories=task_file.categories()),
            uicommand.NoteNew(notes=task_file.notes()),
            uicommand.Separator(),
            uicommand.NewSubItem(viewer=viewer_container),
        )


class ActionMenu(Menu):
    def __init__(self, mainwindow, task_file, viewer_container):
        super().__init__(mainwindow)
        tasks = task_file.tasks()
        efforts = task_file.efforts()
        categories = task_file.categories()
        # Generic actions, applicable to all/most domain objects:
        self.append_ui_commands(
            uicommand.AddAttachment(viewer=viewer_container),
            uicommand.OpenAllAttachments(viewer=viewer_container),
            uicommand.Separator(),
            uicommand.AddNote(viewer=viewer_container),
            uicommand.OpenAllNotes(viewer=viewer_container),
            uicommand.Separator(),
            uicommand.Mail(viewer=viewer_container),
            uicommand.Separator(),
        )
        self.append_menu(
            _("&Toggle category"),
            ToggleCategoryMenu(
                mainwindow, categories=categories, viewer=viewer_container
            ),
            "nuvola_places_folder-downloads",
        )
        # Start of task specific actions:
        self.append_ui_commands(
            uicommand.Separator(),
            uicommand.TaskMarkInactive(viewer=viewer_container),
            uicommand.TaskMarkActive(viewer=viewer_container),
            uicommand.TaskMarkCompleted(viewer=viewer_container),
            uicommand.Separator(),
        )
        uicommand.TaskPriorityParentMenu(viewer=viewer_container).add_to_menu(
            self,
            self._window,
            sub_menu=TaskPriorityMenu(mainwindow, tasks, viewer_container),
        )
        self.append_ui_commands(
            uicommand.Separator(),
            uicommand.EffortStart(viewer=viewer_container, task_list=tasks),
            uicommand.EffortStopAll(effort_list=efforts, task_list=tasks),
            uicommand.EditTrackedTasks(task_list=tasks),
        )


class TaskPriorityMenu(Menu):
    def __init__(self, mainwindow, task_list, viewer):
        super().__init__(mainwindow)
        self.append_ui_commands(
            uicommand.TaskIncPriority(task_list=task_list, viewer=viewer),
            uicommand.TaskDecPriority(task_list=task_list, viewer=viewer),
            uicommand.TaskMaxPriority(task_list=task_list, viewer=viewer),
            uicommand.TaskMinPriority(task_list=task_list, viewer=viewer),
        )


class HelpMenu(Menu):
    def __init__(self, mainwindow, iocontroller):
        super().__init__(mainwindow)
        self.append_ui_commands(
            uicommand.Help(),
            uicommand.FAQ(),
            uicommand.Tips(),
            uicommand.Anonymize(iocontroller=iocontroller),
            uicommand.Separator(),
            uicommand.RequestSupport(),
            uicommand.ReportBug(),
            uicommand.RequestFeature(),
            uicommand.Separator(),
            uicommand.HelpTranslate(),
            uicommand.Separator(),
        )
        self.append_ui_commands(
            uicommand.HelpAbout(),
            uicommand.CheckForUpdate(),
            uicommand.HelpLicense(),
        )


class TaskBarMenu(Menu):
    def __init__(self, task_bar_icon, task_file):
        super().__init__(task_bar_icon)
        tasks = task_file.tasks()
        efforts = task_file.efforts()
        self.append_ui_commands(uicommand.TaskNew(task_list=tasks))
        self.append_menu(
            _("New task from &template"),
            TaskTemplateMenu(task_bar_icon, task_list=tasks),
            "taskcoach_actions_newtmpl",
        )
        self.append_ui_commands(uicommand.Separator())
        self.append_ui_commands(
            uicommand.EffortNew(effort_list=efforts, task_list=tasks),
            uicommand.CategoryNew(categories=task_file.categories()),
            uicommand.NoteNew(notes=task_file.notes()),
        )
        self.append_ui_commands(uicommand.Separator())
        label = _("&Start tracking effort")
        self.append_menu(
            label,
            StartEffortForTaskMenu(task_bar_icon, tasks, self),
            "nuvola_apps_clock",
        )
        self.append_ui_commands(
            uicommand.EffortStopAll(effort_list=efforts, task_list=tasks)
        )
        self.append_ui_commands(
            uicommand.Separator(),
            uicommand.MainWindowRestore(),
            uicommand.FileQuit(),
        )


class ToggleCategoryMenu(DynamicMenu):
    def __init__(self, mainwindow, categories, viewer):
        self.categories = categories
        self.viewer = viewer
        super().__init__(mainwindow)

    def register_for_menu_update(self):
        for event_type in (
            self.categories.add_item_event_type(),
            self.categories.remove_item_event_type(),
        ):
            patterns.Publisher().register_observer(
                self.on_update_menu,
                event_type=event_type,
                event_source=self.categories,
            )
        patterns.Publisher().register_observer(
            self.on_update_menu,
            event_type=category.Category.subject_changed_event_type(),
        )

    def update_menu_items(self):
        self.clear_menu()
        root_items = self.categories.root_items()
        if root_items:
            self.add_menu_items_for_categories(root_items, self)
        else:
            menu_item = self.Append(
                wx.ID_ANY, _("(No categories defined yet)")
            )
            menu_item.Enable(False)

    def add_menu_items_for_categories(self, categories, menu):
        categories = categories[:]
        categories.sort(key=lambda each: each.subject().lower())
        for each_category in categories:
            ui_command = uicommand.ToggleCategory(
                category=each_category, viewer=self.viewer
            )
            ui_command.add_to_menu(menu, self._window)
            if each_category.children():
                sub_menu = Menu(self._window)
                self.add_menu_items_for_categories(
                    each_category.children(), sub_menu
                )
                menu.append_menu(
                    each_category.subject(),
                    sub_menu,
                    "taskcoach_actions_arrow_down_right",
                )

    def enabled(self):
        return bool(self.categories)


def trackable_task_tree(tasks):
    """What the start tracking menus show, as (task, trackable,
    children) for each task that can be tracked or has subtasks that
    can, sorted like the category menus. A completed task only holds
    its subtasks. tasks decides which tasks count (e.g. the
    viewer's)."""

    def nodes(candidates):
        result = []
        for each in sorted(candidates, key=lambda t: t.subject().lower()):
            children = nodes([c for c in each.children() if c in tasks])
            trackable = not each.completed()
            if trackable or children:
                result.append((each, trackable, children))
        return result

    return nodes(tasks.root_items())


class StartEffortForTaskMenu(DynamicMenu):
    """A line per task to track, and like the category menus an arrow
    line under it with its subtasks. The tray's GTK menu shows the same
    tree (AppIndicatorTaskBarIcon)."""

    def __init__(self, task_bar_icon, tasks, parent_menu=None):
        self.tasks = tasks
        super().__init__(task_bar_icon, parent_menu)

    def register_for_menu_update(self):
        # Refilled before it shows (tray, toolbar button): following
        # every task change exhausted wx menu ids in recur() cascades
        pass

    def update_menu_items(self):
        self.clear_menu()
        tree = trackable_task_tree(self.tasks)
        if not tree:
            item = self.Append(wx.ID_ANY, _("All tasks are completed!"))
            item.Enable(False)
            return
        self.__add_items(tree, self)

    def __add_items(self, nodes, menu):
        for each, trackable, children in nodes:
            if trackable:
                ui_command = uicommand.EffortStartForTask(
                    task=each, task_list=self.tasks
                )
                ui_command.add_to_menu(menu, self._window)
            if children:
                sub_menu = Menu(self._window)
                self.__add_items(children, sub_menu)
                subject = each.subject() or _("(No subject)")
                menu.append_menu(
                    subject.replace("&", "&&"),
                    sub_menu,
                    "taskcoach_actions_arrow_down_right",
                )

    def enabled(self):
        return True


class TaskPopupMenu(Menu):
    def __init__(self, mainwindow, tasks, efforts, categories, task_viewer):
        super().__init__(mainwindow)
        self.append_ui_commands(
            uicommand.EditCut(viewer=task_viewer),
            uicommand.EditCopy(viewer=task_viewer),
            uicommand.EditPaste(viewer=task_viewer),
            uicommand.EditPasteAsSubItem(viewer=task_viewer),
            uicommand.Separator(),
            uicommand.Edit(viewer=task_viewer),
            uicommand.EditInPlace(viewer=task_viewer),
            uicommand.Delete(viewer=task_viewer),
            uicommand.Separator(),
            uicommand.AddAttachment(viewer=task_viewer),
            uicommand.OpenAllAttachments(viewer=task_viewer),
            uicommand.Separator(),
            uicommand.AddNote(viewer=task_viewer),
            uicommand.OpenAllNotes(viewer=task_viewer),
            uicommand.Separator(),
            uicommand.Mail(viewer=task_viewer),
            uicommand.Separator(),
        )
        self.append_menu(
            _("&Toggle category"),
            ToggleCategoryMenu(
                mainwindow, categories=categories, viewer=task_viewer
            ),
            "nuvola_places_folder-downloads",
        )
        self.append_ui_commands(
            uicommand.Separator(),
            uicommand.TaskMarkInactive(viewer=task_viewer),
            uicommand.TaskMarkActive(viewer=task_viewer),
            uicommand.TaskMarkCompleted(viewer=task_viewer),
            uicommand.Separator(),
        )
        uicommand.TaskPriorityParentMenu(viewer=task_viewer).add_to_menu(
            self,
            self._window,
            sub_menu=TaskPriorityMenu(mainwindow, tasks, task_viewer),
        )
        self.append_ui_commands(
            uicommand.Separator(),
            uicommand.EffortNew(
                viewer=task_viewer,
                effort_list=efforts,
                task_list=tasks,
            ),
            uicommand.EffortStart(viewer=task_viewer, task_list=tasks),
            uicommand.EffortStop(
                viewer=task_viewer, effort_list=efforts, task_list=tasks
            ),
            uicommand.Separator(),
            uicommand.TaskNew(task_list=tasks),
            uicommand.NewSubItem(viewer=task_viewer),
        )


class EffortPopupMenu(Menu):
    def __init__(self, mainwindow, tasks, efforts, effort_viewer):
        super().__init__(mainwindow)
        self.append_ui_commands(
            uicommand.EditCut(viewer=effort_viewer),
            uicommand.EditCopy(viewer=effort_viewer),
            uicommand.EditPaste(viewer=effort_viewer),
            uicommand.Separator(),
            uicommand.Edit(viewer=effort_viewer),
            uicommand.Delete(viewer=effort_viewer),
            uicommand.Separator(),
            uicommand.EffortNew(
                viewer=effort_viewer,
                effort_list=efforts,
                task_list=tasks,
            ),
            uicommand.EffortStartForEffort(
                viewer=effort_viewer, task_list=tasks
            ),
            uicommand.EffortStop(
                viewer=effort_viewer, effort_list=efforts, task_list=tasks
            ),
        )


class CategoryPopupMenu(Menu):
    def __init__(
        self, mainwindow, task_file, category_viewer, local_only=False
    ):
        super().__init__(mainwindow)
        categories = category_viewer.presentation()
        tasks = task_file.tasks()
        notes = task_file.notes()
        self.append_ui_commands(
            uicommand.EditCut(viewer=category_viewer),
            uicommand.EditCopy(viewer=category_viewer),
            uicommand.EditPaste(viewer=category_viewer),
            uicommand.EditPasteAsSubItem(viewer=category_viewer),
            uicommand.Separator(),
            uicommand.Edit(viewer=category_viewer),
            uicommand.EditInPlace(viewer=category_viewer),
            uicommand.Delete(viewer=category_viewer),
            uicommand.Separator(),
            uicommand.AddAttachment(viewer=category_viewer),
            uicommand.OpenAllAttachments(viewer=category_viewer),
            uicommand.Separator(),
            uicommand.AddNote(viewer=category_viewer),
            uicommand.OpenAllNotes(viewer=category_viewer),
            uicommand.Separator(),
            uicommand.Mail(viewer=category_viewer),
        )
        if not local_only:
            self.append_ui_commands(
                uicommand.Separator(),
                uicommand.NewTaskWithSelectedCategories(
                    task_list=tasks,
                    categories=categories,
                    viewer=category_viewer,
                ),
                uicommand.NewNoteWithSelectedCategories(
                    notes=notes,
                    categories=categories,
                    viewer=category_viewer,
                ),
            )
        self.append_ui_commands(
            uicommand.Separator(),
            uicommand.CategoryNew(categories=categories),
            uicommand.NewSubItem(viewer=category_viewer),
        )


class NotePopupMenu(Menu):
    def __init__(self, mainwindow, categories, note_viewer, notes=None):
        super().__init__(mainwindow)
        self.append_ui_commands(
            uicommand.EditCut(viewer=note_viewer),
            uicommand.EditCopy(viewer=note_viewer),
            uicommand.EditPaste(viewer=note_viewer),
            uicommand.EditPasteAsSubItem(viewer=note_viewer),
            uicommand.Separator(),
            uicommand.Edit(viewer=note_viewer),
            uicommand.EditInPlace(viewer=note_viewer),
            uicommand.Delete(viewer=note_viewer),
            uicommand.Separator(),
            uicommand.AddAttachment(viewer=note_viewer),
            uicommand.OpenAllAttachments(viewer=note_viewer),
            uicommand.Separator(),
            uicommand.Mail(viewer=note_viewer),
            uicommand.Separator(),
        )
        self.append_menu(
            _("&Toggle category"),
            ToggleCategoryMenu(
                mainwindow, categories=categories, viewer=note_viewer
            ),
            "nuvola_places_folder-downloads",
        )
        self.append_ui_commands(uicommand.Separator())
        if notes is not None:
            self.append_ui_commands(
                uicommand.NoteNew(notes=notes, viewer=note_viewer),
            )
        self.append_ui_commands(uicommand.NewSubItem(viewer=note_viewer))


class ColumnPopupMenuMixin:
    """Mixin class for column header popup menu's. These menu's get the
    column index property set by the control popping up the menu to
    indicate which column the user clicked. See
    widgets._CtrlWithColumnPopupMenuMixin."""

    def __set_column(self, column_index):
        self.__column_index = column_index

    def __get_column(self):
        return self.__column_index

    column_index = property(__get_column, __set_column)

    def get_ui_commands(self):
        if (
            not self._window
        ):  # Prevent PyDeadObject exception when running tests
            return []
        return [
            uicommand.HideCurrentColumn(viewer=self._window, menu=self),
            uicommand.Separator(),
        ] + self._window.get_column_ui_commands()


class ColumnPopupMenu(ColumnPopupMenuMixin, Menu):
    """Column header popup menu."""

    def __init__(self, window):
        super().__init__(window)
        self.append_ui_commands(*self.get_ui_commands())


class EffortViewerColumnPopupMenu(
    ColumnPopupMenuMixin, DynamicMenuThatGetsUICommandsFromViewer
):
    """Column header popup menu. Its columns follow the viewer's
    aggregation, so the header control refills it before it pops up."""

    def register_for_menu_update(self):
        pass


class AttachmentPopupMenu(Menu):
    def __init__(self, mainwindow, attachments, attachment_viewer):
        super().__init__(mainwindow)
        self.append_ui_commands(
            uicommand.EditCut(viewer=attachment_viewer),
            uicommand.EditCopy(viewer=attachment_viewer),
            uicommand.EditPaste(viewer=attachment_viewer),
            uicommand.Separator(),
            uicommand.Edit(viewer=attachment_viewer),
            uicommand.Delete(viewer=attachment_viewer),
            uicommand.Separator(),
            uicommand.AddNote(viewer=attachment_viewer),
            uicommand.OpenAllNotes(viewer=attachment_viewer),
            uicommand.Separator(),
            uicommand.AttachmentOpen(
                viewer=attachment_viewer,
                attachments=attachments,
            ),
            uicommand.Separator(),
            uicommand.AttachmentNew(
                viewer=attachment_viewer,
                attachments=attachments,
            ),
        )
