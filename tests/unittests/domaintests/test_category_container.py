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
from taskcoachlib.domain import category, task


class CategoryContainerTest(test.TestCase):
    def setUp(self):
        self.categories = category.CategoryList()
        self.category = category.Category("Unfiltered category")
        self.filtered_category = category.Category(
            "Filtered category", filtered=True
        )

    def test_add_existing_category_without_tasks(self):
        self.categories.append(self.category)
        self.categories.append(category.Category(self.category.subject()))
        self.assertEqual(2, len(self.categories))

    def test_add_category_with_categorizable(self):
        a_task = task.Task()
        a_task.add_category(self.category)
        self.categories.append(self.category)
        self.assertEqual(set([self.category]), a_task.categories())

    def test_remove_category_with_task(self):
        a_task = task.Task()
        self.categories.append(self.category)
        a_task.add_category(self.category)
        self.categories.remove_items([self.category])
        self.assertFalse(a_task.categories())

    def test_filtered_categories_when_categories_is_empty(self):
        self.assertFalse(self.categories.filtered_categories())

    def test_filtered_categories_after_adding_one_unfiltered_category(self):
        self.categories.append(self.category)
        self.assertFalse(self.categories.filtered_categories())

    def test_filtered_categories_after_adding_one_filtered_category(self):
        self.categories.append(self.filtered_category)
        self.assertEqual(
            [self.filtered_category], self.categories.filtered_categories()
        )

    def test_filtered_categories_after_adding_unfiltered_one_and_filtering_it(
        self,
    ):
        self.categories.append(self.category)
        self.category.set_filtered(True)
        self.assertEqual(
            [self.category], self.categories.filtered_categories()
        )

    def test_filtered_categories_after_removing_one_unfiltered_category(self):
        self.categories.append(self.category)
        self.categories.remove(self.category)
        self.assertFalse(self.categories.filtered_categories())

    def test_filtered_categories_after_removing_one_filtered_category(self):
        self.categories.append(self.filtered_category)
        self.categories.remove(self.filtered_category)
        self.assertFalse(self.categories.filtered_categories())

    def test_filtered_categories_after_adding_filtered_and_unfiltered_one(
        self,
    ):
        self.categories.extend([self.category, self.filtered_category])
        self.assertEqual(
            [self.filtered_category], self.categories.filtered_categories()
        )

    def test_filtered_categories_after_adding_two_and_filtering_both(
        self,
    ):
        self.categories.extend([self.category, self.filtered_category])
        self.category.set_filtered(True)
        self.assertEqual(2, len(self.categories.filtered_categories()))

    def test_filtered_categories_after_adding_two_and_filtering_none(
        self,
    ):
        self.categories.extend([self.category, self.filtered_category])
        self.filtered_category.set_filtered(False)
        self.assertFalse(self.categories.filtered_categories())

    def test_reset_all_filtered_categories(self):
        self.categories.extend([self.category, self.filtered_category])
        self.categories.reset_all_filtered_categories()
        self.assertFalse(self.filtered_category.is_filtered())
