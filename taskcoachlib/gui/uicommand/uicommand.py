"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2008 Rob McMullen <rob.mcmullen@gmail.com>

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

from taskcoachlib import (
    patterns,
    meta,
    command,
    help,
    widgets,
    persistence,
    render,
    operating_system,
)
from taskcoachlib.domain import (
    base,
    task,
    category,
    attachment,
    effort,
    date,
)
from taskcoachlib.gui import dialog, iocontroller, printer
from taskcoachlib.gui.wizard import CSVImportWizard
from taskcoachlib.config import settings
from taskcoachlib.i18n import _
from taskcoachlib.mailer import send_mail
from wx.lib.agw import hypertreelist
from taskcoachlib.thirdparty.wxScheduler import (
    wxSCHEDULER_NEXT,
    wxSCHEDULER_PREV,
    wxSCHEDULER_TODAY,
)
from taskcoachlib.gui.icons.icon_library import icon_catalog
from taskcoachlib.tools import anonymize, openfile, wxhelper
from taskcoachlib.workarounds import textundo

import wx
import wx.stc
import operator
import os
from . import base_uicommand
from . import mixin_uicommand
from . import settings_uicommand
from functools import reduce

# Text fields: the Edit commands act on their text instead of the
# items, so the search box and the editors' fields keep their keys
# (docs/MENUS.md, Keyboard Shortcuts)
_TEXT_FIELDS = (wx.TextCtrl, wx.SearchCtrl, wx.stc.StyledTextCtrl)


class Separator(base_uicommand.UICommand):
    """Toolbar/menu separator - renders as a visual divider."""

    def __init__(self):
        super().__init__(menu_text="Separator")

    def is_separator(self):
        return True

    def is_command(self):
        return False

    def append_to_toolbar(self, toolbar):
        toolbar.AddSeparator()

    def add_to_menu(self, menu, window, position=None):
        menu.AppendSeparator()


class Spacer(base_uicommand.UICommand):
    """Toolbar spacer - pushes subsequent items to the right."""

    def __init__(self, proportion=1):
        super().__init__(menu_text="Spacer")
        self.proportion = proportion

    def is_spacer(self):
        return True

    def is_command(self):
        return False

    def append_to_toolbar(self, toolbar):
        toolbar.AddStretchSpacer(self.proportion)


class DisabledLabel(base_uicommand.UICommand):
    """Menu-only disabled label - renders as greyed-out text."""

    def __init__(self, text):
        super().__init__(menu_text=text)
        self.text = text

    def is_command(self):
        return False

    def add_to_menu(self, menu, window, position=None):
        label = wx.MenuItem(menu, text=self.text)
        menu.Append(label)
        label.Enable(False)


class SubMenu(base_uicommand.UICommand):
    """Menu-only submenu - renders as a nested menu."""

    def __init__(self, title, *commands):
        super().__init__(menu_text=title)
        self.title = title
        self.commands = commands

    def is_command(self):
        return False

    def add_to_menu(self, menu, window, position=None):
        from taskcoachlib.gui import menu as menu_module

        sub_menu = menu_module.Menu(window)
        menu.append_menu(self.title, sub_menu)
        sub_menu.append_ui_commands(*self.commands)


class IOCommand(base_uicommand.UICommand):
    def __init__(self, *args, **kwargs):
        self.iocontroller = kwargs.pop("iocontroller", None)
        super().__init__(*args, **kwargs)


class TaskListCommand(base_uicommand.UICommand):
    def __init__(self, *args, **kwargs):
        self.task_list = kwargs.pop("task_list", None)
        super().__init__(*args, **kwargs)


class EffortListCommand(base_uicommand.UICommand):
    def __init__(self, *args, **kwargs):
        self.effort_list = kwargs.pop("effort_list", None)
        super().__init__(*args, **kwargs)


class CategoriesCommand(base_uicommand.UICommand):
    def __init__(self, *args, **kwargs):
        self.categories = kwargs.pop("categories", None)
        super().__init__(*args, **kwargs)


class NotesCommand(base_uicommand.UICommand):
    def __init__(self, *args, **kwargs):
        self.notes = kwargs.pop("notes", None)
        super().__init__(*args, **kwargs)


class AttachmentsCommand(base_uicommand.UICommand):
    def __init__(self, *args, **kwargs):
        self.attachments = kwargs.pop("attachments", None)
        super().__init__(*args, **kwargs)


class ViewerCommand(base_uicommand.UICommand):
    def __init__(self, *args, **kwargs):
        self.viewer = kwargs.pop("viewer", None)
        super().__init__(*args, **kwargs)

    def same_window_key(self):
        # Another item's editor is another window
        items = self.viewer.curselection() if self.viewer else []
        return super().same_window_key() + tuple(map(_item_key, items))


def _item_key(item):
    # Its own id, never reused; an aggregated effort has none
    return item.id() if isinstance(item, base.Object) else id(item)


class _KindLabelMixin:
    """For a viewer command whose label names its viewer's kind of
    item, "Paste as subtask" say: kind_labels by the viewer's
    core_object_type, default_menu_text for any other. The label changes
    while the menus are closed, when another viewer becomes active: GTK
    sizes a menu before its EVT_MENU_OPEN, so a label changed then is
    cut off (docs/PUBLISHER_OBSERVER.md#gtk3-dynamic-menu-item-sizing).
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.menu_text = self.__label()
        if self.__follows_active_viewer():
            self.register_observer(
                self.__on_viewer_status,
                event_type=self.viewer.status_event_type(),
                event_source=self.viewer,
            )

    def __follows_active_viewer(self):
        # The main menus' commands get the viewer container, the popup
        # menus' their own viewer
        return hasattr(type(self.viewer), "active_viewer")

    def __label(self):
        viewer = self.viewer
        if self.__follows_active_viewer():
            viewer = viewer.active_viewer()
        kind = getattr(viewer, "core_object_type", None)
        return self.kind_labels.get(kind, self.default_menu_text)

    def __on_viewer_status(self, event):
        # Another viewer became active, or the active one changed
        label = self.__label()
        if label != self.menu_text:
            self.update_menu_text(label)


# Commands:


class FileOpen(IOCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Open...\tCtrl+O"),
            help_text=help.file_open,
            icon_id="nuvola_actions_document-open",
            id=wx.ID_OPEN,
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.iocontroller.open()


class RecentFileOpen(IOCommand):
    def __init__(self, *args, **kwargs):
        self.__filename = kwargs.pop("filename")
        index = kwargs.pop("index")
        super().__init__(
            menu_text="%d %s" % (index, self.__filename),
            help_text=_("Open %s") % self.__filename,
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.iocontroller.open(self.__filename)


class FileMerge(IOCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Merge..."),
            help_text=_("Merge tasks from another file with the current file"),
            icon_id="papirus_actions_kr_combine",
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.iocontroller.merge()


class FileClose(IOCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Close\tCtrl+W"),
            help_text=help.file_close,
            icon_id="nuvola_actions_dialog-close",
            id=wx.ID_CLOSE,
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.main_window().close_editors()
        self.iocontroller.close()


class FileSave(IOCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Save\tCtrl+S"),
            help_text=help.file_save,
            icon_id="nuvola_devices_media-floppy",
            id=wx.ID_SAVE,
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self.register_observer(self._on_dirty_changed, "taskfile.dirty")
        self.register_observer(self._on_dirty_changed, "taskfile.clean")

    def _on_dirty_changed(self, event):
        self.toolbar.EnableTool(self.id, self.enabled(None))
        self.toolbar.Refresh(False)

    def do_command(self, event):
        self.iocontroller.save()

    def enabled(self, event):
        return self.iocontroller.need_save()


class FileSaveAs(IOCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("S&ave as...\tShift+Ctrl+S"),
            help_text=help.file_save_as,
            icon_id="nuvola_actions_document-save-as",
            id=wx.ID_SAVEAS,
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.iocontroller.save_as()


class FileSaveSelection(IOCommand, ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Sa&ve selected tasks to new taskfile..."),
            help_text=_("Save the selected tasks to a separate taskfile"),
            icon_id="nuvola_actions_document-save-as",
            *args,
            **kwargs
        )

    def enabled(self, event):
        return self.viewer.has_selection and self.viewer.is_task

    def do_command(self, event):
        self.iocontroller.save_selection(self.viewer.curselection())


class FileSaveSelectedTaskAsTemplate(IOCommand, ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Save selected task as &template"),
            help_text=_("Save the selected task as a task template"),
            icon_id="taskcoach_actions_newtmpl",
            *args,
            **kwargs
        )

    def enabled(self, event):
        return self.viewer.has_single_selection and self.viewer.is_task

    def do_command(self, event):
        self.iocontroller.save_as_template(self.viewer.curselection()[0])


class FileImportTemplate(IOCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Import template..."),
            help_text=_("Import a new template from a template file"),
            icon_id="nuvola_actions_document-open",
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.iocontroller.import_template()


class FileEditTemplates(base_uicommand.UICommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Edit templates..."),
            help_text=_("Edit existing templates"),
            *args,
            **kwargs
        )

    def do_command(self, event):
        template_dialog = dialog.templates.TemplatesDialog(
            self.main_window(), title=_("Edit templates")
        )
        template_dialog.Show()


class PrintPageSetup(base_uicommand.UICommand):
    """Action for changing page settings. The page settings are saved in
    the application wide settings."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Page setup...\tShift+Ctrl+P"),
            help_text=help.print_page_setup,
            icon_id="oxygen_actions_zoom-fit-best",
            id=wx.ID_PRINT_SETUP,
            *args,
            **kwargs
        )

    def do_command(self, event):
        printer_settings = printer.PrinterSettings()
        page_setup_dialog = wx.PageSetupDialog(
            self.main_window(), printer_settings.page_setup_data
        )
        result = page_setup_dialog.ShowModal()
        if result == wx.ID_OK:
            page_setup_data = page_setup_dialog.GetPageSetupData()
            printer_settings.update_page_setup_data(page_setup_data)
        page_setup_dialog.Destroy()


class PrintPreview(ViewerCommand):
    """Action for previewing a print of the current viewer."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Print preview..."),
            help_text=_("Show a preview of what the print will look like"),
            icon_id="oxygen_actions_zoom-draw",
            id=wx.ID_PREVIEW,
            *args,
            **kwargs
        )

    def do_command(self, event):
        printout, printout2 = printer.printout(self.viewer, two_printouts=True)
        printer_settings = printer.PrinterSettings()
        preview = wx.PrintPreview(
            printout, printout2, printer_settings.print_data
        )
        if not preview.IsOk():
            wx.MessageBox(
                _("There was a problem creating the print preview."),
                _("Print Preview Error"),
                wx.OK | wx.ICON_ERROR,
            )
            return
        preview_frame = wx.PreviewFrame(
            preview, self.main_window(), _("Print preview"), size=(750, 700)
        )
        preview_frame.Initialize()
        preview_frame.Show()


class Print(ViewerCommand):
    """Action for printing the contents of the current viewer."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Print...\tCtrl+P"),
            help_text=help.print_,
            icon_id="nuvola_devices_printer",
            id=wx.ID_PRINT,
            *args,
            **kwargs
        )

    def do_command(self, event):
        printer_settings = printer.PrinterSettings()
        print_dialog_data = wx.PrintDialogData(printer_settings.print_data)
        print_dialog_data.EnableSelection(True)
        wx_printer = wx.Printer(print_dialog_data)
        if not wx_printer.PrintDialog(self.main_window()):
            return
        printout = printer.printout(
            self.viewer,
            print_selection_only=wx_printer.PrintDialogData.Selection,
        )
        # If the user checks the selection radio button, the ToPage
        # property gets set to 1. Looks like a bug to me. The simple
        # work-around is to reset the ToPage property to the MaxPage
        # value if necessary:
        if wx_printer.PrintDialogData.Selection:
            wx_printer.PrintDialogData.ToPage = (
                wx_printer.PrintDialogData.MaxPage
            )
        wx_printer.Print(self.main_window(), printout, prompt=False)


class FileExportCommand(IOCommand):
    """Base class for export actions."""

    def do_command(self, event):
        export_dialog = self.get_export_dialog_class()(self.main_window())
        try:
            if wx.ID_OK == export_dialog.ShowModal():
                export_options = export_dialog.options()
                selected_viewer = export_options.pop("selected_viewer")
                self.export_function()(selected_viewer, **export_options)
        finally:
            if export_dialog:
                export_dialog.Destroy()

    @staticmethod
    def get_export_dialog_class():
        """Return the class to be used for the export dialog."""
        raise NotImplementedError

    def export_function(self):
        """Return a function that does the actual export. The function
        should take the selected viewer as the first parameter and
        possibly a number of keyword arguments for export options."""
        raise NotImplementedError


class FileManageBackups(IOCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Manage backups..."),
            help_text=_("Manage all task file backups"),
            *args,
            **kwargs
        )

    def do_command(self, event):
        # Ask about unsaved changes before restoring: saving them after
        # the restore would merge them into the restored file
        if not self.iocontroller.save_unsaved_changes(
            _(
                "You have unsaved changes.\n"
                "Save them before restoring a backup?"
            )
        ):
            return
        dlg = dialog.BackupManagerDialog(
            self.main_window(), self.iocontroller.filename()
        )
        try:
            if dlg.ShowModal() == wx.ID_OK:
                self.iocontroller.open(
                    dlg.restored_filename(), ask_to_save=False
                )
        finally:
            dlg.Destroy()


