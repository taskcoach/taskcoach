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

from taskcoachlib.persistence.icalendar import ical
from taskcoachlib.persistence.allitems import all_items
from taskcoachlib.domain import task
from taskcoachlib import meta


def extended_with_ancestors(selection):
    extended_selection = selection[:]
    for item in selection:
        for ancestor in item.ancestors():
            if ancestor not in extended_selection:
                extended_selection.append(ancestor)
    return extended_selection


class ICalendarWriter:
    # Constants for "All" export options (must match export.py)
    ALL_TASKS = "ALL_TASKS"
    ALL_EFFORTS = "ALL_EFFORTS"

    def __init__(self, fd, filename=None):
        self.__fd = fd

    def write(
        self,
        viewer,
        selection_only=False,
        selected_fields=None,
        task_file=None,
    ):
        """Write items to iCalendar format.

        Args:
            viewer: The viewer to export from, or ALL_TASKS/ALL_EFFORTS
                constant
            selection_only: If True, only export selected items (ignored
                for ALL_*)
            selected_fields: Set of field keys to export
            task_file: The task file (required for ALL_* export)
        """
        # Handle "All" export options
        if viewer in (self.ALL_TASKS, self.ALL_EFFORTS):
            if task_file is None:
                return 0
            items = all_items(task_file, viewer)
        else:
            # Normal viewer-based export
            items = viewer.visible_items()
            if selection_only:
                selection = viewer.curselection()
                if viewer.is_tree_viewer():
                    selection = extended_with_ancestors(selection)
                items = [item for item in items if item in selection]

        return self.write_items(items, selected_fields=selected_fields)

    def write_items(self, items, selected_fields=None):
        """Write a list of items to iCalendar format.

        Args:
            items: List of tasks or efforts to export
            selected_fields: Set of field keys to export
        """
        self.__fd.write("BEGIN:VCALENDAR\r\n")
        self._write_meta_data()
        count = 0
        for item in items:
            if isinstance(item, task.Task):
                self.__fd.write(
                    ical.vcal_from_task(
                        item, encoding=False, selected_fields=selected_fields
                    )
                )
            else:
                self.__fd.write(
                    ical.vcal_from_effort(
                        item, encoding=False, selected_fields=selected_fields
                    )
                )
            count += 1
        self.__fd.write("END:VCALENDAR\r\n")
        return count

    def _write_meta_data(self):
        self.__fd.write("VERSION:2.0\r\n")
        domain = meta.url[len("http://") :].strip("/")
        self.__fd.write(
            "PRODID:-//%s//NONSGML %s V%s//EN\r\n"
            % (domain, meta.name, meta.version)
        )
