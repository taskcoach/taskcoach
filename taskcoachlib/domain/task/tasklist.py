"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2008 João Alexandre de Toledo <jtoledo@griffo.com.br>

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

from taskcoachlib.i18n import _
from taskcoachlib.domain import base
from taskcoachlib import help, operating_system
from . import task


class TaskListQueryMixin:
    def nr_of_tasks_per_status(self):
        statuses = [each_task.computed_status() for each_task in self]
        count = dict()
        for status in task.Task.possible_statuses():
            count[status] = statuses.count(status)
        return count


class TaskList(TaskListQueryMixin, base.Collection):
    new_item_menu_text = _("&New task...") + (
        "\tINSERT" if not operating_system.is_mac() else "\tCtrl+N"
    )
    new_item_help_text = help.task_new

    def nr_being_tracked(self):
        return len(self.tasks_being_tracked())

    def tasks_being_tracked(self):
        return [
            each_task for each_task in self if each_task.is_being_tracked()
        ]

    def efforts(self):
        result = []
        for each_task in self:
            result.extend(each_task.efforts())
        return result

    def original_length(self):
        """Provide a way for bypassing the __len__ method of
        decorators."""
        return len(list(self))

    def min_priority(self):
        return min(self.__all_priorities())

    def max_priority(self):
        return max(self.__all_priorities())

    def __all_priorities(self):
        return [task.priority() for task in self] or (0,)