class FileExportAsHTML(FileExportCommand):
    """Action for exporting the contents of a viewer to HTML.

    Uses a non-modal dialog to allow users to change selections while
    the export dialog is open."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Export as &HTML..."),
            help_text=_("Export items from a viewer in HTML format"),
            icon_id="nuvola_mimetypes_text-html",
            *args,
            **kwargs
        )
        self._export_dialog = None

    def do_command(self, event):
        """Show non-modal export dialog."""
        if self._export_dialog:
            self._export_dialog.Raise()
            return
        self._export_dialog = self.get_export_dialog_class()(
            self.main_window(),
            export_callback=self.export_function(),
        )
        self._export_dialog.Show()
        self._export_dialog.Bind(
            wx.EVT_WINDOW_DESTROY, self._on_dialog_destroyed
        )

    def _on_dialog_destroyed(self, event):
        """Clear dialog reference when destroyed."""
        self._export_dialog = None
        event.Skip()

    @staticmethod
    def get_export_dialog_class():
        return dialog.export.ExportAsHTMLDialog

    def export_function(self):
        return self.iocontroller.export_as_html

    def enabled(self, event):
        return True


class FileExportAsCSV(FileExportCommand):
    """Action for exporting the contents of a viewer to CSV.

    Uses a non-modal dialog to allow users to change selections while
    the export dialog is open."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Export as &CSV..."),
            help_text=_(
                "Export items from a viewer in Comma Separated Values "
                "(CSV) format"
            ),
            icon_id="nuvola_mimetypes_x-office-spreadsheet",
            *args,
            **kwargs
        )
        self._export_dialog = None

    def do_command(self, event):
        """Show non-modal export dialog."""
        if self._export_dialog:
            self._export_dialog.Raise()
            return
        self._export_dialog = self.get_export_dialog_class()(
            self.main_window(),
            export_callback=self.export_function(),
        )
        self._export_dialog.Show()
        self._export_dialog.Bind(
            wx.EVT_WINDOW_DESTROY, self._on_dialog_destroyed
        )

    def _on_dialog_destroyed(self, event):
        """Clear dialog reference when destroyed."""
        self._export_dialog = None
        event.Skip()

    @staticmethod
    def get_export_dialog_class():
        return dialog.export.ExportAsCSVDialog

    def export_function(self):
        return self.iocontroller.export_as_csv

    def enabled(self, event):
        return True


class FileExportAsICalendar(FileExportCommand):
    """Action for exporting the contents of a viewer to iCalendar
    format.

    Uses a non-modal dialog to allow users to change selections while
    the export dialog is open."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Export as &iCalendar..."),
            help_text=_("Export items from a viewer in iCalendar format"),
            icon_id="nuvola_mimetypes_text-vcalendar",
            *args,
            **kwargs
        )
        self._export_dialog = None

    def do_command(self, event):
        """Show non-modal export dialog."""
        # If dialog already open, just raise it
        if self._export_dialog:
            self._export_dialog.Raise()
            return

        self._export_dialog = self.get_export_dialog_class()(
            self.main_window(),
            export_callback=self.export_function(),
        )
        # Use Show() for non-modal dialog
        self._export_dialog.Show()
        # Clear reference when dialog is destroyed
        self._export_dialog.Bind(
            wx.EVT_WINDOW_DESTROY, self._on_dialog_destroyed
        )

    def _on_dialog_destroyed(self, event):
        """Clear dialog reference when destroyed."""
        self._export_dialog = None
        event.Skip()

    def export_function(self):
        return self.iocontroller.export_as_icalendar

    def enabled(self, event):
        # Always enabled since we have "Tasks (All)" and "Efforts (All)"
        # options
        return True

    @staticmethod
    def get_export_dialog_class():
        return dialog.export.ExportAsICalendarDialog


class FileImportCSV(IOCommand):
    """Action for importing data from a CSV file into the current task
    file."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Import CSV..."),
            help_text=_(
                "Import tasks from a Comma Separated Values (CSV) file"
            ),
            icon_id="nuvola_mimetypes_x-office-spreadsheet",
            *args,
            **kwargs
        )

    def do_command(self, event):
        while True:
            filename = self.iocontroller.ask_import_csv_file()
            if filename:
                if os.path.getsize(filename) == 0:
                    wx.MessageBox(
                        _(
                            "The selected file is empty. "
                            "Please select a different file."
                        ),
                        _("Import CSV"),
                    )
                    continue
                wizard = CSVImportWizard(
                    filename, None, wx.ID_ANY, _("Import CSV")
                )
                try:
                    if wizard.RunWizard():
                        self.iocontroller.import_csv(**wizard.get_options())
                        break
                finally:
                    wizard.Destroy()
            else:
                break


class FileQuit(base_uicommand.UICommand):
    """Action for quitting the application."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Quit\tCtrl+Q"),
            help_text=help.file_quit,
            icon_id="nuvola_actions_application-exit",
            id=wx.ID_EXIT,
            *args,
            **kwargs
        )

    def do_command(self, event):
        # Later, so the tray popup menu can finish and release its
        # resources before quit_application() destroys the tray icon.
        # Without this, Windows crashes (segfault) because PopupMenu()
        # is modal and the tray icon is destroyed while the menu is
        # active.
        patterns.later.soon(
            self.main_window(), self.main_window().Close, force=True
        )


class EditUndo(base_uicommand.UICommand):
    """Action for undoing the previous user action."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=self._undo_menu_text(),
            help_text=help.edit_undo,
            icon_id="nuvola_actions_edit-undo",
            id=wx.ID_UNDO,
            *args,
            **kwargs
        )
        self.register_observer(
            self._on_history_changed,
            event_type="commandhistory.changed",
            event_source=patterns.CommandHistory(),
        )

    @staticmethod
    def _undo_menu_text():
        return "%s\tCtrl+Z" % patterns.CommandHistory().undostr(_("&Undo"))

    def _on_history_changed(self, event=None):
        self.update_menu_text(self._undo_menu_text())
        if self.toolbar:
            self.toolbar.EnableTool(
                self.id, bool(patterns.CommandHistory().has_history())
            )
            self.toolbar.Refresh(False)

    def do_command(self, event):
        window_with_focus = wx.Window.FindFocus()
        if isinstance(window_with_focus, _TEXT_FIELDS):
            textundo.undo(window_with_focus)
        else:
            patterns.CommandHistory().undo()

    def enabled(self, event):
        # A text field takes the key for its own history; never
        # disabled by one, as a disabled menu item blocks its shortcut
        # until the menu opens again (docs/MENUS.md, Keyboard
        # Shortcuts)
        if isinstance(wx.Window.FindFocus(), _TEXT_FIELDS):
            return True
        return bool(patterns.CommandHistory().has_history())


class EditRedo(base_uicommand.UICommand):
    """Action for redoing the last undone user action."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=self._redo_menu_text(),
            help_text=help.edit_redo,
            icon_id="nuvola_actions_edit-redo",
            id=wx.ID_REDO,
            *args,
            **kwargs
        )
        self.register_observer(
            self._on_history_changed,
            event_type="commandhistory.changed",
            event_source=patterns.CommandHistory(),
        )

    @staticmethod
    def _redo_menu_text():
        return "%s\tCtrl+Y" % patterns.CommandHistory().redostr(_("&Redo"))

    def _on_history_changed(self, event=None):
        self.update_menu_text(self._redo_menu_text())
        if self.toolbar:
            self.toolbar.EnableTool(
                self.id, bool(patterns.CommandHistory().has_future())
            )
            self.toolbar.Refresh(False)

    def do_command(self, event):
        window_with_focus = wx.Window.FindFocus()
        if isinstance(window_with_focus, _TEXT_FIELDS):
            textundo.redo(window_with_focus)
        else:
            patterns.CommandHistory().redo()

    def enabled(self, event):
        # A text field takes the key for its own history; never
        # disabled by one, as a disabled menu item blocks its shortcut
        # until the menu opens again (docs/MENUS.md, Keyboard
        # Shortcuts)
        if isinstance(wx.Window.FindFocus(), _TEXT_FIELDS):
            return True
        return bool(patterns.CommandHistory().has_future())


class EditCut(ViewerCommand):
    """Action for cutting the currently selected item(s) to the
    clipboard."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Cu&t\tCtrl+X"),
            help_text=help.edit_cut,
            icon_id="nuvola_actions_edit-cut",
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._selection_sync = _SelectionSync(self.viewer, self)

    def do_command(self, event):
        window_with_focus = wx.Window.FindFocus()
        if isinstance(window_with_focus, _TEXT_FIELDS):
            window_with_focus.Cut()
        else:
            cut_command = self.viewer.cut_item_command()
            cut_command.do()

    def enabled(self, event):
        return self.viewer.has_selection


class EditCopy(ViewerCommand):
    """Action for copying the currently selected item(s) to the
    clipboard."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Copy\tCtrl+C"),
            help_text=help.edit_copy,
            icon_id="nuvola_actions_edit-copy",
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._selection_sync = _SelectionSync(self.viewer, self)

    def do_command(self, event):
        window_with_focus = wx.Window.FindFocus()
        if isinstance(window_with_focus, _TEXT_FIELDS):
            window_with_focus.Copy()
        elif isinstance(window_with_focus, widgets.HtmlWindow):
            window_with_focus.copy_selection()
        else:
            copy_command = command.CopyCommand(
                self.viewer.presentation(), self.viewer.curselection()
            )
            copy_command.do()

    def enabled(self, event):
        # The About box and the like, on macOS under the main menu:
        # never disabled there, as in EditUndo.enabled()
        if isinstance(wx.Window.FindFocus(), widgets.HtmlWindow):
            return True
        return self.viewer.has_selection


class EditPaste(ViewerCommand):
    """Action for pasting the item(s) in the clipboard into the current
    viewer's presentation."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Paste\tCtrl+V"),
            help_text=help.edit_paste,
            icon_id="nuvola_actions_edit-paste",
            id=wx.ID_PASTE,
            *args,
            **kwargs
        )

    def do_command(self, event):
        window_with_focus = wx.Window.FindFocus()
        if isinstance(window_with_focus, _TEXT_FIELDS):
            window_with_focus.Paste()
        else:
            # Use viewer's paste_item_command if available
            viewer = self.viewer
            # If no viewer set, try to find one from the focused window
            # hierarchy
            if viewer is None:
                viewer = self._find_viewer_from_focus(window_with_focus)
            if viewer is not None:
                paste_command = viewer.paste_item_command()
            else:
                paste_command = command.PasteCommand()
            if paste_command:
                paste_command.do()

    def _find_viewer_from_focus(self, window):
        """Walk up the window hierarchy to find a viewer with
        paste_item_command.

        This is needed when paste is triggered from menus that don't
        have a viewer reference, but the focused window is inside a
        viewer."""
        while window is not None:
            if hasattr(window, "paste_item_command"):
                return window
            window = window.GetParent()
        return None

    def enabled(self, event):
        window_with_focus = wx.Window.FindFocus()
        if isinstance(window_with_focus, _TEXT_FIELDS):
            return window_with_focus.CanPaste()
        else:
            clipboard = command.Clipboard()
            if not clipboard:
                return False
            if not super().enabled(event):
                return False
            # Check if clipboard contents are compatible with viewer
            if self.viewer and hasattr(
                self.viewer, "get_supported_paste_types"
            ):
                supported_types = self.viewer.get_supported_paste_types()
                if supported_types:
                    items = clipboard.peek()
                    for item in items:
                        if not isinstance(item, supported_types):
                            return False
            return True


class EditPasteAsSubItem(_KindLabelMixin, ViewerCommand):
    """Action for pasting the item(s) in the clipboard into the current
    taskfile, as a subitem of the currently selected item."""

    shortcut = "\tShift+Ctrl+V"
    default_menu_text = _("P&aste as subitem") + shortcut
    kind_labels = {
        "tasks": _("P&aste as subtask") + shortcut,
        "notes": _("P&aste as subnote") + shortcut,
        "categories": _("P&aste as subcategory") + shortcut,
    }

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=self.default_menu_text,
            help_text=help.edit_paste_as_subitem,
            icon_id="taskcoach_actions_paste_subitem",
            *args,
            **kwargs
        )

    def do_command(self, event):
        viewer = self.viewer
        if viewer is None:
            window_with_focus = wx.Window.FindFocus()
            viewer = self._find_viewer_from_focus(window_with_focus)
        if viewer is not None and hasattr(viewer, "paste_as_sub_item_command"):
            parents = viewer.curselection()
            paste_command = viewer.paste_as_sub_item_command()
        else:
            parents = self.viewer.curselection() if self.viewer else []
            paste_command = command.PasteAsSubItemCommand(items=parents)
        if paste_command:
            paste_command.do()
            if viewer is not None and hasattr(viewer, "settings_section"):
                for parent in parents:
                    parent.expand(True, context=viewer.settings_section())

    def _find_viewer_from_focus(self, window):
        """Walk up the window hierarchy to find a viewer with
        paste_as_sub_item_command."""
        while window is not None:
            if hasattr(window, "paste_as_sub_item_command"):
                return window
            window = window.GetParent()
        return None

    def enabled(self, event):
        selection = self.viewer.curselection()
        if not (selection and command.Clipboard()):
            return False
        target_class = selection[0].__class__
        pasted_classes = [
            item.__class__ for item in command.Clipboard().peek()
        ]
        return self._target_and_pasted_are_equal(
            target_class, pasted_classes
        ) or self._target_is_task_and_pasted_is_effort(
            target_class, pasted_classes
        )

    @classmethod
    def _target_is_task_and_pasted_is_effort(
        cls, target_class, pasted_classes
    ):
        """Return whether the target class is a task and the pasted
        classes are all effort."""
        if target_class != task.Task:
            return False
        return cls._target_and_pasted_are_equal(effort.Effort, pasted_classes)

    @staticmethod
    def _target_and_pasted_are_equal(target_class, pasted_classes):
        """Return whether target_class and pasted_classes are all
        equal."""
        for pasted_class in pasted_classes:
            if pasted_class != target_class:
                return False
        return True


