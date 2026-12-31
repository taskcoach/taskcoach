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

MasterScheduler checks each task's reminder every second and sends
'task.reminder.trigger', which ReminderController handles. See
docs/REMINDERS.md.
"""

import test
import wx
from taskcoachlib import gui, patterns, persistence
from taskcoachlib.domain import task, date, effort


class ReminderControllerUnderTest(gui.remindercontroller.ReminderController):
    def __init__(self, *args, **kwargs):
        self.messages = []
        self.user_attention_requested = False
        super().__init__(*args, **kwargs)

    def show_reminder_message(self, message):
        class DummyDialog:
            def __init__(self, *args, **kwargs):
                pass

            def Bind(self, *args, **kwargs):
                pass

            def GetSize(self):
                return wx.Size(100, 100)

            GetClientSize = GetBestSize = GetSize

            def GetPosition(self):
                return wx.Point(0, 0)

            def SetPosition(self, position):
                pass

            def Show(self):
                pass

        super().show_reminder_message(message, DummyDialog)
        self.messages.append(message)

    def request_user_attention(self):
        self.user_attention_requested = True


class DummyWindow(wx.Frame):
    def __init__(self):
        super().__init__(None)
        self.task_file = persistence.TaskFile()


class ReminderControllerTestCase(test.TestCase):
    def setUp(self):
        self.task_list = task.TaskList()
        self.effort_list = effort.EffortList(self.task_list)
        self.dummy_window = DummyWindow()
        self.reminder_controller = ReminderControllerUnderTest(
            self.dummy_window, self.task_list, self.effort_list
        )
        self.now_date_time = date.DateTime.now()
        self.reminder_date_time = self.now_date_time + date.ONE_HOUR

    def tearDown(self):
        super().tearDown()
        self.dummy_window.task_file.close()
        self.dummy_window.task_file.stop()


class ReminderControllerTest(ReminderControllerTestCase):
    def setUp(self):
        super().setUp()
        self.task = task.Task("Task")
        self.task_list.append(self.task)

    def test_due_reminder_is_shown_after_the_pass(self):
        # Its dialog runs wx's event loop: not within the pass
        self.task.set_reminder(date.Now())
        self.task.process_reminder(date.Now())
        shown_in_the_pass = list(self.reminder_controller.messages)
        wx.GetApp().ProcessPendingEvents()
        self.assertEqual(
            ([], [self.task]),
            (shown_in_the_pass, self.reminder_controller.messages),
        )

    def test_future_reminder_is_not_shown(self):
        self.task.set_reminder(date.Now() + date.ONE_HOUR)
        self.task.process_reminder(date.Now())
        self.assertEqual([], self.reminder_controller.messages)

    def test_no_reminder_is_shown_after_shutdown(self):
        self.reminder_controller.shutdown()
        self.task.trigger_reminder()
        self.assertEqual([], self.reminder_controller.messages)

    def dummy_close_event(
        self, snooze_time_delta=None, open_after_close=False
    ):
        class DummySnoozeOptions:
            Selection = 0

            def GetClientData(self, *args):
                return snooze_time_delta

        class DummyDialog:
            task = self.task
            open_task_after_close = open_after_close
            ignore_snooze_option = False
            snooze_options = DummySnoozeOptions()

            def Destroy(self):
                pass

        class DummyEvent:
            EventObject = DummyDialog()

            def Skip(self):
                pass

        return DummyEvent()

    def test_on_close_reminder_resets_reminder(self):
        self.task.set_reminder(self.reminder_date_time)
        self.reminder_controller.on_close_reminder_dialog(
            self.dummy_close_event(), show=False
        )
        self.assertEqual(date.DateTime(), self.task.reminder())

    def test_on_close_reminder_sets_reminder(self):
        self.task.set_reminder(self.reminder_date_time)
        self.reminder_controller.on_close_reminder_dialog(
            self.dummy_close_event(date.ONE_HOUR), show=False
        )
        self.assertTrue(
            abs(self.now_date_time + date.ONE_HOUR - self.task.reminder())
            < date.TimeDelta(seconds=5)
        )

    def test_snoozing_is_an_undo_step(self):
        # Every change to the file is (docs/UNDO_REDO.md, Design Intent)
        self.task.set_reminder(self.reminder_date_time)
        self.reminder_controller.on_close_reminder_dialog(
            self.dummy_close_event(date.ONE_HOUR), show=False
        )
        patterns.CommandHistory().undo()
        self.assertEqual(self.reminder_date_time, self.task.reminder())

    def test_on_close_may_open_task(self):
        self.task.set_reminder(self.reminder_date_time)
        frame = self.reminder_controller.on_close_reminder_dialog(
            self.dummy_close_event(open_after_close=True), show=False
        )
        self.assertTrue(frame)
