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

# For xml...

import os
import shutil
import glob
import math
import re
from taskcoachlib.domain import date
from taskcoachlib.filesystem import resourcelock
from .taskfile import SafeWriteFile
from taskcoachlib import patterns
from taskcoachlib.config import settings
import bz2
import hashlib

# Hack: indirect
from xml.etree import ElementTree as ET


def filename_sha(filename):
    return hashlib.sha1(filename.encode("UTF-8")).hexdigest()


def compress_file(src_name, dst_name):
    with open(src_name, "rb") as src:
        dst = bz2.BZ2File(dst_name, "w")
        try:
            shutil.copyfileobj(src, dst)
        finally:
            dst.close()


def backup_name(filename, saved=None):
    """The backup of the task file as saved on disk, named by when it
    was saved (its modification time, unless given) to the second: the
    Backup Manager lists the file as saved then
    (docs/PERSISTENCE_XML.md, Backups)."""
    if saved is None:
        saved = date.DateTime.fromtimestamp(os.path.getmtime(filename))
    return os.path.join(
        settings.backups_dir(),
        filename_sha(filename),
        saved.strftime("%Y%m%d%H%M%S.bak"),
    )


def back_up(filename, copyfile=compress_file):
    """Keep a copy of the task file as saved on disk, before it is
    overwritten; one kept already for that save stays."""
    _keep_copy(filename, backup_name(filename), copyfile)


def _keep_copy(filename, name, copyfile=compress_file):
    """Copy the file as the named backup, unless there is one. Whole or
    not at all: a copy cut short (disk full, killed) is not taken for
    one."""
    folder, base = os.path.split(name)
    os.makedirs(folder, exist_ok=True)
    if os.path.exists(name):
        return
    # Named so that no listing takes it for a backup
    temporary = os.path.join(folder, "." + base + ".tmp")
    try:
        copyfile(filename, temporary)
        os.replace(temporary, name)
    except BaseException:
        if os.path.exists(temporary):
            os.remove(temporary)
        raise


class BackupManifest:
    def __init__(self):
        xml_name = os.path.join(settings.backups_dir(), "backups.xml")
        if os.path.exists(xml_name):
            with open(xml_name, "rb") as fp:
                root = ET.parse(fp).getroot()
                self.__files = dict(
                    [
                        (node.attrib["sha"], node.text)
                        for node in root.findall("file")
                    ]
                )
        else:
            self.__files = dict()

    def save(self):
        root = ET.Element("backupfiles")
        for sha, filename in self.__files.items():
            node = ET.SubElement(root, "file")
            node.attrib["sha"] = sha
            node.text = filename
        with open(
            os.path.join(settings.backups_dir(), "backups.xml"),
            "wb",
        ) as fp:
            ET.ElementTree(root).write(fp)

    def list_files(self):
        return sorted(self.__files.values())

    def list_backups(self, filename):
        backups = list()
        for name in os.listdir(self.backup_path(filename)):
            try:
                comp = list(
                    map(
                        int,
                        [
                            name[0:4],
                            name[4:6],
                            name[6:8],
                            name[8:10],
                            name[10:12],
                            name[12:14],
                        ],
                    )
                )
            except ValueError:
                continue
            backups.append(date.DateTime(*tuple(comp)))
        return list(reversed(sorted(backups)))

    def has_backups(self, filename):
        return len(self.list_backups(filename)) != 0

    def backup_path(self, filename):
        path = os.path.join(settings.backups_dir(), filename_sha(filename))
        if not os.path.exists(path):
            os.makedirs(path)
        return path

    def add_file(self, filename):
        self.__files[filename_sha(filename)] = filename

    def restore_file(self, filename, date_time, dst_name):
        """Restore the backup of filename made at date_time as dst_name.
        dst_name is locked while it is written, so a file open in
        another Task Coach is never replaced (LockInUseError); it is
        backed up first, so a restore can be restored back, and
        replaced only once the whole backup was read."""
        sha = filename_sha(filename)
        src = bz2.BZ2File(
            os.path.join(
                settings.backups_dir(),
                sha,
                date_time.strftime("%Y%m%d%H%M%S.bak"),
            ),
            "r",
        )
        try:
            with resourcelock.holding(dst_name, "task file"):
                if os.path.exists(dst_name):
                    back_up(dst_name)
                    self.add_file(dst_name)
                    self.save()
                dst = SafeWriteFile(dst_name)
                try:
                    shutil.copyfileobj(src, dst)
                except BaseException:
                    dst.discard()
                    raise
                dst.close()
        finally:
            src.close()


