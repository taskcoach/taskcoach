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

from taskcoachlib.gui.icons.icon_library import icon_catalog, LIST_ICON_SIZE
from taskcoachlib.tools import wxhelper
import wx
from taskcoachlib.domain.task import Task
from taskcoachlib import persistence, operating_system
from taskcoachlib.config import settings
from taskcoachlib.i18n import _
from taskcoachlib.domain.date import timeexpression
from wx.lib import sized_controls


class TimeExpressionEntry(wx.TextCtrl):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.__default_color = self.GetBackgroundColour()
        self.__invalid_color = wx.Colour(255, 128, 128)

        self.Bind(wx.EVT_TEXT, self._on_text_changed)

    @staticmethod
    def is_valid(value):
        if value:
            try:
                timeexpression.parse(value)
            except ValueError:
                return False
        return True  # Empty is valid.

    def _on_text_changed(self, event):
        event.Skip()
        self.SetBackgroundColour(
            self.__default_color
            if self.is_valid(self.GetValue())
            else self.__invalid_color
        )


class TemplatesDialog(sized_controls.SizedDialog):
    def __init__(self, *args, **kwargs):
        self._changing = False
        super().__init__(
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER, *args, **kwargs
        )
        pane = self.GetContentsPane()
        pane.SetSizerType("vertical")
        self.create_interior(pane)
        self._button_sizer = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
        self.SetButtonSizer(self._button_sizer)
        self.Fit()
        self.SetMinSize(self.GetSize())  # Current size is min size
        wxhelper.get_dialog_button(self._button_sizer, wx.ID_OK).Bind(
            wx.EVT_BUTTON, self.ok
        )
        wxhelper.centre_on_parent(self)

    def create_interior(self, pane):
        self.create_template_list(pane)
        self.create_template_entries(pane)

    def create_template_list(self, pane):
        panel = sized_controls.SizedPanel(pane)
        panel.SetSizerType("horizontal")
        panel.SetSizerProps(expand=True, proportion=1)
        self._template_list = wx.TreeCtrl(
            panel, style=wx.TR_HAS_BUTTONS | wx.TR_HIDE_ROOT | wx.TR_SINGLE
        )
        self._template_list.SetMinSize((300, 200))
        self._template_list.SetSizerProps(expand=True, proportion=1)
        self._template_list.Bind(
            wx.EVT_TREE_SEL_CHANGED, self.on_selection_changed
        )
        self._templates = persistence.TemplateList(settings.templates_dir())
        self._root = self._template_list.AddRoot("Root")
        for task in self._templates.tasks():
            item = self.append_template(self._root, task)
            if operating_system.is_mac():
                # See http://trac.wxwidgets.org/ticket/10085
                self._template_list.SetItemText(item, task.subject())
        self.create_template_list_buttons(panel)
        panel.Fit()

    def create_template_list_buttons(self, pane):
        panel = sized_controls.SizedPanel(pane)
        panel.SetSizerType("vertical")
        self._btn_delete = self.create_button(
            panel, "nuvola_status_dialog-error", self.on_delete, enable=False
        )
        self._btn_up = self.create_button(
            panel, "nuvola_actions_go-up", self.on_up, enable=False
        )
        self._btn_down = self.create_button(
            panel, "nuvola_actions_go-down", self.on_down, enable=False
        )
        self.create_button(panel, "nuvola_actions_list-add", self.on_add)
        panel.Fit()

    def create_button(self, parent, icon_id, handler, enable=True):
        bitmap = icon_catalog.get_bitmap(icon_id, LIST_ICON_SIZE)
        button = wx.BitmapButton(parent, bitmap=bitmap)
        button.Bind(wx.EVT_BUTTON, handler)
        button.Enable(enable)
        return button

    def create_template_entries(self, pane):
        panel = sized_controls.SizedPanel(pane)
        panel.SetSizerType("form")
        panel.SetSizerProps(expand=True)
        label = wx.StaticText(panel, label=_("Subject"))
        label.SetSizerProps(valign="center")
        self._subject_ctrl = wx.TextCtrl(panel)
        label = wx.StaticText(panel, label=_("Planned start date"))
        label.SetSizerProps(valign="center")
        self._planned_start_date_time_ctrl = TimeExpressionEntry(panel)
        label = wx.StaticText(panel, label=_("Due date"))
        label.SetSizerProps(valign="center")
        self._due_date_time_ctrl = TimeExpressionEntry(panel)
        label = wx.StaticText(panel, label=_("Completion date"))
        label.SetSizerProps(valign="center")
        self._completion_date_time_ctrl = TimeExpressionEntry(panel)
        label = wx.StaticText(panel, label=_("Reminder"))
        label.SetSizerProps(valign="center")
        self._reminder_date_time_ctrl = TimeExpressionEntry(panel)
        self._task_controls = (
            self._subject_ctrl,
            self._planned_start_date_time_ctrl,
            self._due_date_time_ctrl,
            self._completion_date_time_ctrl,
            self._reminder_date_time_ctrl,
        )
        for ctrl in self._task_controls:
            ctrl.SetSizerProps(valign="center", expand=True)
            ctrl.Bind(wx.EVT_TEXT, self.on_value_changed)
        self.enable_edit_panel(False)
        panel.Fit()

    def enable_edit_panel(self, enable=True):
        for ctrl in self._task_controls:
            ctrl.Enable(enable)

    def append_template(self, parent_item, task):
        item = self._template_list.AppendItem(parent_item, task.subject())
        self._template_list.SetItemData(item, task)
        for child in task.children():
            self.append_template(item, child)
        return item

    def on_value_changed(self, event):
        event.Skip()
        if self._get_selection().IsOk() and not self._changing:
            task = self._template_list.GetItemData(self._get_selection())
            task.set_subject(self._subject_ctrl.GetValue())
            for ctrl, name in [
                (self._planned_start_date_time_ctrl, "plannedstartdatetmpl"),
                (self._due_date_time_ctrl, "duedatetmpl"),
                (self._completion_date_time_ctrl, "completiondatetmpl"),
                (self._reminder_date_time_ctrl, "remindertmpl"),
            ]:
                if TimeExpressionEntry.is_valid(ctrl.GetValue()):
                    setattr(task, name, ctrl.GetValue() or None)

    def _get_selection(self):
        return self._template_list.GetSelection()

    def on_selection_changed(self, event):
        self._changing = True
        try:
            selection = self._get_selection()
            selection_ok = selection.IsOk() and selection != self._root
            selection_at_root = False
            if selection_ok:
                selection_at_root = (
                    self._template_list.GetItemParent(selection) == self._root
                )
            self._btn_delete.Enable(selection_at_root)
            self._btn_up.Enable(
                selection_at_root
                and self._template_list.GetPrevSibling(selection).IsOk()
            )
            self._btn_down.Enable(
                selection_at_root
                and self._template_list.GetNextSibling(selection).IsOk()
            )
            self.enable_edit_panel(selection_ok)
            if selection_ok:
                task = self._template_list.GetItemData(selection)
                if task is None:
                    for ctrl in self._task_controls:
                        ctrl.SetValue("")
                else:
                    self._subject_ctrl.SetValue(task.subject())
                    self._planned_start_date_time_ctrl.SetValue(
                        task.plannedstartdatetmpl or ""
                    )
                    self._due_date_time_ctrl.SetValue(task.duedatetmpl or "")
                    self._completion_date_time_ctrl.SetValue(
                        task.completiondatetmpl or ""
                    )
                    self._reminder_date_time_ctrl.SetValue(
                        task.remindertmpl or ""
                    )
            else:
                for ctrl in self._task_controls:
                    ctrl.SetValue("")
        finally:
            self._changing = False

    def on_delete(self, event):
        task = self._template_list.GetItemData(self._get_selection())
        index = self._templates.tasks().index(task)
        self._templates.delete_template(index)
        self._template_list.Delete(self._get_selection())

    def on_up(self, event):
        selection = self._get_selection()
        prev = self._template_list.GetPrevSibling(selection)
        prev = self._template_list.GetPrevSibling(prev)
        task = self._template_list.GetItemData(selection)
        self._template_list.Delete(selection)
        if prev.IsOk():
            item = self._template_list.InsertItem(
                self._root, prev, task.subject()
            )
            self._template_list.SetItemData(item, task)
        else:
            item = self._template_list.PrependItem(self._root, task.subject())
            self._template_list.SetItemData(item, task)
        for child in task.children():
            self.append_template(item, child)
        index = self._templates.tasks().index(task)
        self._templates.swap_templates(index - 1, index)
        self._template_list.SelectItem(item)

    def on_down(self, event):
        selection = self._get_selection()
        next = self._template_list.GetNextSibling(selection)
        task = self._template_list.GetItemData(selection)
        self._template_list.Delete(selection)
        item = self._template_list.InsertItem(self._root, next, task.subject())
        self._template_list.SetItemData(item, task)
        for child in task.children():
            self.append_template(item, child)
        index = self._templates.tasks().index(task)
        self._templates.swap_templates(index, index + 1)
        self._template_list.SelectItem(item)

    def on_add(self, event):
        template = Task(subject=_("New task template"))
        for name in (
            "plannedstartdatetmpl",
            "duedatetmpl",
            "completiondatetmpl",
            "remindertmpl",
        ):
            setattr(template, name, None)
        the_task = self._templates.add_template(template)
        self.append_template(self._root, the_task)

    def ok(self, event):
        self._templates.save()
        event.Skip()
