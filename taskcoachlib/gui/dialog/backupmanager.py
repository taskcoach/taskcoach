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

import wx
import os
from taskcoachlib.persistence import BackupManifest
from taskcoachlib.filesystem import resourcelock
from taskcoachlib.i18n import _
from taskcoachlib.meta.debug import log_step
from taskcoachlib import meta, render
from taskcoachlib.tools import wxhelper


class BackupManagerDialog(wx.Dialog):
    def __init__(self, parent, selected_file=None):
        super().__init__(
            parent,
            wx.ID_ANY,
            # Its menu item's text, translated, without the dots
            _("Manage backups...").rstrip(".\u2026"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )

        # Create splitter for the two lists
        self.__splitter = wx.SplitterWindow(
            self, wx.ID_ANY, style=wx.SP_LIVE_UPDATE
        )

        # Left pane: Files list
        self.__files = wx.ListCtrl(
            self.__splitter, wx.ID_ANY, style=wx.LC_REPORT | wx.LC_SINGLE_SEL
        )
        self.__files.InsertColumn(0, _("File"))
        self.__files.InsertColumn(1, _("Full path"))

        # Right pane: Backups/Date list
        self.__backups = wx.ListCtrl(
            self.__splitter, wx.ID_ANY, style=wx.LC_REPORT | wx.LC_SINGLE_SEL
        )
        self.__backups.InsertColumn(0, _("Date"))
        self.__backups.Enable(False)

        # Configure splitter
        self.__splitter.SplitVertically(self.__files, self.__backups)
        self.__splitter.SetMinimumPaneSize(150)
        self.__splitter.SetSashGravity(1.0)

        # Button column
        btn_panel = wx.Panel(self)
        btn_sizer = wx.BoxSizer(wx.VERTICAL)
        self.__btn_restore = wx.Button(btn_panel, wx.ID_ANY, _("Restore"))
        self.__btn_restore.Enable(False)
        btn_close = wx.Button(btn_panel, wx.ID_ANY, _("Close"))
        btn_sizer.Add(self.__btn_restore, 0, wx.ALL, 3)
        btn_sizer.AddStretchSpacer(1)
        btn_sizer.Add(btn_close, 0, wx.ALL, 3)
        btn_panel.SetSizer(btn_sizer)

        # Main horizontal layout: splitter + buttons
        main_sizer = wx.BoxSizer(wx.HORIZONTAL)
        main_sizer.Add(self.__splitter, 1, wx.EXPAND | wx.ALL, 3)
        main_sizer.Add(btn_panel, 0, wx.EXPAND | wx.ALL, 3)
        self.SetSizer(main_sizer)

        self.__filename = selected_file
        self.__selection = (None, None)

        self.__manifest = BackupManifest()
        self.__filenames = self.__manifest.list_files()
        selection = None
        for filename in self.__filenames:
            item = self.__files.InsertItem(
                self.__files.GetItemCount(), os.path.split(filename)[-1]
            )
            self.__files.SetItem(item, 1, filename)
            if filename == selected_file:
                selection = item

        btn_close.Bind(wx.EVT_BUTTON, self.do_close)
        self.__files.Bind(wx.EVT_LIST_ITEM_SELECTED, self._on_select_file)
        self.__files.Bind(wx.EVT_LIST_ITEM_DESELECTED, self._on_deselect_file)
        self.__backups.Bind(wx.EVT_LIST_ITEM_SELECTED, self._on_select_backup)
        self.__backups.Bind(
            wx.EVT_LIST_ITEM_DESELECTED, self._on_deselect_backup
        )
        self.__btn_restore.Bind(wx.EVT_BUTTON, self._on_restore)

        if selection is not None:
            self.__files.SetItemState(
                selection,
                wx.LIST_STATE_FOCUSED | wx.LIST_STATE_SELECTED,
                wx.LIST_STATE_FOCUSED | wx.LIST_STATE_SELECTED,
            )
        self.__files.SetColumnWidth(0, -1)
        self.__files.SetColumnWidth(1, -1)

        # At most 80% of the screen (centre_on_parent())
        date_pane_width = 150
        self.SetSize(wx.Size(800, 600))

        # Set sash position from right edge (negative value)
        self.__splitter.SetSashPosition(-date_pane_width)
        wxhelper.centre_on_parent(self)

    def restored_filename(self):
        return self.__filename

    def do_close(self, event):
        self.EndModal(wx.ID_CANCEL)

    def _on_select_file(self, event):
        self.__backups.DeleteAllItems()
        backups = self.__manifest.list_backups(
            self.__filenames[event.GetIndex()]
        )
        for index, date_time in enumerate(backups):
            # To the second: autosave keeps several a minute
            self.__backups.InsertItem(
                index,
                "%s %s"
                % (
                    render.date(date_time, human_readable=True),
                    render.time(date_time, seconds=True),
                ),
            )
        # Size column to max of header width and content width
        self.__backups.SetColumnWidth(0, wx.LIST_AUTOSIZE_USEHEADER)
        header_width = self.__backups.GetColumnWidth(0)
        self.__backups.SetColumnWidth(0, wx.LIST_AUTOSIZE)
        content_width = self.__backups.GetColumnWidth(0)
        self.__backups.SetColumnWidth(0, max(header_width, content_width))
        self.__backups.Refresh()
        self.__backups.Enable(True)
        self.__selection = (self.__filenames[event.GetIndex()], None)

    def _on_deselect_file(self, event):
        self.__btn_restore.Enable(False)
        self.__backups.DeleteAllItems()
        self.__backups.Enable(False)
        self.__selection = (None, None)

    def _on_select_backup(self, event):
        self.__btn_restore.Enable(True)
        filename = self.__selection[0]
        self.__selection = (
            filename,
            self.__manifest.list_backups(filename)[event.GetIndex()],
        )

    def _on_deselect_backup(self, event):
        self.__btn_restore.Enable(False)
        self.__selection = (self.__selection[0], None)

    def _on_restore(self, event):
        filename, date_time = self.__selection
        dlg = wx.FileDialog(
            self,
            _("Choose the restoration destination"),
            defaultDir=os.path.dirname(filename),
            defaultFile=os.path.split(filename)[-1],
            wildcard="*.tsk",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        )
        try:
            if dlg.ShowModal() != wx.ID_OK:
                return
            destination = dlg.GetPath()
        finally:
            dlg.Destroy()
        # On failure the dialog stays open, e.g. to choose another
        # destination
        try:
            self.__manifest.restore_file(filename, date_time, destination)
        except resourcelock.LockInUseError as in_use:
            self.__show_error(
                resourcelock.in_use_message(destination, in_use.owner)
            )
            return
        except Exception as reason:
            log_step(
                "cannot restore %s" % destination, prefix="FILE", exc=True
            )
            self.__show_error(
                _("Cannot restore %s\n%s")
                % (destination, str(reason) or type(reason).__name__)
            )
            return
        self.__filename = destination
        self.EndModal(wx.ID_OK)

    def __show_error(self, message):
        wx.MessageBox(
            message,
            _("%s file error") % meta.name,
            style=wx.ICON_ERROR,
            parent=self,
        )
