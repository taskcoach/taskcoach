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

from taskcoachlib import persistence, patterns
from taskcoachlib.domain import task, category, date
from taskcoachlib.config import settings
from unittests import dummy
import os
import shutil
import tempfile
import test


class DummyFile:
    name = "testfile.tsk"
    encoding = "utf-8"

    def close(self, *args, **kwargs):
        pass

    def write(self, *args, **kwargs):
        pass


class DummyTaskFile(persistence.TaskFile):
    def __init__(self, *args, **kwargs):
        self.save_called = 0
        self.failing_saves = 0
        self._throw = False
        super().__init__(*args, **kwargs)

    def _read(self, *args, **kwargs):
        if self._throw:
            raise IOError
        else:
            content = (
                [task.Task()],
                [category.Category("category")],
                [],
            )
            return content, []  # No duplicate ids

    def exists(self, *args, **kwargs):
        return True

    def _open_for_read(self, *args, **kwargs):
        return DummyFile()

    def _open_for_write(self, *args, **kwargs):
        return DummyFile()

    def save(self, *args, **kwargs):
        if kwargs.get("doNotify", True):
            self.save_called += 1
        if self.failing_saves:
            self.failing_saves -= 1
            raise IOError("disk full")
        super().save(*args, **kwargs)

    def load(self, filename=None, throw=False, *args, **kwargs):
        self._throw = throw
        return super().load(filename, *args, **kwargs)


class AutoSaverTestCase(test.TestCase):
    def setUp(self):
        self.task_file = DummyTaskFile()
        self.auto_saver = persistence.AutoSaver()

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()
        del self.auto_saver  # Make sure AutoSaver is not observing task files

    def test_create(self):
        self.assertFalse(self.task_file.save_called)

    def test_file_changed_but_no_filename_and_auto_save_off(self):
        self.task_file.tasks().append(task.Task())
        self.auto_saver.on_idle(dummy.Event())
        self.assertFalse(self.task_file.save_called)

    def test_file_changed_but_auto_save_off(self):
        settings.set("file", "autosave", False)
        self.task_file.set_filename("whatever.tsk")
        self.task_file.tasks().append(task.Task())
        self.auto_saver.on_idle(dummy.Event())
        self.assertFalse(self.task_file.save_called)

    def test_file_changed_but_no_filename(self):
        settings.set("file", "autosave", True)
        self.task_file.tasks().append(task.Task())
        self.auto_saver.on_idle(dummy.Event())
        self.assertFalse(self.task_file.save_called)

    def test_file_changed(self):
        settings.set("file", "autosave", True)
        self.task_file.set_filename("whatever.tsk")
        self.task_file.tasks().append(task.Task())
        self.auto_saver.on_idle(dummy.Event())
        self.assertEqual(1, self.task_file.save_called)

    def test_save_as_does_not_trigger_auto_save(self):
        settings.set("file", "autosave", True)
        self.task_file.set_filename("whatever.tsk")
        self.task_file.saveas("newfilename.tsk")
        self.auto_saver.on_idle(dummy.Event())
        self.assertEqual(1, self.task_file.save_called)

    def test_close_does_not_trigger_auto_save(self):
        settings.set("file", "autosave", True)
        self.task_file.set_filename("whatever.tsk")
        self.task_file.tasks().append(task.Task())
        self.auto_saver.on_idle(dummy.Event())
        self.task_file.close()
        self.assertEqual(1, self.task_file.save_called)

    def test_load_does_not_trigger_auto_save(self):
        settings.set("file", "autosave", True)
        self.task_file.set_filename("whatever.tsk")
        self.task_file.load()
        self.auto_saver.on_idle(dummy.Event())
        self.assertFalse(self.task_file.save_called)

    def test_load_with_exception_does_not_trigger_auto_save(self):
        settings.set("file", "autosave", True)
        self.task_file.set_filename("whatever.tsk")
        try:
            self.task_file.load(throw=True)
        except IOError:
            pass
        self.auto_saver.on_idle(dummy.Event())
        self.assertFalse(self.task_file.save_called)

    def test_merge_does_trigger_auto_save(self):
        settings.set("file", "autosave", True)
        self.task_file.set_filename("whatever.tsk")
        self.task_file.merge("another-non-existing-file.tsk")
        self.auto_saver.on_idle(dummy.Event())
        self.assertEqual(1, self.task_file.save_called)

    def test_change_on_disk_pauses_auto_save(self):
        # Saving would replace another program's changes
        settings.set("file", "autosave", True)
        self.task_file.set_filename("whatever.tsk")
        self.task_file.changed_on_disk = lambda: True
        self.task_file.tasks().append(task.Task())
        self.auto_saver.on_idle(dummy.Event())
        self.assertFalse(self.task_file.save_called)


