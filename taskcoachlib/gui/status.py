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
from taskcoachlib import patterns
from taskcoachlib.domain import task


class StatusBar(wx.StatusBar):
    def __init__(self, parent, viewer):
        super().__init__(parent)
        self.SetFieldsCount(2)
        self.parent = parent
        self.viewer = viewer
        # Two waits for one display, kept apart: a temporary message
        # and the viewer's status each restart their own
        self.__status_later = patterns.later.debounced(
            self, 500, self._display_status
        )
        self.__message_later = patterns.later.debounced(
            self, 3000, self._display_status
        )
        patterns.Publisher().register_observer(
            self.on_viewer_status_changed,
            event_type=viewer.status_event_type(),
            event_source=viewer,
        )
        # The counts of statuses: the clock changes them too
        patterns.Publisher().register_observer(
            self.on_viewer_status_changed,
            event_type=task.Task.status_changed_event_type(),
        )
        # A read sets the statuses quietly: counted anew once read
        patterns.Publisher().register_observer(
            self.on_viewer_status_changed,
            event_type="taskfile.justRead",
            event_source=parent.task_file,
        )
        self.on_viewer_status_changed()
        self.wx_event_types = (wx.EVT_MENU_HIGHLIGHT_ALL, wx.EVT_TOOL_ENTER)
        for event_type in self.wx_event_types:
            parent.Bind(event_type, self.reset_status_bar)

    def reset_status_bar(self, event):
        """Unfortunately, the menu's and toolbar don't restore the
        previous statusbar text after they have displayed their help
        text, so we have to do it by hand."""
        try:
            tool_or_menu_id = (
                event.GetSelection()
            )  # for CommandEvent from the Toolbar
        except AttributeError:
            tool_or_menu_id = event.GetMenuId()  # for MenuEvent
        if tool_or_menu_id == -1:
            self._display_status()
        event.Skip()

    def on_viewer_status_changed(self, event=None):
        # Give viewer a chance to update first and only update when the
        # viewer hasn't changed status for 0.5 seconds.
        self.__status_later()

    def _display_status(self):
        try:
            status1, status2 = self.viewer.status_messages()
        except AttributeError:
            return  # Viewer container contains no viewers
        super().SetStatusText(status1, 0)
        super().SetStatusText(status2, 1)

    def SetStatusText(self, message, pane=0):
        super().SetStatusText(message, pane)
        self.__message_later()

    def Destroy(self):
        for event_type in self.wx_event_types:
            self.parent.Unbind(event_type)
        super().Destroy()  # Its destroy ends its subscriptions