class AutoBackup:
    """AutoBackup creates a backup copy of the task
    file before it is overwritten. To prevent the number of backups
    growing indefinitely, AutoBackup removes older backups."""

    min_nr_of_backup_files = 3  # Keep at least three backup files.
    max_nr_of_backup_files_to_remove_at_once = (
        3  # Slowly reduce the number of backups
    )

    def __init__(self, copyfile=compress_file):
        super().__init__()
        self.__copyfile = copyfile
        register = patterns.Publisher().register_observer
        register(
            self.on_task_file_about_to_save, event_type="taskfile.aboutToSave"
        )
        register(self.on_task_file_read, event_type="taskfile.justRead")

    def on_task_file_read(self, event):
        for task_file in event.sources():
            self.move_old_backups(task_file)

    def on_task_file_about_to_save(self, event):
        for task_file in event.sources():
            self.back_up_before_save(task_file)

    def move_old_backups(self, task_file):
        """Move the backups 1.x kept next to the task file, named
        <name>.<date>-<time>.tsk.bak, to its folder of backups
        (docs/PERSISTENCE_XML.md, Backups). Its own only: another
        file's backups, links, and one whose time has a backup already
        stay where they are."""

        if not task_file.filename():
            return

        # First add the file to the XML manifest.
        man = BackupManifest()
        man.add_file(task_file.filename())
        man.save()

        # Then move existing backups
        folder, base = os.path.split(task_file.filename())
        own_name = os.path.normcase(os.path.splitext(base)[0])
        rx = re.compile(r"(.*)\.(\d{8})-(\d{6})\.tsk\.bak", re.DOTALL)
        for name in os.listdir(folder or "."):
            match = rx.fullmatch(name)
            if not match or os.path.normcase(match.group(1)) != own_name:
                continue
            old_name = os.path.join(folder, name)
            new_name = os.path.join(
                man.backup_path(task_file.filename()),
                "%s%s.bak" % match.group(2, 3),
            )
            if (
                os.path.isfile(old_name)
                and not os.path.islink(old_name)
                and not os.path.exists(new_name)
            ):
                _keep_copy(old_name, new_name)
                os.remove(old_name)

    def back_up_before_save(self, task_file):
        """Just before a task file is about to be saved, and backups are
        on, create a backup and remove extraneous backup files."""
        if task_file.exists():
            self.create_backup(task_file)
            self.remove_extraneous_backup_files(task_file)

    def create_backup(self, task_file):
        back_up(task_file.filename(), self.__copyfile)

    def remove_extraneous_backup_files(
        self, task_file, remove=os.remove, glob=glob.glob
    ):
        backup_files = self.backup_files(task_file, glob)
        for _ in range(
            min(
                self.max_nr_of_backup_files_to_remove_at_once,
                self.number_of_extraneous_backup_files(backup_files),
            )
        ):
            try:
                remove(self.least_unique_backup_file(backup_files))
            except OSError:
                pass  # Ignore errors

    def number_of_extraneous_backup_files(self, backup_files):
        return max(
            0, len(backup_files) - self.max_nr_of_backup_files(backup_files)
        )

    def max_nr_of_backup_files(self, backup_files):
        """The maximum number of backup files we keep depends on the age
        of the oldest backup file. The older the oldest backup file
        (that is never removed), the more backup files we keep."""
        if not backup_files:
            return 0
        age = date.DateTime.now() - self.backup_date_time(backup_files[0])
        age_in_minutes = age.hours() * 60
        # We keep log(ageInMinutes) backups, but at least
        # min_nr_of_backup_files:
        return max(
            self.min_nr_of_backup_files, int(math.log(max(1, age_in_minutes)))
        )

    def least_unique_backup_file(self, backup_files):
        """Find the backupFile that is closest (in time) to its
        neighbors, i.e. that is the least unique. Ignore the oldest and
        newest backups."""
        assert len(backup_files) > self.min_nr_of_backup_files
        deltas = []
        for index in range(1, len(backup_files) - 1):
            delta = self.backup_date_time(
                backup_files[index + 1]
            ) - self.backup_date_time(backup_files[index - 1])
            deltas.append((delta, backup_files[index]))
        deltas.sort()
        return deltas[0][1]

    def backup_files(self, task_file, glob=glob.glob):
        sha = filename_sha(task_file.filename())
        root = os.path.join(settings.backups_dir(), sha)
        return sorted(glob("%s.bak" % os.path.join(root, "[0-9]" * 14)))

    @staticmethod
    def backup_date_time(backup_filename):
        """Parse the date and time from the filename and return a
        DateTime instance."""
        dt = os.path.split(backup_filename)[-1][:-4]
        parts = (
            int(part)
            for part in (
                dt[0:4],
                dt[4:6],
                dt[6:8],
                dt[8:10],
                dt[10:12],
                dt[12:14],
            )
        )
        return date.DateTime(*parts)