class AutoSaverRetryTest(test.TestCase):
    def setUp(self):
        super().setUp()
        self.task_file = DummyTaskFile()
        self.auto_saver = persistence.AutoSaver()
        self.auto_saver.RETRY_SECONDS = 0
        self.messages = []
        self.auto_saver._tell_user = self.messages.append
        settings.set("file", "autosave", True)
        self.task_file.set_filename("whatever.tsk")

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()

    def autosave(self):
        self.auto_saver.on_idle(dummy.Event())

    def next_second(self):
        # The Publisher drops events without a source
        patterns.Event("timer.second", self, date.DateTime.now()).send()
        self.autosave()

    def test_failed_autosave_is_tried_again(self):
        self.task_file.failing_saves = 1
        self.task_file.tasks().append(task.Task())
        self.autosave()
        self.next_second()
        self.assertEqual(2, self.task_file.save_called)
        self.assertFalse(self.task_file.need_save())

    def test_user_is_told_once_when_autosave_keeps_failing(self):
        self.task_file.failing_saves = 3
        self.task_file.tasks().append(task.Task())
        self.autosave()
        self.assertEqual([], self.messages)
        self.next_second()
        self.next_second()
        self.assertEqual(1, len(self.messages))
        self.assertIn("disk full", self.messages[0])

    def test_no_retry_after_saving_by_hand(self):
        self.task_file.failing_saves = 1
        self.task_file.tasks().append(task.Task())
        self.autosave()
        self.task_file.save()
        self.next_second()
        self.next_second()
        self.assertEqual(2, self.task_file.save_called)


class AutoSaverChangedOnDiskTest(test.TestCase):
    """Another program changed the file; the watcher did not report it
    (yet) when autosave runs."""

    def setUp(self):
        super().setUp()
        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory)
        self.filename = os.path.join(directory, "tasks.tsk")
        settings.set("file", "autosave", True)
        self.task_file = persistence.TaskFile()
        self.addCleanup(self.task_file.stop)
        self.addCleanup(self.task_file.close)
        self.task = task.Task(subject="ours")
        self.task_file.tasks().append(self.task)
        self.task_file.set_filename(self.filename)
        self.task_file.save()
        self.auto_saver = persistence.AutoSaver()
        self.noticed = test.ChangeRecorder("taskfile.changed")

    def add_their_task(self):
        theirs = persistence.TaskFile(read_only=True)
        try:
            theirs.load(self.filename)
            theirs.tasks().append(task.Task(subject="theirs"))
            theirs.save()
        finally:
            theirs.close()
            theirs.stop()

    def subjects_on_disk(self):
        on_disk = persistence.TaskFile(read_only=True)
        try:
            on_disk.load(self.filename)
            return sorted(each.subject() for each in on_disk.tasks())
        finally:
            on_disk.close()
            on_disk.stop()

    def test_auto_save_tells_the_user_and_pauses(self):
        self.task.set_subject("ours, changed")
        self.add_their_task()
        self.auto_saver.on_idle(dummy.Event())
        self.assertEqual(
            ([self.task_file], ["ours", "theirs"]),
            (self.noticed, self.subjects_on_disk()),
        )

    def test_auto_save_saves_the_merge(self):
        self.add_their_task()
        self.task_file.check_disk()
        self.task.set_subject("ours, changed")
        self.task_file.merge_changes_on_disk()
        self.auto_saver.on_idle(dummy.Event())
        self.assertEqual(
            (False, ["ours, changed", "theirs"]),
            (self.task_file.need_save(), self.subjects_on_disk()),
        )
