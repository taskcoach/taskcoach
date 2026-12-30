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

import test
import wx
from taskcoachlib import command, gui, patterns, persistence
from taskcoachlib.domain import task, effort, date
from unittests import dummy


class EditorUnderTest(gui.dialog.editor.EffortEditor):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.editor_closed = False

    def on_close(self, event):
        self.editor_closed = True
        super().on_close(event)


class EffortEditorTest(test.WxTestCase):
    def setUp(self):
        super().setUp()
        self.task_file = persistence.TaskFile()
        self.task_list = self.task_file.tasks()
        self.effort_list = self.task_file.efforts()
        self.task = task.Task("task")
        self.effort = effort.Effort(self.task)
        self.task.add_effort(self.effort)
        self.task2 = task.Task("task2")
        self.task_file.tasks().extend([self.task, self.task2])
        self.editor = EditorUnderTest(
            self.frame,
            list(self.effort_list),
            self.task_file.efforts(),
            self.task_file,
        )

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()

    def create_editor(self):
        return EditorUnderTest(
            self.frame,
            list(self.task_file.efforts()),
            self.task_file.efforts(),
            self.task_file,
        )

    def test_create(self):
        self.assertEqual(
            self.task, self.editor._interior._task_entry.GetValue()
        )
        self.assertEqual(
            self.effort.get_start().date(),
            self.editor._interior._start_date_time_combo.GetValue().date(),
        )
        self.assertEqual(
            self.effort.task(), self.editor._interior._task_entry.GetValue()
        )

    def test_invalid_effort(self):
        self.editor._interior._stop_date_time_combo.SetValue(
            date.DateTime(1900, 1, 1)
        )
        self.editor._interior._stop_date_time_sync.on_attribute_edited(
            dummy.Event()
        )
        self.assertTrue(
            self.editor._interior._invalid_period_message.GetLabel()
        )

    def test_change_task(self):
        self.editor._interior._task_entry.SetValue(self.task2)
        self.editor._interior._task_sync.on_attribute_edited(dummy.Event())
        self.assertEqual(self.task2, self.effort.task())
        self.assertFalse(self.effort in self.task.efforts())

    def test_change_task_does_not_close_editor(self):
        self.editor._interior._task_entry.SetValue(self.task2)
        self.editor._interior._task_sync.on_attribute_edited(dummy.Event())
        self.assertFalse(self.editor.editor_closed)

    def test_preview_button_is_first_in_the_close_buttons_row(self):
        buttons = self.editor._buttons
        self.assertIs(
            self.editor._preview_button, buttons.GetItem(0).GetWindow()
        )

    def test_preview_button_starts_where_the_page_contents_start(self):
        left = 0
        window = self.editor._interior.entries()["description"]
        while window is not self.editor:
            left += window.GetPosition().x
            window = window.GetParent()
        self.assertEqual(left, self.editor._preview_button.GetPosition().x)

    def test_preview_button_toggles_the_description_preview(self):
        entry = self.editor._interior.entries()["description"]
        self.editor.on_preview_toggle(dummy.Event())
        self.assertTrue(entry.is_preview())
        self.editor.on_preview_toggle(dummy.Event())
        self.assertFalse(entry.is_preview())

    def test_preview_button_is_never_pressed(self):
        self.assertNotIsInstance(self.editor._preview_button, wx.ToggleButton)

    def test_preview_button_names_what_a_click_does(self):
        self.assertEqual("Preview", self.editor._preview_button.GetLabel())
        self.editor.on_preview_toggle(dummy.Event())
        self.assertEqual("Edit", self.editor._preview_button.GetLabel())

    def test_preview_toggle_is_remembered_on_the_effort(self):
        self.editor.on_preview_toggle(dummy.Event())
        self.assertTrue(self.effort.is_preview_shown())

    def test_editor_opens_in_preview_when_the_effort_shows_it(self):
        self.effort.show_preview()
        editor = self.create_editor()
        entry = editor._interior.entries()["description"]
        self.assertTrue(entry.is_preview())
        self.assertEqual("Edit", editor._preview_button.GetLabel())

    def test_f2_in_the_description_keeps_the_button_in_step(self):
        entry = self.editor._interior.entries()["description"]
        event = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        event.SetKeyCode(wx.WXK_F2)
        event.SetEventObject(entry._text_ctrl)
        entry._text_ctrl.GetEventHandler().ProcessEvent(event)
        wx.Yield()
        self.assertTrue(entry.is_preview())
        self.assertEqual("Edit", self.editor._preview_button.GetLabel())
        self.assertTrue(self.effort.is_preview_shown())

    def test_f2_on_the_preview_button_swaps_the_box(self):
        entry = self.editor._interior.entries()["description"]
        button = self.editor._preview_button
        event = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        event.SetKeyCode(wx.WXK_F2)
        event.SetEventObject(button)
        button.GetEventHandler().ProcessEvent(event)
        self.assertTrue(entry.is_preview())
        self.assertEqual("Edit", button.GetLabel())
        self.assertTrue(self.effort.is_preview_shown())

    def test_undo_writes_nothing_back(self):
        # A change from elsewhere is shown, not edited
        # (docs/DURATION_CALCULATIONS.md, 0.5)
        history = patterns.CommandHistory()
        start = date.DateTime(2026, 9, 30, 11, 3, 52)
        self.effort.set_start(start)
        self.effort.set_stop(start + date.ONE_HOUR)
        wx.Yield()
        history.clear()
        self.addCleanup(history.clear)
        command.EditEffortStartDateTimeCommand(
            items=[self.effort], new_value=start - date.ONE_HOUR
        ).do()
        wx.Yield()
        history.undo()
        wx.Yield()
        self.assertEqual(
            (start, start + date.ONE_HOUR),
            (self.effort.get_start(), self.effort.get_stop()),
        )
        self.assertTrue(history.has_future())
