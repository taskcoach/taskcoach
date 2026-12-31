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

from taskcoachlib import patterns
from taskcoachlib.i18n import _
import wx


class AttributeSync:
    """Class used for keeping an attribute of a domain object
    synchronized with a control in a dialog. If the user edits the value
    using the control, the domain object is changed, using the
    appropriate command. If the attribute of the domain object is
    changed (e.g. in another dialog) the value of the control is
    updated.

    callback(value, edited) follows both: edited is whether the user
    edited it here, not a change from elsewhere (undo, another window),
    which the dialog's own logic must not act on
    (docs/DURATION_CALCULATIONS.md, 0.5)."""

    def __init__(
        self,
        attribute_getter_name,
        entry,
        current_value,
        items,
        command_class,
        edited_event_type,
        changed_event_type,
        callback=None,
        **kwargs
    ):
        self._getter = attribute_getter_name
        self._entry = entry
        self._current_value = current_value
        self._items = items
        self._command_class = command_class
        self.__command_kw_args = kwargs
        self.__callback = callback

        entry.Bind(edited_event_type, self.on_attribute_edited)

        if len(items) == 1:
            self.__start_observing_attribute(changed_event_type, items[0])

    def on_attribute_edited(self, event):
        event.Skip()
        new_value = self.get_value()
        if new_value != self._current_value:
            self.__execute_command(new_value)

    def __execute_command(self, new_value):
        self._current_value = new_value
        command_kw_args = self.command_kw_args(new_value)
        self._command_class(None, self._items, **command_kw_args).do()
        self.__invoke_callback(new_value, edited=True)

    def on_attribute_changed(self, event):
        if self._entry:
            new_value = getattr(self._items[0], self._getter)()
            if new_value != self._current_value:
                self.set_value(new_value)
                # What the control shows, which may be coarser (a time
                # without seconds): the change event it posts is no
                # edit (docs/UNDO_REDO.md, Actions)
                self._current_value = self.get_value()
                self.__invoke_callback(new_value, edited=False)
        else:
            self.__stop_observing_attribute()

    def command_kw_args(self, new_value):
        self.__command_kw_args["new_value"] = new_value
        return self.__command_kw_args

    def set_value(self, new_value):
        if self._entry:
            self._entry.SetValue(new_value)

    def get_value(self):
        return self._entry.GetValue()

    def __invoke_callback(self, value, edited):
        if self.__callback is not None:
            try:
                self.__callback(value, edited)
            except RuntimeError:
                pass  # Widget has been deleted (e.g., dialog closing)
            except Exception as e:
                wx.MessageBox(str(e), _("Error"), wx.OK)

    def __start_observing_attribute(self, event_type, event_source):
        patterns.Publisher().register_observer(
            self.on_attribute_changed,
            event_type=event_type,
            event_source=event_source,
        )

    def __stop_observing_attribute(self):
        patterns.Publisher().remove_observer(self.on_attribute_changed)


class FontColorSync(AttributeSync):
    def set_value(self, new_value):
        self._entry.set_color(new_value)

    def get_value(self):
        return self._entry.get_color()