class EditPreferences(base_uicommand.UICommand):
    """Action for bringing up the preferences dialog."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Preferences...\tAlt+P"),
            help_text=help.edit_preferences,
            icon_id="nuvola_actions_configure",
            id=wx.ID_PREFERENCES,
            *args,
            **kwargs
        )

    def do_command(self, event, show=True):
        editor = dialog.preferences.Preferences(
            parent=self.main_window(), title=_("Preferences")
        )
        editor.Show(show=show)


class EditToolBarPerspective(base_uicommand.UICommand):
    """Action for editing a customizable toolbar"""

    def __init__(self, toolbar, editor_class, *args, **kwargs):
        self.__toolbar = toolbar
        self.__editor_class = editor_class
        super().__init__(
            help_text=_("Customize toolbar"),
            icon_id="nuvola_apps_preferences-system-session-services",
            menu_text=_("Customize"),
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.__editor_class(
            self.__toolbar,
            self.main_window(),
            _("Customize toolbar"),
        ).ShowModal()


class SelectAll(ViewerCommand):
    """Action for selecting all items in a viewer."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Select &All\tCtrl+A"),
            help_text=help.edit_select_all,
            icon_id="taskcoach_actions_checkall",
            id=wx.ID_SELECTALL,
            *args,
            **kwargs
        )

    def do_command(self, event):
        window_with_focus = wx.Window.FindFocus()
        if self._is_text_ctrl(window_with_focus):
            window_with_focus.SetSelection(-1, -1)  # Select all text
        else:
            self.viewer.select_all()

    def enabled(self, event):
        return True

    @staticmethod
    def _is_text_ctrl(window):
        """Return whether the window is a text control."""
        return isinstance(window, _TEXT_FIELDS) or isinstance(
            window, hypertreelist.EditCtrl
        )


class ClearSelection(ViewerCommand):
    """Action for deselecting all items in a viewer."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Deselect All\tCtrl+Shift+A"),
            help_text=help.edit_deselect_all,
            icon_id="taskcoach_actions_uncheckall",
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._selection_sync = _SelectionSync(self.viewer, self)

    def enabled(self, event):
        return self.viewer.has_selection

    def do_command(self, event):
        self.viewer.clear_selection()


class ResetFilter(ViewerCommand):
    """Action for resetting all filters so that all items in all viewers
    become visible."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Clear all filters\tShift-Ctrl-R"),
            help_text=help.reset_filter,
            icon_id="taskcoach_actions_viewalltasks",
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self.register_observer(
            self._on_filter_change,
            event_type=base.filter.Filter.filter_change_event_type(),
        )

    def _on_filter_change(self, event):
        self.toolbar.EnableTool(self.id, self.enabled(None))
        self.toolbar.Refresh(False)

    def do_command(self, event):
        self.viewer.reset_filter()

    def enabled(self, event):
        return self.viewer.has_filter()


class ResetCategoryFilter(CategoriesCommand):
    """Action for resetting all category filters so that items are no
    longer hidden if the don't belong to a certain category."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Reset all categories\tCtrl-R"),
            help_text=help.reset_category_filter,
            *args,
            **kwargs
        )

    def enabled(self, event):
        return self.categories.has_category_filters

    def do_command(self, event):
        self.categories.reset_all_filtered_categories()


class ToggleCategoryFilter(base_uicommand.UICommand):
    """Action for toggling filtering on a specific category."""

    def __init__(self, *args, **kwargs):
        self.category = kwargs.pop("category")
        subject = self.category.subject()
        # Would like to use wx.ITEM_RADIO for mutually exclusive
        # categories, but a menu with radio items always has to have at
        # least of the items checked, while we allow none of the
        # mutually exclusive categories to be checked. Dynamically
        # changing between wx.ITEM_CHECK and wx.ITEM_RADIO would be a
        # work-around in theory, using wx.ITEM_CHECK when none of the
        # mutually exclusive categories is checked and wx.ITEM_RADIO
        # otherwise, but dynamically changing the type of menu items
        # isn't possible. Hence, we use wx.ITEM_CHECK, even for mutual
        # exclusive categories.
        kind = wx.ITEM_CHECK
        super().__init__(
            menu_text="&" + subject.replace("&", "&&"),
            help_text=_("Show/hide items belonging to %s") % subject,
            kind=kind,
            *args,
            **kwargs
        )

    def checked(self):
        return self.category.is_filtered()

    def do_command(self, event):
        self.category.set_filtered(event.IsChecked())


class ViewViewer(ViewerCommand):
    """Action for opening a new viewer of a specific class."""

    def __init__(self, *args, **kwargs):
        self.task_file = kwargs.pop("task_file")
        self.viewer_class = kwargs.pop("viewer_class")
        kwargs.setdefault("icon_id", self.viewer_class.default_bitmap)
        super().__init__(*args, **kwargs)

    def do_command(self, event):
        from taskcoachlib.gui import viewer

        viewer.AddOneViewer(self.viewer, self.task_file, self.viewer_class)
        self.increase_viewer_count()

    def increase_viewer_count(self):
        """Increase the viewer count for the viewer class this command
        is opening and store the viewer count in the settings."""
        setting = self.viewer_class.__name__.lower() + "count"
        settings.set("view", setting, settings.get("view", setting) + 1)


class ViewEffortViewerForSelectedTask(ViewerCommand):
    def __init__(self, *args, **kwargs):
        from taskcoachlib.gui import viewer

        self.viewer_class = viewer.EffortViewerForSelectedTasks
        self.task_file = kwargs.pop("task_file")
        kwargs["icon_id"] = viewer.EffortViewer.default_bitmap
        super().__init__(*args, **kwargs)

    def do_command(self, event):
        from taskcoachlib.gui import viewer

        viewer.AddOneViewer(self.viewer, self.task_file, self.viewer_class)


class RenameViewer(ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Rename viewer..."),
            help_text=_("Rename the selected viewer"),
            *args,
            **kwargs
        )

    def do_command(self, event):
        active_viewer = self.viewer.active_viewer()
        viewer_name_dialog = wx.TextEntryDialog(
            self.main_window(),
            _("New title for the viewer:"),
            _("Rename viewer"),
            active_viewer.title(),
        )
        wxhelper.keep_placement_at_first_show(viewer_name_dialog)
        if viewer_name_dialog.ShowModal() == wx.ID_OK:
            active_viewer.set_title(viewer_name_dialog.GetValue())
        viewer_name_dialog.Destroy()

    def enabled(self, event):
        return bool(self.viewer.active_viewer())


class ActivateViewer(ViewerCommand):
    def __init__(self, *args, **kwargs):
        self.direction = kwargs.pop("forward")
        super().__init__(*args, **kwargs)

    def do_command(self, event):
        self.viewer.advance_selection(self.direction)

    def enabled(self, event):
        return self.viewer.container_widget.viewer_count() > 1


class HideCurrentColumn(ViewerCommand):
    """Hide the column whose header was right-clicked: the column menu
    records it when it opens, before the pointer moves onto the menu."""

    def __init__(self, *args, **kwargs):
        self.__menu = kwargs.pop("menu")
        super().__init__(
            menu_text=_("&Hide this column"),
            help_text=_("Hide the selected column"),
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.viewer.hide_column(self.__menu.column_index)

    def enabled(self, event):
        return self.viewer.is_hideable_column(self.__menu.column_index)


class ViewColumn(ViewerCommand, settings_uicommand.UICheckCommand):

    def is_setting_checked(self):
        return self.viewer.is_visible_column_by_name(self.setting)

    def do_command(self, event):
        self.viewer.show_column_by_name(self.setting, event.IsChecked())


class ViewColumns(ViewerCommand, settings_uicommand.UICheckCommand):

    def is_setting_checked(self):
        for column_name in self.setting:
            if not self.viewer.is_visible_column_by_name(column_name):
                return False
        return True

    def do_command(self, event):
        show = event.IsChecked()
        for column_name in self.setting:
            self.viewer.show_column_by_name(column_name, show)


class _ViewSettingsSync:
    """Syncs a toolbar button's state with viewer settings changes.
    Sets initial state on construction, then listens for changes."""

    def __init__(self, viewer, button):
        self._button = button
        button.toolbar.EnableTool(button.id, button.enabled(None))
        viewer.register_observer(
            self._on_view_settings_changed,
            event_type=viewer.view_settings_changed_event_type(),
            event_source=viewer,
        )

    def _on_view_settings_changed(self, event):
        cmd = self._button
        cmd.toolbar.EnableTool(cmd.id, cmd.enabled(None))
        cmd.toolbar.Refresh(False)


class _SelectionSync:
    """Syncs a toolbar button's enabled state with the viewer's
    selection. Sets initial state on construction, then listens for
    changes."""

    def __init__(self, viewer, button):
        self._button = button
        button.toolbar.EnableTool(button.id, button.enabled(None))
        viewer.register_observer(
            self._on_selection_changed,
            event_type=viewer.selection_changed_event_type(),
            event_source=viewer,
        )

    def _on_selection_changed(self, event):
        cmd = self._button
        cmd.toolbar.EnableTool(cmd.id, cmd.enabled(None))
        cmd.toolbar.Refresh(False)


class _TrackingSync(_SelectionSync):
    """Also follows tracking: a start or a stop changes what Start and
    Stop selected can do for the same selection."""

    def __init__(self, viewer, button):
        super().__init__(viewer, button)
        viewer.register_observer(
            self._on_tracking_changed,
            event_type=effort.Effort.tracking_changed_event_type(),
        )

    def _on_tracking_changed(self, event):
        self._on_selection_changed(event)


class _StatusSync(_SelectionSync):
    """Also follows the tasks' statuses, which decide what the Mark task
    buttons can do for the same selection. One call for all the changes
    of an event: a parent completed completes its subtasks."""

    def __init__(self, viewer, button):
        super().__init__(viewer, button)
        self._pending = False
        viewer.register_observer(
            self._on_status_changed,
            event_type=task.Task.status_changed_event_type(),
        )

    def _on_status_changed(self, event):
        if not self._pending:
            self._pending = True
            patterns.later.soon(self._button.toolbar, self._sync)

    def _sync(self):
        self._pending = False
        self._on_selection_changed(None)


class ViewExpandAll(ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            icon_id="taskcoach_actions_tree_expand_all",
            menu_text=_("&Expand all\tShift+Ctrl+E"),
            help_text=help.view_expand_all,
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._tree_mode_sync = _ViewSettingsSync(self.viewer, self)

    def enabled(self, event):
        return self.viewer.is_tree_viewer()

    def do_command(self, event):
        self.viewer.expand_all()


class ViewCollapseAll(ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            icon_id="taskcoach_actions_tree_collapse_all",
            menu_text=_("Co&llapse all\tShift+Ctrl+C"),
            help_text=help.view_collapse_all,
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._tree_mode_sync = _ViewSettingsSync(self.viewer, self)

    def enabled(self, event):
        return self.viewer.is_tree_viewer()

    def do_command(self, event):
        self.viewer.collapse_all()


class ViewerSortByCommand(ViewerCommand, settings_uicommand.UIRadioCommand):

    def is_setting_checked(self):
        return self.viewer.is_sorted_by(self.value)

    def do_command(self, event):
        self.viewer.sort_by(self.value)


class ViewerSortOrderCommand(ViewerCommand, settings_uicommand.UICheckCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Ascending"),
            help_text=_("Sort ascending (checked) or descending (unchecked)"),
            *args,
            **kwargs
        )

    def is_setting_checked(self):
        return self.viewer.is_sort_order_ascending()

    def do_command(self, event):
        self.viewer.set_sort_order_ascending(event.IsChecked())


class ViewerSortCaseSensitive(
    ViewerCommand, settings_uicommand.UICheckCommand
):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Sort &case sensitive"),
            help_text=_(
                "When comparing text, sorting is case sensitive "
                "(checked) or insensitive (unchecked)"
            ),
            *args,
            **kwargs
        )

    def is_setting_checked(self):
        return self.viewer.is_sort_case_sensitive()

    def do_command(self, event):
        self.viewer.set_sort_case_sensitive(event.IsChecked())


class ViewerSortByTaskStatusFirst(
    ViewerCommand, settings_uicommand.UICheckCommand
):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Sort by status &first"),
            help_text=_(
                "Sort tasks by status (active/inactive/completed) " "first"
            ),
            *args,
            **kwargs
        )

    def is_setting_checked(self):
        return self.viewer.is_sort_by_task_status_first()

    def do_command(self, event):
        self.viewer.set_sort_by_task_status_first(event.IsChecked())


class ViewerHideTasks(ViewerCommand, settings_uicommand.UICheckCommand):
    def __init__(self, task_status, *args, **kwargs):
        self.__task_status = task_status
        super().__init__(
            menu_text=task_status.hide_menu_text,
            help_text=task_status.hide_help_text,
            icon_id="synthetic_hide_%s" % task_status.status_string,
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self.toolbar.ToggleTool(self.id, self.checked())
        self.register_observer(
            self._on_filter_change,
            event_type=base.filter.Filter.filter_change_event_type(),
        )

    def _on_filter_change(self, event):
        self.toolbar.ToggleTool(self.id, self.checked())
        self.toolbar.Refresh(False)

    def unique_name(self):
        return super().unique_name() + "_" + str(self.__task_status)

    def is_setting_checked(self):
        return self.viewer.is_hiding_task_status(self.__task_status)

    def do_command(self, event):
        if wx.GetKeyState(wx.WXK_SHIFT):
            self.viewer.show_only_task_status(self.__task_status)
        else:
            self.viewer.hide_task_status(self.__task_status, event.IsChecked())


class ViewerHideCompositeTasks(
    ViewerCommand, settings_uicommand.UICheckCommand
):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Hide c&omposite tasks"),
            help_text=_("Show/hide tasks with subtasks in list mode"),
            *args,
            **kwargs
        )

    def is_setting_checked(self):
        return self.viewer.is_hiding_composite_tasks()

    def do_command(self, event):
        self.viewer.hide_composite_tasks(event.IsChecked())

    def enabled(self, event):
        return not self.viewer.is_tree_viewer()


class ToggleAutoScroll(settings_uicommand.UICheckCommand):
    """Global toggle: automatically scroll/center the selected item
    when list content changes. When off, views never scroll by
    themselves."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Auto-scroll to selection"),
            help_text=_(
                "Keep the selected item centered when the list changes"
            ),
            icon_id="oxygen_actions_align-vertical-center",
            setting="autoscrollselection",
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self.toolbar.ToggleTool(self.id, self.checked())
        # Keep all toolbar instances (viewer and main window) in sync
        # when the setting changes from any of them or from the menu.
        self.register_observer(
            self._on_setting_change,
            event_type="view.autoscrollselection",
        )

    def _on_setting_change(self, event=None):
        self.toolbar.ToggleTool(self.id, self.checked())
        self.toolbar.Refresh(False)


