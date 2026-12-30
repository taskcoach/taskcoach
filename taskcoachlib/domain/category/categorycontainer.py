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

from taskcoachlib.domain import base
from taskcoachlib import patterns


class CategoryList(base.Collection):
    @patterns.event_source
    def extend(self, categories, event=None):
        super().extend(categories, event=event)
        for category in self._composites_and_all_children(categories):
            category.enter_file(event=event)

    @patterns.event_source
    def remove_items(self, categories, event=None):
        super().remove_items(categories, event=event)
        for category in self._composites_and_all_children(categories):
            category.leave_file(event=event)

    def find_category_by_name(self, name):
        for category in self:
            recursive = " -> " in name
            if category.subject(recursive=recursive) == name:
                return category
        return None

    @property
    def has_category_filters(self):
        return bool(self.filtered_categories())

    def filtered_categories(self):
        return [category for category in self if category.is_filtered()]

    @patterns.event_source
    def reset_all_filtered_categories(self, event=None):
        for category in self:
            category.set_filtered(False, event=event)
