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
from taskcoachlib import persistence, gui


class Event:
    def Skip(self):
        pass


class DummyWidget(wx.Frame):
    def __init__(self, viewer):
        super().__init__(viewer)
        self.viewer = viewer

    def RefreshItems(self, *items):
        pass

    def curselection(self):
        return []

    def select(self, *args):
        pass

    def clear_selection(self):
        pass

    def GetItemCount(self):
        return len(self.viewer.presentation())

    def refresh_all_items(self, *args, **kwargs):
        pass

    def IsAutoResizing(self):
        return False

    def GetMainWindow(self):
        return self

    def Bind(self, *args, **kwargs):
        pass


class DummyUICommand(gui.uicommand.UICommand):
    bitmap = "undo"
    section = "view"
    setting = "setting"

    def on_command_activate(self, event):
        self.activated = True


class ViewerWithDummyWidget(gui.viewer.base.Viewer):
    default_title = "ViewerWithDummyWidget"
    default_bitmap = ""

    def domain_objects_to_view(self):
        return self.task_file.tasks()

    def create_widget(self):
        self._columns = self._create_columns()
        return DummyWidget(self)

    def _create_columns(self):
        return []


class TaskFile(persistence.TaskFile):
    raise_error = None

    def load(self, *args, **kwargs):
        if self.raise_error:
            raise self.raise_error

    merge = save = saveas = load