class EditInPlace(ViewerCommand):
    """Edit the right-clicked cell in the list itself; shown while
    editing in place is on
    (docs/LIST_MANAGEMENT.md#in-place-editing)."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Edit in &place\tF2"),
            help_text=_("Edit this cell in the list itself"),
            *args,
            **kwargs
        )

    def visible(self):
        return settings.feature.in_place_editing and hasattr(
            self.viewer.widget, "edit_clicked_cell"
        )

    def enabled(self, event):
        return self.viewer.widget.can_edit_clicked_cell()

    def do_command(self, event):
        self.viewer.widget.edit_clicked_cell()


class Edit(ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Edit...\tRETURN"),
            help_text=_("Edit the selected item(s)"),
            icon_id="nuvola_actions_edit",
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._selection_sync = _SelectionSync(self.viewer, self)

    def do_command(self, event, show=True):
        window_with_focus = wx.Window.FindFocus()
        edit_ctrl = self._find_edit_ctrl(window_with_focus)
        if edit_ctrl:
            edit_ctrl.AcceptChanges()
            if edit_ctrl:
                edit_ctrl.Finish()
            return
        try:
            column_name = event.column_name
        except AttributeError:
            column_name = ""
        # curselection() always queries widget fresh (SSOT principle)
        items = self.viewer.curselection()
        editor = self.viewer.edit_item_dialog(items, self.icon_id, column_name)
        if len(items) > 1:
            # Use modal dialog for multi-item editing to prevent
            # selection changes while editing
            editor.ShowModal()
        else:
            editor.Show(show)

    def enabled(self, event):
        return self.viewer.has_selection

    def _find_edit_ctrl(self, window):
        while window:
            if isinstance(window, hypertreelist.EditCtrl):
                break
            window = window.GetParent()
        return window


class EditTrackedTasks(TaskListCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Edit &tracked task...\tShift-Alt-T"),
            help_text=_("Edit the currently tracked task(s)"),
            icon_id="nuvola_actions_edit",
            *args,
            **kwargs
        )

    def do_command(self, event, show=True):
        edit_task_dialog = dialog.editor.TaskEditor(
            self.main_window(),
            self.task_list.tasks_being_tracked(),
            self.task_list,
            self.main_window().task_file,
            icon_id=self.icon_id,
        )
        edit_task_dialog.Show(show)
        return edit_task_dialog  # for testing purposes

    def enabled(self, event):
        return any(self.task_list.tasks_being_tracked())


class Delete(ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Delete\tCtrl+DEL"),
            help_text=_("Delete the selected item(s)"),
            icon_id="nuvola_actions_edit-delete",
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._selection_sync = _SelectionSync(self.viewer, self)

    def enabled(self, event):
        return self.viewer.has_selection

    def do_command(self, event):
        window_with_focus = wx.Window.FindFocus()
        if self._window_is_text_ctrl(window_with_focus):
            # Simulate Delete key press
            from_index, to_index = window_with_focus.GetSelection()
            if from_index == to_index:
                pos = window_with_focus.GetInsertionPoint()
                from_index, to_index = pos, pos + 1
            window_with_focus.Remove(from_index, to_index)
        else:
            # Check if we're deleting categories that have assigned
            # objects
            selected_items = self.viewer.curselection()
            if selected_items and isinstance(
                selected_items[0], category.Category
            ):
                assigned_objects = self._get_assigned_objects(selected_items)
                if assigned_objects:
                    self._show_category_in_use_dialog(assigned_objects)
                    return
            delete_command = self.viewer.delete_item_command()
            delete_command.do()

    def _get_assigned_objects(self, categories):
        """Collect all objects in the file assigned to the given
        categories and their subcategories."""
        in_file = self.viewer.task_file.categorizables()
        all_assigned = {}
        for cat in categories:
            all_categories = [cat] + list(cat.children(recursive=True))
            for c in all_categories:
                categorizables = c.members() & in_file
                if categorizables:
                    all_assigned[c] = list(categorizables)
        return all_assigned

    @staticmethod
    def _get_object_display_path(obj, owners):
        """The item after its owners, from the top: "[Task] Garden ->
        [Attachment] plan -> [Note] Tools"."""

        def label(item):
            if isinstance(item, attachment.Attachment):
                return "[Attachment] %s" % item.subject()
            return "[%s] %s" % (
                item.__class__.__name__,
                item.subject(recursive=True),
            )

        return " -> ".join(label(each) for each in owners.get(obj, []) + [obj])

    def _show_category_in_use_dialog(self, assigned_objects):
        """Show a scrollable dialog listing all objects that prevent
        category deletion."""
        lines = []
        task_file = self.main_window().task_file
        owners = task_file.owner_chains()

        for cat, objects in assigned_objects.items():
            cat_name = cat.subject(recursive=True)
            lines.append(_("Category: %s") % cat_name)
            for obj in sorted(
                objects, key=lambda x: x.subject(recursive=True)
            ):
                display_path = self._get_object_display_path(obj, owners)
                lines.append("  - %s" % display_path)
            lines.append("")

        dlg = wx.Dialog(
            self.main_window(),
            title=_("Cannot Delete - Category In Use"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )

        sizer = wx.BoxSizer(wx.VERTICAL)

        header_text = wx.StaticText(
            dlg,
            label=_(
                "Cannot delete the selected category/categories "
                "because they have assigned objects:"
            ),
        )
        sizer.Add(header_text, 0, wx.ALL | wx.ALIGN_CENTER_HORIZONTAL, 10)

        text_ctrl = widgets.read_only_text(
            dlg, "\n".join(lines), multiline=True
        )
        text_ctrl.SetInitialSize((600, 400))
        sizer.Add(text_ctrl, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)

        footer_text = wx.StaticText(
            dlg,
            label=_(
                "Please remove these assignments before deleting "
                "the category."
            ),
        )
        sizer.Add(footer_text, 0, wx.ALL | wx.ALIGN_CENTER_HORIZONTAL, 10)

        ok_btn = wx.Button(dlg, wx.ID_OK, _("OK"))
        ok_btn.SetDefault()
        sizer.Add(ok_btn, 0, wx.ALIGN_CENTER | wx.BOTTOM, 10)

        dlg.SetSizer(sizer)
        dlg.Fit()
        wxhelper.centre_on_parent(dlg)
        # Not the list: a cursor there looks like it can be typed in
        ok_btn.SetFocus()
        dlg.ShowModal()
        dlg.Destroy()

    @staticmethod
    def _window_is_text_ctrl(window):
        return isinstance(window, _TEXT_FIELDS) or isinstance(
            window, hypertreelist.EditCtrl
        )


class TaskNew(TaskListCommand):
    def __init__(self, *args, **kwargs):
        self.task_keywords = kwargs.pop("task_keywords", dict())
        task_list = kwargs["task_list"]
        if "menu_text" not in kwargs:  # Provide for subclassing
            kwargs["menu_text"] = task_list.new_item_menu_text
            kwargs["help_text"] = task_list.new_item_help_text
        super().__init__(
            icon_id="nuvola_actions_document-new", *args, **kwargs
        )

    def same_window_key(self):
        # A calendar slot's new task is another window than the next's
        keywords = sorted(
            (name, repr(value)) for name, value in self.task_keywords.items()
        )
        return super().same_window_key() + tuple(keywords)

    def do_command(self, event, show=True):
        kwargs = self.task_keywords.copy()
        if self.__should_preset_planned_start_date_time():
            kwargs["planned_start_date_time"] = (
                task.Task.suggested_planned_start_date_time()
            )
        if self.__should_preset_due_date_time():
            kwargs["due_date_time"] = task.Task.suggested_due_date_time()
        if self.__should_preset_actual_start_date_time():
            kwargs["actual_start_date_time"] = (
                task.Task.suggested_actual_start_date_time()
            )
        if self.__should_preset_reminder_date_time():
            kwargs["reminder"] = task.Task.suggested_reminder_date_time()
        new_task_command = command.NewTaskCommand(
            self.task_list,
            categories=self.categories_for_the_new_task(),
            prerequisites=self.prerequisites_for_the_new_task(),
            dependencies=self.dependencies_for_the_new_task(),
            **kwargs
        )
        new_task_command.do()
        new_task_dialog = dialog.editor.TaskEditor(
            self.main_window(),
            new_task_command.items,
            self.task_list,
            self.main_window().task_file,
            icon_id=self.icon_id,
            items_are_new=True,
        )
        new_task_dialog.Show(show)
        return new_task_dialog  # for testing purposes

    def categories_for_the_new_task(self):
        return self.main_window().task_file.categories().filtered_categories()

    def prerequisites_for_the_new_task(self):
        return []

    def dependencies_for_the_new_task(self):
        return []

    def __should_preset_planned_start_date_time(self):
        return (
            "planned_start_date_time" not in self.task_keywords
            and settings.view.defaultplannedstartdatetime.startswith("preset")
        )

    def __should_preset_due_date_time(self):
        return (
            "due_date_time" not in self.task_keywords
            and settings.view.defaultduedatetime.startswith("preset")
        )

    def __should_preset_actual_start_date_time(self):
        return (
            "actual_start_date_time" not in self.task_keywords
            and settings.view.defaultactualstartdatetime.startswith("preset")
        )

    def __should_preset_reminder_date_time(self):
        return (
            "reminder" not in self.task_keywords
            and settings.view.defaultreminderdatetime.startswith("preset")
        )


class TaskNewFromTemplate(TaskNew):
    def __init__(self, filename, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.__filename = filename
        template_task = self.__read_template()
        self.menu_text = "&" + template_task.subject().replace("&", "&&")

    def __read_template(self):
        with open(self.__filename, "r", encoding="utf-8") as template_file:
            return persistence.TemplateXMLReader(template_file).read()

    def same_window_key(self):
        # Another template's new task is another window
        return super().same_window_key() + (self.__filename,)

    def do_command(self, event, show=True):
        # The task template is read every time because it's the
        # TemplateXMLReader that evaluates dynamic values (Now()
        # should be evaluated at task creation for instance).
        template_task = self.__read_template()
        kwargs = template_task.__getcopystate__()
        kwargs["categories"] = self.categories_for_the_new_task()
        new_task_command = command.NewTaskCommand(self.task_list, **kwargs)
        new_task_command.do()
        new_task_dialog = dialog.editor.TaskEditor(
            self.main_window(),
            new_task_command.items,
            self.task_list,
            self.main_window().task_file,
            icon_id=self.icon_id,
            items_are_new=True,
        )
        new_task_dialog.Show(show)
        return new_task_dialog  # for testing purposes


class TaskNewFromTemplateButton(
    mixin_uicommand.PopupButtonMixin, TaskListCommand
):
    def create_popup_menu(self):
        from taskcoachlib.gui import menu

        return menu.TaskTemplateMenu(self.main_window(), self.task_list)

    def get_menu_text(self):
        return _("New task from &template")

    def get_help_text(self):
        return _("Create a new task from a template")


class NewTaskWithSelectedCategories(TaskNew, ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("New task with selected &categories..."),
            help_text=_(
                "Insert a new task with the selected categories checked"
            ),
            *args,
            **kwargs
        )

    def enabled(self, event):
        return super().enabled(event) and bool(self.viewer.curselection())

    def categories_for_the_new_task(self):
        return self.viewer.curselection()


class NewTaskWithSelectedTasksAsPrerequisites(TaskNew, ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("New task with selected tasks as &prerequisites..."),
            help_text=_(
                "Insert a new task with the selected tasks as prerequisite "
                "tasks"
            ),
            *args,
            **kwargs
        )

    def enabled(self, event):
        return self.viewer.has_selection and self.viewer.is_task

    def prerequisites_for_the_new_task(self):
        return self.viewer.curselection()


class NewTaskWithSelectedTasksAsDependencies(TaskNew, ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("New task with selected tasks as &dependents..."),
            help_text=_(
                "Insert a new task with the selected tasks as dependent tasks"
            ),
            *args,
            **kwargs
        )

    def enabled(self, event):
        return self.viewer.has_selection and self.viewer.is_task

    def dependencies_for_the_new_task(self):
        return self.viewer.curselection()


class NewSubItem(_KindLabelMixin, ViewerCommand):
    shortcut = (
        "\tCtrl+INS" if operating_system.is_windows() else "\tShift+Ctrl+N"
    )
    default_menu_text = _("New &subitem...") + shortcut
    kind_labels = {
        "tasks": _("New &subtask...") + shortcut,
        "notes": _("New &subnote...") + shortcut,
        "categories": _("New &subcategory...") + shortcut,
    }

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=self.default_menu_text,
            help_text=_("Insert a new subitem of the selected item"),
            icon_id="taskcoach_actions_newsub",
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._selection_sync = _SelectionSync(self.viewer, self)

    def do_command(self, event, show=True):
        self.viewer.new_sub_item_dialog(icon_id=self.icon_id).Show(show)

    def enabled(self, event):
        v = self.viewer
        return v.has_selection and (v.is_task or v.is_note or v.is_category)


class TaskMarkActive(ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            icon_id=task.active.icon_id(required=True),
            menu_text=_("Mark task &active\tAlt+RETURN"),
            help_text=_("Mark the selected task(s) active"),
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._selection_sync = _StatusSync(self.viewer, self)

    def do_command(self, event):
        command.MarkActiveCommand(
            self.viewer.presentation(), self.viewer.curselection()
        ).do()

    def enabled(self, event):
        selection = self.viewer.curselection()
        return (
            bool(selection)
            and self.viewer.is_task
            and any(
                t.actual_start_date_time() > date.Now() or t.completed()
                for t in selection
            )
        )


class TaskMarkInactive(ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            icon_id=task.inactive.icon_id(required=True),
            menu_text=_("Mark task &inactive\tCtrl+Alt+RETURN"),
            help_text=_("Mark the selected task(s) inactive"),
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._selection_sync = _StatusSync(self.viewer, self)

    def do_command(self, event):
        command.MarkInactiveCommand(
            self.viewer.presentation(), self.viewer.curselection()
        ).do()

    def enabled(self, event):
        selection = self.viewer.curselection()
        return (
            bool(selection)
            and self.viewer.is_task
            and any(not t.inactive() and not t.late() for t in selection)
        )


class TaskMarkCompleted(ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            icon_id=task.completed.icon_id(required=True),
            menu_text=_("Mark task &completed\tCtrl+RETURN"),
            help_text=_("Mark the selected task(s) completed"),
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._selection_sync = _StatusSync(self.viewer, self)

    def do_command(self, event):
        mark_completed_command = command.MarkCompletedCommand(
            self.viewer.presentation(), self.viewer.curselection()
        )
        mark_completed_command.do()

    def enabled(self, event):
        selection = self.viewer.curselection()
        return (
            bool(selection)
            and self.viewer.is_task
            and any(not t.completed() for t in selection)
        )


class TaskMaxPriority(TaskListCommand, ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Maximize priority\tShift+Ctrl+I"),
            help_text=help.task_max_priority,
            icon_id="nuvola_actions_arrow-up-double",
            *args,
            **kwargs
        )

    def enabled(self, event):
        return self.viewer.has_selection and self.viewer.is_task

    def do_command(self, event):
        max_priority = command.MaxPriorityCommand(
            self.task_list, self.viewer.curselection()
        )
        max_priority.do()


class TaskMinPriority(TaskListCommand, ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Minimize priority\tShift+Ctrl+D"),
            help_text=help.task_min_priority,
            icon_id="nuvola_actions_arrow-down-double",
            *args,
            **kwargs
        )

    def enabled(self, event):
        return self.viewer.has_selection and self.viewer.is_task

    def do_command(self, event):
        min_priority = command.MinPriorityCommand(
            self.task_list, self.viewer.curselection()
        )
        min_priority.do()


class TaskPriorityParentMenu(ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Priority"),
            help_text=_("Change the priority of the selected task(s)"),
            icon_id="nuvola_actions_arrow-up",
            *args,
            **kwargs
        )

    def enabled(self, event):
        return self.viewer.has_selection and self.viewer.is_task

    def do_command(self, event):
        pass


class TaskIncPriority(TaskListCommand, ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Increase priority\tCtrl+I"),
            help_text=help.task_increase_priority,
            icon_id="nuvola_actions_arrow-up",
            *args,
            **kwargs
        )

    def enabled(self, event):
        return self.viewer.has_selection and self.viewer.is_task

    def do_command(self, event):
        inc_priority = command.IncPriorityCommand(
            self.task_list, self.viewer.curselection()
        )
        inc_priority.do()


class TaskDecPriority(TaskListCommand, ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Decrease priority\tCtrl+D"),
            help_text=help.task_decrease_priority,
            icon_id="nuvola_actions_arrow-down",
            *args,
            **kwargs
        )

    def enabled(self, event):
        return self.viewer.has_selection and self.viewer.is_task

    def do_command(self, event):
        dec_priority = command.DecPriorityCommand(
            self.task_list, self.viewer.curselection()
        )
        dec_priority.do()


class DragAndDropCommand(ViewerCommand):
    def on_command_activate(self, drop_item, drag_items, part, column):
        """Override on_command_activate to be able to accept two items
        instead of one event."""
        self.do_command(
            drop_item,
            drag_items,
            part,
            None if column == -1 else self.viewer.visible_columns()[column],
            column,  # Pass raw column index as drop_column
        )

    def do_command(self, drop_item, drag_items, part, column, drop_column=-1):
        drag_and_drop_command = self.create_command(
            drop_item=drop_item,
            drag_items=drag_items,
            part=part,
            column=column,
            is_tree=self.viewer.is_tree_viewer(),
            drop_column=drop_column,
        )
        if drag_and_drop_command.can_do():
            drag_and_drop_command.do()
            return drag_and_drop_command

    def create_command(
        self, drop_item, drag_items, part, column, is_tree, drop_column=-1
    ):
        raise NotImplementedError


class OrderingDragAndDropCommand(DragAndDropCommand):
    def do_command(self, drop_item, drag_items, part, column, drop_column=-1):
        cmd = super().do_command(
            drop_item, drag_items, part, column, drop_column
        )
        if cmd is not None and cmd.is_ordering():
            sort_command = ViewerSortByCommand(
                viewer=self.viewer, value="ordering"
            )
            sort_command.do_command(None)


class TaskDragAndDrop(OrderingDragAndDropCommand, TaskListCommand):
    def create_command(
        self, drop_item, drag_items, part, column, is_tree, drop_column=-1
    ):
        # Get column name if drop_column is valid
        drop_column_name = None
        if drop_column >= 0:
            visible_cols = self.viewer.visible_columns()
            if drop_column < len(visible_cols):
                drop_column_name = visible_cols[drop_column].name()

        return command.DragAndDropTaskCommand(
            self.task_list,
            drag_items,
            drop=[drop_item],
            part=part,
            column=column,
            is_tree=is_tree,
            drop_column=drop_column,
            drop_column_name=drop_column_name,
        )


class ToggleCategory(ViewerCommand):
    def __init__(self, *args, **kwargs):
        self.category = kwargs.pop("category")
        subject = self.category.subject()
        # Would like to use wx.ITEM_RADIO for mutually exclusive
        # categories, but a menu with radio items always has to have at
        # least of the items checked, while we allow none of the
        # mutually exclusive categories to be checked. Dynamically
        # changing between wx.ITEM_CHECK and wx.ITEM_RADIO would be a
        # work-around in theory, using wx.ITEM_CHECK when none of the
        # mutually exclusive categories is checked and wx.ITEM_RADIO
        # otherwise, but dynamically changing the type of menu items
        # isn't possible. Hence, we use wx.ITEM_CHECK, even for mutual
        # exclusive categories.
        super().__init__(
            menu_text="&" + subject.replace("&", "&&"),
            help_text=_("Toggle %s") % subject,
            kind=wx.ITEM_CHECK,
            *args,
            **kwargs
        )

    def do_command(self, event):
        check = command.ToggleCategoryCommand(
            category=self.category, items=self.viewer.curselection()
        )
        check.do()

    def checked(self):
        selection = self.viewer.curselection()
        if not selection:
            return False
        return all(self.category in item.categories() for item in selection)

    def enabled(self, event):
        selection = self.viewer.curselection()
        if not selection:
            return False
        if not (self.viewer.is_task or self.viewer.is_note):
            return False
        if self.viewer.is_showing_categories():
            return False
        mutual_exclusive_ancestors = [
            ancestor
            for ancestor in self.category.ancestors()
            if ancestor.is_mutual_exclusive()
        ]
        for categorizable in selection:
            for ancestor in mutual_exclusive_ancestors:
                if ancestor not in categorizable.categories():
                    return False
        return True


# For a mail program refusing a new message without recipient: an
# address reserved for examples (RFC 2606) that accepts no mail (null
# MX, RFC 7505), so a message sent to it unchanged bounces at once
# instead of reaching anyone (docs/EMAIL_ATTACHMENTS.md, Decisions 8)
_PLACEHOLDER_RECIPIENT = "recipient@example.com"


class Mail(ViewerCommand):
    def __init__(self, *args, **kwargs):
        menu_text = (
            _("&Mail...\tShift-Ctrl-M")
            if operating_system.is_mac()
            else _("&Mail...\tCtrl-M")
        )
        super().__init__(
            menu_text=menu_text,
            help_text=help.mail_item,
            icon_id="nuvola_apps_email",
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._selection_sync = _SelectionSync(self.viewer, self)

    def enabled(self, event):
        return self.viewer.has_selection

    def do_command(self, event, mail=send_mail, showerror=wx.MessageBox):
        items = self.viewer.curselection()
        subject = self.subject(items)
        body = self.body(items)
        to = self.to(items)
        cc = self.cc(items)
        self.mail(to, cc, subject, body, mail, showerror)

    def subject(self, items):
        assert items
        if len(items) > 2:
            return _("Several things")
        elif len(items) == 2:
            subjects = [item.subject(recursive=True) for item in items]
            return " ".join([subjects[0], _("and"), subjects[1]])
        else:
            return items[0].subject(recursive=True)

    def body(self, items):
        if len(items) > 1:
            body_lines = []
            for item in items:
                body_lines.extend(self._item_to_lines(item))
        else:
            body_lines = items[0].description().splitlines()
        return "\r\n".join(body_lines)

    def to(self, items):
        return self._mail_attr("to", items)

    def cc(self, items):
        return self._mail_attr("cc", items)

    def _mail_attr(self, name, items):
        sets = []
        for item in items:
            sets.append(
                set(
                    [
                        value[len(name) + 1 :]
                        for value in item.custom_attributes("mailto")
                        if value.startswith("%s=" % name)
                    ]
                )
            )
        return reduce(operator.or_, sets)

    def _item_to_lines(self, item):
        lines = []
        subject = item.subject(recursive=True)
        lines.append(subject)
        if item.description():
            lines.extend(item.description().splitlines())
            lines.append("")  # A blank line before the next item
        return lines

    def mail(self, to, cc, subject, body, mail, showerror):
        """Open the mail program with the message; nothing is sent. A
        message without recipient that the mail program refuses opens
        again addressed to the placeholder; any other failure is
        shown."""
        try:
            mail(to, subject, body, cc=cc)
            return
        except Exception as reason:
            error = reason
        if not to:
            try:
                mail(_PLACEHOLDER_RECIPIENT, subject, body, cc=cc)
                return
            except Exception:
                pass  # The first failure tells more
        showerror(
            _("Cannot send email:\n%s") % str(error),
            caption=_("%s mail error") % meta.name,
            style=wx.ICON_ERROR,
        )


class AddNote(ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Add &note...\tCtrl+B"),
            help_text=help.add_note,
            icon_id="nuvola_apps_knotes",
            *args,
            **kwargs
        )

    def enabled(self, event):
        v = self.viewer
        return v.has_selection and (
            v.is_task or v.is_category or v.is_attachment
        )

    def do_command(self, event, show=True):
        add_note_command = command.AddNoteCommand(
            self.viewer.presentation(), self.viewer.curselection()
        )
        add_note_command.do()
        edit_dialog = dialog.editor.NoteEditor(
            self.main_window(),
            add_note_command.items,
            self.viewer.presentation(),
            self.main_window().task_file,
            icon_id=self.icon_id,
        )
        edit_dialog.Show(show)
        return edit_dialog  # for testing purposes


class OpenAllNotes(ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Open all notes...\tShift+Ctrl+B"),
            help_text=help.open_all_notes,
            icon_id="nuvola_actions_edit",
            *args,
            **kwargs
        )

    def enabled(self, event):
        v = self.viewer
        if not v.has_selection:
            return False
        if not (v.is_task or v.is_category or v.is_attachment):
            return False
        return any(item.notes() for item in v.curselection())

    def do_command(self, event):
        for item in self.viewer.curselection():
            for item_note in item.notes():
                edit_dialog = dialog.editor.NoteEditor(
                    self.main_window(),
                    [item_note],
                    self.viewer.presentation(),
                    self.main_window().task_file,
                    icon_id=self.icon_id,
                )
                edit_dialog.Show()


class EffortNew(ViewerCommand, EffortListCommand, TaskListCommand):
    def __init__(self, *args, **kwargs):
        effort_list = kwargs["effort_list"]
        super().__init__(
            icon_id="nuvola_actions_document-new",
            menu_text=effort_list.new_item_menu_text,
            help_text=effort_list.new_item_help_text,
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        if self.viewer:
            self._selection_sync = _SelectionSync(self.viewer, self)

    def enabled(self, event):
        if not self.task_list:
            return False
        # A task view: one task selected (docs/EFFORTS.md, Tracking)
        if self.viewer and self.viewer.is_showing_tasks():
            return len(self.viewer.curselection()) == 1
        return True

    def do_command(self, event, show=True):
        if (
            self.viewer
            and self.viewer.is_showing_tasks()
            and self.viewer.curselection()
        ):
            selected_tasks = self.viewer.curselection()
        elif self.viewer and self.viewer.is_showing_effort():
            selected_efforts = self.viewer.curselection()
            if selected_efforts:
                selected_tasks = [selected_efforts[0].task()]
            else:
                selected_tasks = [
                    self.first_task(self.viewer.domain_objects_to_view())
                ]
        else:
            selected_tasks = [self.first_task(self.task_list)]

        new_effort_command = command.NewEffortCommand(
            self.effort_list, selected_tasks
        )
        new_effort_command.do()
        new_effort_dialog = dialog.editor.EffortEditor(
            self.main_window(),
            new_effort_command.items,
            self.effort_list,
            self.main_window().task_file,
            icon_id=self.icon_id,
        )
        if show:
            new_effort_dialog.Show()
        return new_effort_dialog

    @staticmethod
    def first_task(tasks):
        decorated = [(t.subject(recursive=True), t) for t in tasks]
        decorated.sort()
        return decorated[0][1]


class EffortStart(ViewerCommand, TaskListCommand):
    """UICommand to start tracking effort for the selected task(s)."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            icon_id="nuvola_apps_clock",
            menu_text=_("&Start tracking effort\tCtrl-T"),
            help_text=help.effort_start,
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._selection_sync = _TrackingSync(self.viewer, self)

    def do_command(self, event):
        start = command.StartEffortCommand(
            self.task_list, self.viewer.curselection()
        )
        start.do()

    def enabled(self, event):
        # One selected task (docs/EFFORTS.md, Tracking)
        selection = self.viewer.curselection()
        return (
            len(selection) == 1
            and self.viewer.is_task
            and not selection[0].completed()
            and not selection[0].is_being_tracked()
        )


class EffortStartForEffort(ViewerCommand, TaskListCommand):
    """UICommand to start tracking for the task(s) of selected
    effort(s)."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            icon_id="nuvola_apps_clock",
            menu_text=_("&Start tracking effort"),
            help_text=_(
                "Start tracking effort for the task(s) of the selected "
                "effort(s)"
            ),
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._selection_sync = _TrackingSync(self.viewer, self)

    def do_command(self, event):
        start = command.StartEffortCommand(
            self.task_list, self.trackable_tasks()
        )
        start.do()

    def enabled(self, event):
        # The selected efforts' one task (docs/EFFORTS.md, Tracking)
        selection = self.viewer.curselection()
        return (
            bool(selection)
            and self.viewer.is_effort
            and len({each.task() for each in selection}) == 1
            and bool(self.trackable_tasks())
        )

    def trackable_tasks(self):
        tasks = set([e.task() for e in self.viewer.curselection()])
        return [
            t for t in tasks if not t.completed() and not t.is_being_tracked()
        ]


class EffortStartForTask(TaskListCommand):
    """UICommand to start tracking for a specific task. This command can
    be used to build a menu with separate menu items for all tasks.
    See gui.menu.StartEffortForTaskMenu."""

    def __init__(self, *args, **kwargs):
        self.task = kwargs.pop("task")
        subject = self.task.subject() or _("(No subject)")
        super().__init__(
            # Empty until the master loop's first pass styles the task
            icon_id=self.task.shown_icon_id() or None,
            menu_text="&" + subject.replace("&", "&&"),
            help_text=_("Start tracking effort for %s") % subject,
            *args,
            **kwargs
        )

    def do_command(self, event):
        start = command.StartEffortCommand(self.task_list, [self.task])
        start.do()

    def enabled(self, event):
        return not self.task.is_being_tracked() and not self.task.completed()


class EffortStartButton(mixin_uicommand.PopupButtonMixin, TaskListCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            icon_id="taskcoach_actions_clock_menu_icon",
            menu_text=_("&Start tracking effort"),
            help_text=_(
                "Select a task via the menu and start tracking effort for it"
            ),
            *args,
            **kwargs
        )

    def create_popup_menu(self):
        from taskcoachlib.gui import menu

        return menu.StartEffortForTaskMenu(self.main_window(), self.task_list)


class EffortStop(EffortListCommand, TaskListCommand, ViewerCommand):
    """Stop tracking the selected tasks and efforts, only those; off
    when none of them is tracked (docs/EFFORTS.md, Tracking). Saved
    toolbars find it by this name."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            icon_id="taskcoach_actions_clock_stop_icon",
            menu_text=_("Stop tracking s&elected"),
            help_text=help.effort_stop_selected,
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self._selection_sync = _TrackingSync(self.viewer, self)

    def efforts(self):
        """The tracked efforts of the selected rows: a task's own, an
        effort, or those a row of an effort view adds up."""
        efforts = []
        for item in self.viewer.curselection():
            if isinstance(item, task.Task):
                efforts.extend(item.efforts())
            elif isinstance(item, effort.Effort):
                efforts.append(item)
            elif isinstance(item, effort.BaseCompositeEffort):
                efforts.extend(item)
        tracked = []
        for each in efforts:
            if each.is_being_tracked() and each not in tracked:
                tracked.append(each)
        return tracked

    def enabled(self, event):
        return bool(self.efforts())

    def do_command(self, event):
        efforts = self.efforts()
        if efforts:  # Given none, StopEffortCommand stops all
            command.StopEffortCommand(self.effort_list, efforts).do()


class EffortStopAll(EffortListCommand, TaskListCommand):
    """Stop tracking every tracked task; with none tracked, resume the
    tasks stopped last (docs/EFFORTS.md, Tracking)."""

    stop_menu_text = _("St&op tracking all\tShift+Ctrl+T")
    resume_menu_text = _("&Resume tracking %s\tShift+Ctrl+T")
    resume_help_text = _("Resume tracking effort for the tasks stopped last")

    def __init__(self, *args, **kwargs):
        super().__init__(
            icon_id="taskcoach_actions_clock_resume_icon",
            icon_id2="taskcoach_actions_clock_stop_icon",
            menu_text=self.stop_menu_text,
            help_text=help.effort_stop_all,
            kind=wx.ITEM_CHECK,
            *args,
            **kwargs
        )
        self.__tracker = effort.EffortListTracker(self.effort_list)
        self.register_observer(
            self.__on_efforts_changed,
            event_type=self.__tracker.changed_event_type(),
            event_source=self.__tracker,
        )
        self.__current_icon_id = None

    def remove_instance(self):
        self.__tracker.remove_instance()
        super().remove_instance()

    def __on_efforts_changed(self, event):
        self.update_ui()

    def tasks_to_resume(self):
        """The tasks a press resumes: none while any is tracked."""
        if self.__tracker.tracked_efforts():
            return []
        return self.effort_list.tasks_to_resume()

    def do_command(self, event=None):
        if self.__tracker.tracked_efforts():
            command.StopEffortCommand(self.effort_list).do()
        else:
            command.StartEffortCommand(
                self.task_list, self.tasks_to_resume()
            ).do()

    def enabled(self, event=None):
        return bool(self.__tracker.tracked_efforts() or self.tasks_to_resume())

    def update_ui(self):
        if wx.GetApp().quitting:
            return
        paused = bool(self.tasks_to_resume())
        if self.toolbar:
            self.toolbar.EnableTool(self.id, self.enabled(None))
        self.update_tool_state(not paused)
        current_icon_id = self.icon_id if paused else self.icon_id2
        menu_text = self.get_menu_text()
        if (current_icon_id != self.__current_icon_id) or bool(
            [
                item
                for item in self.menu_items
                if item.GetItemLabel() != menu_text
            ]
        ):
            self.__current_icon_id = current_icon_id
            self.update_tool_bitmap(current_icon_id)
            self.update_tool_help()
            self.update_menu_items(paused)

    def update_tool_state(self, pressed):
        if not self.toolbar:
            return  # Toolbar is hidden
        if pressed != self.toolbar.GetToolState(self.id):
            self.toolbar.ToggleTool(self.id, pressed)

    def update_tool_bitmap(self, icon_id):
        if not self.toolbar:
            return  # Toolbar is hidden
        bitmap = icon_catalog.get_bitmap(
            icon_id, self.toolbar.GetToolBitmapSize()[0]
        )
        # On wxGTK, changing the bitmap doesn't work when the tool is
        # disabled, so we first enable it if necessary:
        disable = False
        if not self.toolbar.GetToolEnabled(self.id):
            self.toolbar.EnableTool(self.id, True)
            disable = True
        self.toolbar.SetToolNormalBitmap(self.id, bitmap)
        if disable:
            self.toolbar.EnableTool(self.id, False)
        self.toolbar.Realize()

    def update_menu_items(self, paused):
        menu_text = self.get_menu_text()
        help_text = self.get_help_text()
        for menu_item in self.menu_items:
            # Outside GTK the check state picks the item's icon: resume
            # while paused, stop otherwise (add_bitmap_to_menu_item())
            menu_item.Check(paused)
            menu_item.SetItemLabel(menu_text)
            menu_item.SetHelp(help_text)

    def get_menu_text(self):
        resume = self.tasks_to_resume()
        if not resume:
            return self.stop_menu_text
        subject = (
            resume[0].subject() if len(resume) == 1 else _("multiple tasks")
        )
        return self.resume_menu_text % self.trimmed_subject(subject)

    def get_help_text(self):
        if self.tasks_to_resume():
            return self.resume_help_text
        return help.effort_stop_all

    @staticmethod
    def trimmed_subject(subject, max_length=35, post_fix="..."):
        trim = len(subject) > max_length
        return (
            subject[: max_length - len(post_fix)] + post_fix
            if trim
            else subject
        )


class CategoryNew(CategoriesCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            icon_id="nuvola_actions_document-new",
            menu_text=_("New category...\tCtrl-G"),
            help_text=help.category_new,
            *args,
            **kwargs
        )

    def do_command(self, event, show=True):
        new_category_command = command.NewCategoryCommand(self.categories)
        new_category_command.do()
        task_file = self.main_window().task_file
        new_category_dialog = dialog.editor.CategoryEditor(
            self.main_window(),
            new_category_command.items,
            task_file.categories(),
            task_file,
            icon_id=self.icon_id,
        )
        new_category_dialog.Show(show)


class CategoryDragAndDrop(OrderingDragAndDropCommand, CategoriesCommand):
    def create_command(
        self, drop_item, drag_items, part, column, is_tree, drop_column=-1
    ):
        return command.DragAndDropCategoryCommand(
            self.categories,
            drag_items,
            drop=[drop_item],
            part=part,
            column=column,
            is_tree=is_tree,
            drop_column=drop_column,
        )


class CategoryCheckAll(ViewerCommand):
    """Command to check all category checkboxes in the viewer.

    Used in the category viewer to quickly select all categories for
    filtering or assignment.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            icon_id="taskcoach_actions_checkall",
            menu_text=_("Check &all categories"),
            help_text=_("Check all category checkboxes"),
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.viewer.check_all_categories()


class CategoryUncheckAll(ViewerCommand):
    """Command to uncheck all category checkboxes in the viewer.

    Used in the category viewer to quickly deselect all categories.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(
            icon_id="taskcoach_actions_uncheckall",
            menu_text=_("&Uncheck all categories"),
            help_text=_("Uncheck all category checkboxes"),
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.viewer.uncheck_all_categories()


class NoteNew(NotesCommand, ViewerCommand):
    menu_text = _("New note...\tCtrl-J")
    help_text = help.note_new

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=self.menu_text,
            help_text=self.help_text,
            icon_id="nuvola_actions_document-new",
            *args,
            **kwargs
        )

    def do_command(self, event, show=True):
        if self.viewer and self.viewer.is_showing_notes():
            note_dialog = self.viewer.new_item_dialog(icon_id=self.icon_id)
        else:
            new_note_command = command.NewNoteCommand(
                self.notes, categories=self.categories_for_the_new_note()
            )
            new_note_command.do()
            note_dialog = dialog.editor.NoteEditor(
                self.main_window(),
                new_note_command.items,
                self.notes,
                self.main_window().task_file,
                icon_id=self.icon_id,
            )
        note_dialog.Show(show)
        return note_dialog  # for testing purposes

    def categories_for_the_new_note(self):
        return self.main_window().task_file.categories().filtered_categories()


class NewNoteWithSelectedCategories(NoteNew, ViewerCommand):
    menu_text = _("New &note with selected categories...")
    help_text = _("Insert a new note with the selected categories checked")

    def enabled(self, event):
        return super().enabled(event) and bool(self.viewer.curselection())

    def categories_for_the_new_note(self):
        return self.viewer.curselection()


class NoteDragAndDrop(OrderingDragAndDropCommand, NotesCommand):
    def create_command(
        self, drop_item, drag_items, part, column, is_tree, drop_column=-1
    ):
        return command.DragAndDropNoteCommand(
            self.notes,
            drag_items,
            drop=[drop_item],
            part=part,
            column=column,
            is_tree=is_tree,
            drop_column=drop_column,
        )


class AttachmentNew(AttachmentsCommand, ViewerCommand):
    def __init__(self, *args, **kwargs):
        attachments = kwargs["attachments"]
        if "menu_text" not in kwargs:
            kwargs["menu_text"] = attachments.new_item_menu_text
            kwargs["help_text"] = attachments.new_item_help_text
        super().__init__(
            icon_id="nuvola_actions_document-new", *args, **kwargs
        )

    def do_command(self, event, show=True):
        attachment_dialog = self.viewer.new_item_dialog(icon_id=self.icon_id)
        attachment_dialog.Show(show)
        return attachment_dialog  # for testing purposes


class AddAttachment(ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Add attachment..."),
            help_text=help.add_attachment,
            icon_id="nuvola_status_mail-attachment",
            *args,
            **kwargs
        )

    def enabled(self, event):
        v = self.viewer
        return v.has_selection and (v.is_task or v.is_category or v.is_note)

    def do_command(self, event):
        filename = widgets.attachment_selector(
            default_path=iocontroller.attachment_folder(self.viewer.task_file)
        )
        if not filename:
            return
        iocontroller.remember_attachment_folder(filename)
        attachment_base = settings.file.attachmentbase
        if attachment_base:
            filename = attachment.get_relative_path(filename, attachment_base)
        add_attachment_command = command.AddAttachmentCommand(
            self.viewer.presentation(),
            self.viewer.curselection(),
            attachments=[attachment.FileAttachment(filename)],
        )
        add_attachment_command.do()


def open_attachments(attachments, showerror):
    attachment_base = settings.file.attachmentbase
    for each_attachment in attachments:
        try:
            each_attachment.open(attachment_base)
        except Exception as instance:
            showerror(
                render.exception(Exception, instance),
                caption=_("Error opening attachment"),
                style=wx.ICON_ERROR,
            )


class AttachmentOpen(ViewerCommand, AttachmentsCommand):
    def __init__(self, *args, **kwargs):
        attachments = kwargs["attachments"]
        super().__init__(
            icon_id="nuvola_actions_document-open",
            menu_text=attachments.open_item_menu_text,
            help_text=attachments.open_item_help_text,
            *args,
            **kwargs
        )

    def enabled(self, event):
        return (
            self.viewer.has_selection and self.viewer.is_showing_attachments()
        )

    def do_command(self, event, showerror=wx.MessageBox):
        open_attachments(self.viewer.curselection(), showerror)


class OpenAllAttachments(ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Open all attachments...\tShift+Ctrl+O"),
            help_text=help.open_all_attachments,
            icon_id="nuvola_status_mail-attachment",
            *args,
            **kwargs
        )

    def enabled(self, event):
        if not self.viewer.has_selection:
            return False
        return any(
            item.attachments()
            for item in self.viewer.curselection()
            if not isinstance(item, effort.Effort)
        )

    def do_command(self, event, showerror=wx.MessageBox):
        all_attachments = []
        for item in self.viewer.curselection():
            all_attachments.extend(item.attachments())
        open_attachments(all_attachments, showerror)


class DialogCommand(base_uicommand.UICommand):
    def __init__(self, *args, **kwargs):
        self._dialog_title = kwargs.pop("dialog_title")
        self._dialog_text = kwargs.pop("dialog_text")
        self._direction = kwargs.pop("direction", None)
        self.closed = True
        super().__init__(*args, **kwargs)

    def do_command(self, event):
        self.closed = False
        self.dialog = widgets.HTMLDialog(
            self._dialog_title,
            self._dialog_text,
            parent=wx.GetApp().GetTopWindow(),
            icon_id=self.icon_id,
            direction=self._direction,
        )
        for event in wx.EVT_CLOSE, wx.EVT_BUTTON:
            self.dialog.Bind(event, self.on_close)
        self.dialog.Show()

    def on_close(self, event):
        self.closed = True
        self.dialog.Destroy()
        event.Skip()

    def enabled(self, event):
        return self.closed


class Help(DialogCommand):
    def __init__(self, *args, **kwargs):
        if operating_system.is_mac():
            # Use default keyboard shortcut for Mac OS X:
            menu_text = _("&Help contents\tCtrl+?")
        else:
            # Use a letter, because 'Ctrl-?' doesn't work on Windows:
            menu_text = _("&Help contents\tCtrl+H")
        super().__init__(
            menu_text=menu_text,
            help_text=help.help,
            icon_id="nuvola_actions_help-about",
            dialog_title=_("Help"),
            dialog_text=help.help_html,
            id=wx.ID_HELP,
            *args,
            **kwargs
        )


class Tips(base_uicommand.UICommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Tips"),
            help_text=_("Tips about the program"),
            icon_id="nuvola_apps_ktip",
            *args,
            **kwargs
        )

    def do_command(self, event):
        help.show_tips(self.main_window())


class Anonymize(IOCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Anonymize"),
            help_text=_("Anonymize a task file to attach it to a bug report"),
            *args,
            **kwargs
        )

    def do_command(self, event):
        anonymized_filename = anonymize.anonymize(self.iocontroller.filename())
        wx.MessageBox(
            _("Your task file has been anonymized and saved to:")
            + "\n"
            + anonymized_filename,
            _("Finished"),
            wx.OK,
        )

    def enabled(self, event):
        return bool(self.iocontroller.filename())


class HelpAbout(DialogCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&About %s") % meta.name,
            help_text=_("Version and contact information about %s")
            % meta.name,
            dialog_title=_("About %s") % meta.name,
            dialog_text=help.about_html,
            id=wx.ID_ABOUT,
            icon_id="nuvola_status_dialog-information",
            *args,
            **kwargs
        )


class HelpLicense(DialogCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&License"),
            help_text=_("%s license") % meta.name,
            dialog_title=_("%s license") % meta.name,
            dialog_text=meta.license_html,
            direction=wx.Layout_LeftToRight,
            icon_id="nuvola_mimetypes_application-x-dvi",
            *args,
            **kwargs
        )


class URLCommand(base_uicommand.UICommand):
    def __init__(self, *args, **kwargs):
        self.url = kwargs.pop("url")
        super().__init__(*args, **kwargs)

    def do_command(self, event):
        try:
            openfile.open_file(self.url)
        except Exception as reason:
            wx.MessageBox(
                _("Cannot open URL:\n%s") % str(reason),
                caption=_("%s URL error") % meta.name,
                style=wx.ICON_ERROR,
            )


class FAQ(URLCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Frequently asked questions"),
            help_text=_("Browse the frequently asked questions and answers"),
            icon_id="nuvola_actions_help-about",
            url=meta.faq_url,
            *args,
            **kwargs
        )


class ReportBug(URLCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Report a &bug..."),
            help_text=_("Report a bug or browse known bugs"),
            icon_id="nuvola_apps_kbugbuster",
            url=meta.known_bugs_url,
            *args,
            **kwargs
        )


class RequestFeature(URLCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Request a &feature..."),
            help_text=_("Request a new feature or vote for existing requests"),
            icon_id="nuvola_apps_preferences-system-session-services",
            url=meta.feature_request_url,
            *args,
            **kwargs
        )


class RequestSupport(URLCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Request &support..."),
            help_text=_("Request user support from the developers"),
            icon_id="nuvola_apps_help-browser",
            url=meta.support_request_url,
            *args,
            **kwargs
        )


class HelpTranslate(URLCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Help improve &translations..."),
            help_text=_("Help improve the translations of %s") % meta.name,
            icon_id="nuvola_categories_applications-education-language",
            url=meta.translations_url,
            *args,
            **kwargs
        )


class CheckForUpdate(URLCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Check for update"),
            help_text=_("Check for the availability of a new version of %s")
            % meta.name,
            icon_id="nuvola_apps_kpackage",
            url=meta.github_url,
            *args,
            **kwargs
        )


class MainWindowRestore(base_uicommand.UICommand):
    """Toggle main window visibility (Hide/Restore) from the tray
    menu."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Restore"),
            help_text=_("Restore the window to its previous state"),
            icon_id="nuvola_apps_preferences-system-windows",
            *args,
            **kwargs
        )

    def do_command(self, event):
        window = self.main_window()
        if window.IsIconized() or not window.IsShown():
            window.restore(event)
        else:
            window.Iconize()

    def get_help_text(self):
        window = self.main_window()
        if window.IsIconized() or not window.IsShown():
            return _("Restore the window to its previous state")
        return _("Hide the main window")

    def get_menu_text(self):
        window = self.main_window()
        if window.IsIconized() or not window.IsShown():
            return _("&Restore")
        return _("&Hide")


class ResetWindowLayout(base_uicommand.UICommand):
    """Reset the window layout (AUI panes) to default positions."""

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("Reset &window layout"),
            help_text=_("Reset all panes to their default positions"),
            icon_id="nuvola_actions_view-split-left-right",
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.main_window().reset_window_layout()


class Search(ViewerCommand):
    # Search can only be attached to a real viewer, not to a
    # viewercontainer
    def __init__(self, *args, **kwargs):
        self.__bound = False
        super().__init__(*args, help_text=_("Search"), **kwargs)
        assert self.viewer.is_searchable()

    def on_find(
        self,
        search_string,
        match_case,
        include_sub_items,
        search_description,
        regular_expression,
    ):
        if self.__bound:
            self.viewer.set_search_filter(
                search_string,
                match_case,
                include_sub_items,
                search_description,
                regular_expression,
            )

    def append_to_toolbar(self, toolbar):
        self.__bound = True
        (
            search_string,
            match_case,
            include_sub_items,
            search_description,
            regular_expression,
        ) = self.viewer.get_search_filter()
        self.search_control = widgets.SearchCtrl(
            toolbar,
            value=search_string,
            style=wx.TE_PROCESS_ENTER,
            match_case=match_case,
            include_sub_items=include_sub_items,
            search_description=search_description,
            regular_expression=regular_expression,
            callback=self.on_find,
        )
        # Set minimum size to ensure the text input is visible in AUI
        # toolbars that use AUI_TB_NO_AUTORESIZE flag
        self.search_control.SetMinSize((150, -1))
        toolbar.AddControl(self.search_control)
        self.bind_key_down_in_viewer()
        self.bind_key_down_in_search_ctrl()

    def bind_key_down_in_viewer(self):
        """Bind wx.EVT_KEY_DOWN to self.on_viewer_key_down so we can
        catch Ctrl-F."""
        widget = self.viewer.get_widget()
        try:
            window = widget.GetMainWindow()
        except AttributeError:
            window = widget
        window.Bind(wx.EVT_KEY_DOWN, self.on_viewer_key_down)

    def bind_key_down_in_search_ctrl(self):
        """Bind wx.EVT_KEY_DOWN to self.on_search_ctrl_key_down so we
        can catch the Escape key and drop down the menu on Alt+Down."""
        self.search_control.get_text_ctrl().Bind(
            wx.EVT_KEY_DOWN, self.on_search_ctrl_key_down
        )

    def unbind(self, window, id_):
        self.__bound = False
        super().unbind(window, id_)

    def on_viewer_key_down(self, event):
        """On Ctrl-F, move focus to the search control."""
        if (
            event.KeyCode == ord("F")
            and event.CmdDown()
            and not event.AltDown()
        ):
            self.search_control.SetFocus()
        else:
            event.Skip()

    def on_search_ctrl_key_down(self, event):
        """On Escape, move focus to the viewer, on Alt+Down popup the
        menu."""
        if event.KeyCode == wx.WXK_ESCAPE:
            self.viewer.SetFocus()
        elif event.KeyCode == wx.WXK_DOWN and event.AltDown():
            self.search_control.show_options_menu()
        else:
            event.Skip()

    def do_command(self, event):
        pass  # Not used


class ToolbarChoiceCommandMixin:
    def __init__(self, *args, **kwargs):
        self.choice_ctrl = None
        super().__init__(*args, **kwargs)

    def append_to_toolbar(self, toolbar):
        """Add our choice control to the toolbar."""
        self.choice_ctrl = wx.Choice(toolbar, choices=self.choice_labels)
        self.current_choice = self.choice_ctrl.Selection
        self.choice_ctrl.Bind(wx.EVT_CHOICE, self.on_choice)
        toolbar.AddControl(self.choice_ctrl)

    def unbind(self, window, id_):
        if self.choice_ctrl is not None:
            self.choice_ctrl.Unbind(wx.EVT_CHOICE)
            self.choice_ctrl = None
        super().unbind(window, id_)

    def on_choice(self, event):
        """The user selected a choice from the choice control."""
        choice_index = event.GetInt()
        if choice_index == self.current_choice:
            return
        self.current_choice = choice_index
        self.do_choice(self.choice_data[choice_index])

    def do_choice(self, choice):
        raise NotImplementedError

    def do_command(self, event):
        pass  # Not used

    def set_choice(self, choice):
        """Programmatically set the current choice in the choice
        control."""
        if self.choice_ctrl is not None:
            index = self.choice_data.index(choice)
            self.choice_ctrl.Selection = index
            self.current_choice = index

    def enable(self, enable=True):
        if self.choice_ctrl is not None:
            self.choice_ctrl.Enable(enable)


class EffortViewerAggregationChoice(ToolbarChoiceCommandMixin, ViewerCommand):
    choice_labels = [
        _("Effort details"),
        _("Effort per day"),
        _("Effort per week"),
        _("Effort per month"),
    ]
    choice_data = ["details", "day", "week", "month"]

    def __init__(self, **kwargs):
        super().__init__(help_text=_("Aggregation mode"), **kwargs)

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self.set_choice(self.viewer.aggregation)
        self.viewer.register_observer(
            self._on_view_settings_changed,
            event_type=self.viewer.view_settings_changed_event_type(),
            event_source=self.viewer,
        )

    def do_choice(self, choice):
        self.viewer.set_aggregation(choice)

    def _on_view_settings_changed(self, event):
        self.set_choice(self.viewer.aggregation)


class EffortViewerAggregationOption(
    settings_uicommand.UIRadioCommand, ViewerCommand
):

    def is_setting_checked(self):
        return self.viewer.aggregation == self.value

    def do_command(self, event):
        self.viewer.set_aggregation(self.value)


class TaskViewerTreeOrListChoice(
    ToolbarChoiceCommandMixin, settings_uicommand.UICheckCommand, ViewerCommand
):
    choice_labels = [_("Tree"), _("List")]
    choice_data = [True, False]

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=self.choice_labels[0],
            help_text=_(
                "When checked, show tasks as tree, "
                "otherwise show tasks as list"
            ),
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self.set_choice(self.__tree_mode())
        self.viewer.register_observer(
            self._on_view_settings_changed,
            event_type=self.viewer.view_settings_changed_event_type(),
            event_source=self.viewer,
        )

    def do_choice(self, choice):
        self.viewer.set_tree_mode(choice)

    def __tree_mode(self):
        return settings.section(self.viewer.settings_section()).treemode

    def _on_view_settings_changed(self, event):
        self.set_choice(self.__tree_mode())


class TaskViewerTreeOrListOption(
    settings_uicommand.UIRadioCommand, ViewerCommand
):

    def is_setting_checked(self):
        return (
            settings.section(self.viewer.settings_section()).treemode
            == self.value
        )

    def do_command(self, event):
        self.viewer.set_tree_mode(self.value)


class CategoryViewerFilterChoice(
    ToolbarChoiceCommandMixin, settings_uicommand.UICheckCommand
):
    choice_labels = [
        _("Filter on all checked categories"),
        _("Filter on any checked category"),
    ]
    choice_data = [True, False]

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=self.choice_labels[0],
            help_text=_(
                "When checked, filter on all checked categories, "
                "otherwise on any checked category"
            ),
            *args,
            **kwargs
        )

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        patterns.Publisher().register_observer(
            self.on_setting_changed,
            event_type="view.categoryfiltermatchall",
        )

    def is_setting_checked(self):
        return settings.view.categoryfiltermatchall

    def do_choice(self, choice):
        settings.view.categoryfiltermatchall = choice

    def do_command(self, event):
        settings.view.categoryfiltermatchall = event.IsChecked()

    def on_setting_changed(self, event):
        self.set_choice(settings.view.categoryfiltermatchall)


class SquareTaskViewerOrderChoice(ToolbarChoiceCommandMixin, ViewerCommand):
    choice_labels = [
        _("Budget"),
        _("Time spent"),
        _("Fixed fee"),
        _("Revenue"),
        _("Priority"),
    ]
    choice_data = ["budget", "timeSpent", "fixedFee", "revenue", "priority"]

    def __init__(self, **kwargs):
        super().__init__(help_text=_("Order choice"), **kwargs)

    def append_to_toolbar(self, *args, **kwargs):
        super().append_to_toolbar(*args, **kwargs)
        self.set_choice(self.viewer.order_by)
        self.viewer.register_observer(
            self._on_view_settings_changed,
            event_type=self.viewer.view_settings_changed_event_type(),
            event_source=self.viewer,
        )

    def do_choice(self, choice):
        self.viewer.set_order_by(choice)

    def _on_view_settings_changed(self, event):
        self.set_choice(self.viewer.order_by)


class SquareTaskViewerOrderByOption(
    settings_uicommand.UIRadioCommand, ViewerCommand
):

    def is_setting_checked(self):
        return self.viewer.order_by == self.value

    def do_command(self, event):
        self.viewer.set_order_by(self.value)


class CalendarViewerConfigure(ViewerCommand):
    menu_text = _("&Configure")
    help_text = _("Configure the calendar viewer")
    icon_id = "nuvola_actions_configure"

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=self.menu_text,
            help_text=self.help_text,
            icon_id=self.icon_id,
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.viewer.configure()


class HierarchicalCalendarViewerConfigure(CalendarViewerConfigure):
    help_text = _("Configure the hierarchical calendar viewer")


class CalendarViewerNavigationCommand(ViewerCommand):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=self.menu_text,
            help_text=self.help_text,
            icon_id=self.icon_id,
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.viewer.freeze()
        try:
            self.viewer.set_view_type(self.calendar_view_type)
        finally:
            self.viewer.thaw()


class CalendarViewerNextPeriod(CalendarViewerNavigationCommand):
    menu_text = _("&Next period")
    help_text = _("Show next period")
    icon_id = "nuvola_actions_go-next-document"
    calendar_view_type = wxSCHEDULER_NEXT


class HierarchicalCalendarViewerNextPeriod(ViewerCommand):
    menu_text = _("&Next period")
    help_text = _("Show next period")
    icon_id = "nuvola_actions_go-next-document"

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=self.menu_text,
            help_text=self.help_text,
            icon_id=self.icon_id,
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.viewer.widget.next()


class CalendarViewerPreviousPeriod(CalendarViewerNavigationCommand):
    menu_text = _("&Previous period")
    help_text = _("Show previous period")
    icon_id = "nuvola_actions_go-previous-document"
    calendar_view_type = wxSCHEDULER_PREV


class HierarchicalCalendarViewerPreviousPeriod(ViewerCommand):
    menu_text = _("&Previous period")
    help_text = _("Show previous period")
    icon_id = "nuvola_actions_go-previous-document"

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=self.menu_text,
            help_text=self.help_text,
            icon_id=self.icon_id,
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.viewer.widget.prev()


class CalendarViewerToday(CalendarViewerNavigationCommand):
    menu_text = _("&Today")
    help_text = _("Show today")
    icon_id = "nuvola_apps_date"
    calendar_view_type = wxSCHEDULER_TODAY


class HierarchicalCalendarViewerToday(ViewerCommand):
    menu_text = _("&Today")
    help_text = _("Show today")
    icon_id = "nuvola_apps_date"

    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=self.menu_text,
            help_text=self.help_text,
            icon_id=self.icon_id,
            *args,
            **kwargs
        )

    def do_command(self, event):
        self.viewer.widget.today()


class ToggleAutoColumnResizing(
    settings_uicommand.UICheckCommand, ViewerCommand
):
    def __init__(self, *args, **kwargs):
        super().__init__(
            menu_text=_("&Automatic column resizing"),
            help_text=_(
                "When checked, automatically resize columns to fill"
                " available space"
            ),
            *args,
            **kwargs
        )
        patterns.later.soon(self.viewer, self.update_widget)

    def update_widget(self):
        widget = self.viewer.get_widget()
        if widget:
            widget.toggle_auto_resizing(self.is_setting_checked())

    def is_setting_checked(self):
        return settings.section(
            self.viewer.settings_section()
        ).columnautoresizing

    def do_command(self, event):
        settings.section(self.viewer.settings_section()).columnautoresizing = (
            event.IsChecked()
        )
        self.update_widget()


class ViewerPieChartAngle(ViewerCommand):
    def __init__(self, *args, **kwargs):
        self.slider_ctrl = None
        super().__init__(help_text=_("Set pie chart angle"), *args, **kwargs)

    def append_to_toolbar(self, toolbar):
        """Add our slider control to the toolbar."""
        self.slider_ctrl = wx.Slider(
            toolbar,
            minValue=0,
            maxValue=90,
            value=self.get_current_angle(),
            size=(120, -1),
        )
        self.slider_ctrl.Bind(wx.EVT_SLIDER, self.on_slider)
        toolbar.AddControl(self.slider_ctrl)

    def unbind(self, window, item_id):
        if self.slider_ctrl is not None:
            self.slider_ctrl.Unbind(wx.EVT_SLIDER)
            self.slider_ctrl = None
        super().unbind(window, item_id)

    def on_slider(self, event):
        """The user picked a new angle."""
        event.Skip()
        self.set_current_angle()

    def do_command(self, event):
        pass  # Not used

    def get_current_angle(self):
        return settings.section(self.viewer.settings_section()).piechartangle

    def set_current_angle(self):
        if self.slider_ctrl is not None:
            settings.section(self.viewer.settings_section()).piechartangle = (
                self.slider_ctrl.GetValue()
            )


class RoundingPrecision(ToolbarChoiceCommandMixin, ViewerCommand):
    rounding_choices = (0, 1, 3, 5, 6, 10, 15, 20, 30, 60)  # Minutes
    choice_data = [minutes * 60 for minutes in rounding_choices]  # Seconds
    choice_labels = [_("No rounding"), _("1 minute")] + [
        _("%d minutes") % minutes for minutes in rounding_choices[2:]
    ]

    def __init__(self, **kwargs):
        super().__init__(help_text=_("Rounding precision"), **kwargs)

    def do_choice(self, choice):
        settings.section(self.viewer.settings_section()).round = choice


class RoundBy(settings_uicommand.UIRadioCommand, ViewerCommand):

    def is_setting_checked(self):
        return (
            settings.section(self.viewer.settings_section()).round
            == self.value
        )

    def do_command(self, event):
        settings.section(self.viewer.settings_section()).round = self.value


class AlwaysRoundUp(settings_uicommand.UICheckCommand, ViewerCommand):
    def __init__(self, *args, **kwargs):
        self.checkbox_ctrl = None
        super().__init__(
            menu_text=_("&Always round up"),
            help_text=_("Always round up to the next rounding increment"),
            *args,
            **kwargs
        )

    def append_to_toolbar(self, toolbar):
        """Add a checkbox control to the toolbar."""
        self.checkbox_ctrl = wx.CheckBox(toolbar, label=self.menu_text)
        self.checkbox_ctrl.Bind(wx.EVT_CHECKBOX, self.on_check)
        toolbar.AddControl(self.checkbox_ctrl)

    def unbind(self, window, item_id):
        if self.checkbox_ctrl is not None:
            self.checkbox_ctrl.Unbind(wx.EVT_CHECKBOX)
            self.checkbox_ctrl = None
        super().unbind(window, item_id)

    def is_setting_checked(self):
        return settings.section(self.viewer.settings_section()).alwaysroundup

    def on_check(self, event):
        self.set_setting(event.IsChecked())

    def do_command(self, event):
        self.set_setting(event.IsChecked())

    def set_setting(self, always_round_up):
        settings.section(self.viewer.settings_section()).alwaysroundup = (
            always_round_up
        )

    def set_value(self, value):
        if self.checkbox_ctrl is not None:
            self.checkbox_ctrl.SetValue(value)

    def enable(self, enable=True):
        if self.checkbox_ctrl is not None:
            self.checkbox_ctrl.Enable(enable)


class ConsolidateEffortsPerTask(
    settings_uicommand.UICheckCommand, ViewerCommand
):
    def __init__(self, *args, **kwargs):
        self.checkbox_ctrl = None
        super().__init__(
            menu_text=_("&Consolidate efforts per task"),
            help_text=_(
                "Consolidate all efforts per task to a single effort before "
                "rounding"
            ),
            *args,
            **kwargs
        )

    def append_to_toolbar(self, toolbar):
        """Add a checkbox control to the toolbar."""
        self.checkbox_ctrl = wx.CheckBox(toolbar, label=self.menu_text)
        self.checkbox_ctrl.Bind(wx.EVT_CHECKBOX, self.on_check)
        toolbar.AddControl(self.checkbox_ctrl)

    def unbind(self, window, item_id):
        if self.checkbox_ctrl is not None:
            self.checkbox_ctrl.Unbind(wx.EVT_CHECKBOX)
            self.checkbox_ctrl = None
        super().unbind(window, item_id)

    def is_setting_checked(self):
        return settings.section(
            self.viewer.settings_section()
        ).consolidateeffortspertask

    def on_check(self, event):
        self.set_setting(event.IsChecked())

    def do_command(self, event):
        self.set_setting(event.IsChecked())

    def set_setting(self, consolidate):
        settings.section(
            self.viewer.settings_section()
        ).consolidateeffortspertask = consolidate

    def set_value(self, value):
        if self.checkbox_ctrl is not None:
            self.checkbox_ctrl.SetValue(value)

    def enable(self, enable=True):
        if self.checkbox_ctrl is not None:
            self.checkbox_ctrl.Enable(enable)
