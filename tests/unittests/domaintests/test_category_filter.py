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
from taskcoachlib.domain import task, category
from taskcoachlib.config import settings

# The tests below test the category filter. Different fixtures are
# defined for different combinations of tasks and categories. Each
# fixture is then subclassed by a <Fixture>InListMode and a
# <Fixture>InTreeMode class since we want to run the tests in both
# list and tree mode.


class CategoryFilterHelpersMixin:
    def set_filter_on_any_category(self):
        settings.set("view", "categoryfiltermatchall", False)

    def set_filter_on_all_categories(self):
        settings.set("view", "categoryfiltermatchall", True)

    def link(self, category, categorizable):
        categorizable.add_category(category)

    def assert_child_task_is_filtered(self):
        self.assertEqual(
            set(
                [self.child_task, self.parent_task]
                if self.tree_mode
                else [self.child_task]
            ),
            set(self.filter),
        )

    def assert_filter_hides_nothing(self):
        self.assertEqual(set(self.tasks), set(self.filter))

    def assert_filter_hides_everything(self):
        self.assertFalse(self.filter)


class Fixture(CategoryFilterHelpersMixin):
    tree_mode = False

    def setUp(self):
        self.categories = category.CategoryList(self.create_categories())
        self.tasks = task.TaskList(self.create_tasks())
        self.categorize()
        self.filter = category.filter.CategoryFilter(
            self.tasks,
            categories=self.categories,
            tree_mode=self.tree_mode,
        )

    def create_tasks(self):
        return []

    def create_categories(self):
        return []

    def categorize(self):
        pass

    # Common tests that should pass for all fixtures

    def test_filter_contains_all_items_when_not_filtering(self):
        self.assertEqual(self.filter.original_length(), len(self.filter))

    def test_filter_original_length_equals_task_count_when_not_filtering(
        self,
    ):
        self.assertEqual(self.filter.original_length(), len(self.tasks))

    def test_filter_contains_no_items_when_removing_original_items(self):
        self.tasks.clear()
        self.assertEqual(0, self.filter.original_length())

    def test_filter_length_is_smaller_or_equal_than_original_length(self):
        self.assertTrue(len(self.filter) <= self.filter.original_length())

    def test_filter_is_empty_when_filtering_on_category_without_categorizables(
        self,
    ):
        empty_category = category.Category("empty")
        self.categories.append(empty_category)
        empty_category.set_filtered()
        self.assertFalse(self.filter)

    def test_filter_contains_all_items_after_removing_filtered_empty_category(
        self,
    ):
        empty_category = category.Category("empty")
        self.categories.append(empty_category)
        empty_category.set_filtered()
        self.categories.remove(empty_category)
        self.assert_filter_hides_nothing()

    def test_filter_contains_all_items_after_filtering_and_unfiltering(
        self,
    ):
        a_category = list(self.categories)[0]
        a_category.set_filtered()
        a_category.set_filtered(False)
        self.assert_filter_hides_nothing()

    def test_filter_contains_all_after_unfiltering_an_unfiltered_category(
        self,
    ):
        a_category = list(self.categories)[0]
        a_category.set_filtered(False)
        self.assert_filter_hides_nothing()

    def test_filter_contains_all_matching_any_with_no_category_filtered(
        self,
    ):
        self.set_filter_on_any_category()
        self.assert_filter_hides_nothing()

    def test_filter_contains_all_matching_all_with_no_category_filtered(
        self,
    ):
        self.set_filter_on_all_categories()
        self.assert_filter_hides_nothing()

    def test_filter_contains_new_task_of_filtered_category(
        self,
    ):
        a_category = list(self.categories)[0]
        a_category.set_filtered()
        new_task = task.Task()
        new_task.add_category(a_category)
        self.tasks.append(new_task)
        self.assertTrue(new_task in self.filter)

    def test_filter_contains_new_task_of_filtered_category_after_removal(
        self,
    ):
        a_category = list(self.categories)[0]
        a_category.set_filtered()
        new_task = task.Task()
        new_task.add_category(a_category)
        self.tasks.append(new_task)
        self.tasks.remove(new_task)
        self.assertFalse(new_task in self.filter)

    def test_filter_has_no_tasks_with_all_categories_and_an_empty_one(
        self,
    ):
        empty_category = category.Category("empty")
        self.categories.append(empty_category)
        for each_category in self.categories:
            each_category.set_filtered()
        self.set_filter_on_all_categories()
        self.assert_filter_hides_everything()


class OneCategoryFixture(Fixture):
    def create_categories(self):
        self.category = category.Category("category")
        return [self.category]

    def test_filter_is_empty_when_no_categories_are_filtered(self):
        self.assertEqual(0, len(self.filter))

    def test_filter_is_empty_when_category_is_filtered(self):
        self.category.set_filtered()
        self.assertEqual(0, len(self.filter))


class OneCategoryFilterInListModeTest(OneCategoryFixture, test.TestCase):
    tree_mode = False


class OneCategoryFilterInTreeModeTest(OneCategoryFixture, test.TestCase):
    tree_mode = True


class OneCategoryAndOneTaskFixture(Fixture):
    def create_categories(self):
        self.category = category.Category("category")
        return [self.category]

    def create_tasks(self):
        self.task = task.Task("task")
        return [self.task]

    def test_filter_contains_uncategorized_task_when_none_filtered(
        self,
    ):
        self.assert_filter_hides_nothing()

    def test_filter_hides_uncategorized_task_when_category_filtered(
        self,
    ):
        self.category.set_filtered()
        self.assert_filter_hides_everything()

    def test_filter_contains_categorized_task_when_category_is_filtered(
        self,
    ):
        self.link(self.category, self.task)
        self.category.set_filtered()
        self.assert_filter_hides_nothing()


class OneCategoryAndOneTaskInListModeTest(
    OneCategoryAndOneTaskFixture, test.TestCase
):
    tree_mode = False


class OneCategoryAndOneTaskInTreeModeTest(
    OneCategoryAndOneTaskFixture, test.TestCase
):
    tree_mode = True


class OneCategoryAndTwoTasksFixture(Fixture):
    def create_categories(self):
        self.category = category.Category("category")
        return [self.category]

    def create_tasks(self):
        self.task1 = task.Task("task1")
        self.task2 = task.Task("task2")
        return [self.task1, self.task2]

    def test_filter_contains_uncategorized_tasks_when_not_filtered(
        self,
    ):
        self.assert_filter_hides_nothing()

    def test_filter_contains_no_uncategorized_tasks_when_category_is_filtered(
        self,
    ):
        self.category.set_filtered()
        self.assert_filter_hides_everything()

    def test_filter_contains_categorized_task_when_category_is_filtered(
        self,
    ):
        self.category.set_filtered()
        self.link(self.category, self.task1)
        self.assertEqual([self.task1], list(self.filter))

    def test_filter_contains_categorized_tasks_when_category_is_filtered(
        self,
    ):
        self.category.set_filtered()
        self.link(self.category, self.task1)
        self.link(self.category, self.task2)
        self.assert_filter_hides_nothing()

    def count_resets(self):
        resets = []
        reset = self.filter.reset
        self.filter.reset = lambda *args, **kwargs: (
            resets.append(1),
            reset(*args, **kwargs),
        )
        return resets

    def test_assigning_an_unfiltered_category_refilters_nothing(self):
        resets = self.count_resets()
        self.link(self.category, self.task1)
        self.assertEqual([], resets)

    def test_assigning_a_subcategory_of_a_filtered_one_refilters(self):
        subcategory = category.Category("subcategory")
        self.category.add_child(subcategory)
        self.category.set_filtered()
        resets = self.count_resets()
        self.link(subcategory, self.task1)
        self.assertEqual(
            (True, [self.task1]), (bool(resets), list(self.filter))
        )


class OneCategoryAndTwoTasksInListModeTest(
    OneCategoryAndTwoTasksFixture, test.TestCase
):
    tree_mode = False


class OneCategoryAndTwoTasksInTreeModeTest(
    OneCategoryAndTwoTasksFixture, test.TestCase
):
    tree_mode = True


class TwoCategoriesAndOneTaskFixture(Fixture):
    def create_categories(self):
        self.category1 = category.Category("category1")
        self.category2 = category.Category("category2")
        return [self.category1, self.category2]

    def create_tasks(self):
        self.task = task.Task("task")
        return [self.task]

    def categorize(self):
        self.link(self.category1, self.task)

    def test_filter_contains_task_matching_any_with_both_filtered(
        self,
    ):
        self.set_filter_on_any_category()
        self.category1.set_filtered()
        self.category2.set_filtered()
        self.assert_filter_hides_nothing()

    def test_filter_hides_task_matching_all_with_both_filtered(
        self,
    ):
        self.set_filter_on_all_categories()
        self.category1.set_filtered()
        self.category2.set_filtered()
        self.assert_filter_hides_everything()


class TwoCategoriesAndOneTaskInListModeTest(
    TwoCategoriesAndOneTaskFixture, test.TestCase
):
    tree_mode = False


class TwoCategoriesAndOneTaskInTreeModeTest(
    TwoCategoriesAndOneTaskFixture, test.TestCase
):
    tree_mode = True


class TwoCategoriesAndTwoTasksFixture(Fixture):
    def create_categories(self):
        self.category1 = category.Category("category1")
        self.category2 = category.Category("category2")
        return [self.category1, self.category2]

    def create_tasks(self):
        self.task1 = task.Task("task1")
        self.task2 = task.Task("task2")
        return [self.task1, self.task2]

    def test_filter_contains_uncategorized_tasks_when_not_filtered(
        self,
    ):
        self.assert_filter_hides_nothing()

    def test_filter_contains_no_uncategorized_tasks_when_category_is_filtered(
        self,
    ):
        self.category1.set_filtered()
        self.assert_filter_hides_everything()

    def test_filter_contains_no_uncategorized_tasks_when_any_filtered(
        self,
    ):
        self.set_filter_on_any_category()
        self.category1.set_filtered()
        self.category2.set_filtered()
        self.assert_filter_hides_everything()

    def test_filter_contains_no_uncategorized_tasks_when_all_filtered(
        self,
    ):
        self.set_filter_on_all_categories()
        self.category1.set_filtered()
        self.category2.set_filtered()
        self.assert_filter_hides_everything()

    def test_filter_contains_categorized_task_when_any_category_is_filtered(
        self,
    ):
        self.link(self.category1, self.task1)
        self.set_filter_on_any_category()
        self.category1.set_filtered()
        self.category2.set_filtered()
        self.assertEqual([self.task1], list(self.filter))

    def test_filter_hides_categorized_task_when_all_categories_filtered(
        self,
    ):
        self.link(self.category1, self.task1)
        self.set_filter_on_all_categories()
        self.category1.set_filtered()
        self.category2.set_filtered()
        self.assert_filter_hides_everything()

    def test_filter_contains_categorized_task_when_filtering_by_that_category(
        self,
    ):
        self.link(self.category1, self.task1)
        self.category1.set_filtered()
        self.assertEqual([self.task1], list(self.filter))

    def test_filter_hides_categorized_task_filtering_by_another_category(
        self,
    ):
        self.link(self.category1, self.task1)
        self.category2.set_filtered()
        self.assert_filter_hides_everything()

    def test_filter_contains_categorized_tasks_when_filtering_by_that_category(
        self,
    ):
        self.category1.set_filtered()
        self.link(self.category1, self.task1)
        self.link(self.category1, self.task2)
        self.assert_filter_hides_nothing()

    def test_filter_contains_categorized_tasks_when_filtering_by_any_category(
        self,
    ):
        self.set_filter_on_any_category()
        self.category1.set_filtered()
        self.category2.set_filtered()
        self.link(self.category1, self.task1)
        self.link(self.category1, self.task2)
        self.assert_filter_hides_nothing()

    def test_filter_hides_categorized_tasks_filtering_by_all_categories(
        self,
    ):
        self.set_filter_on_all_categories()
        self.category1.set_filtered()
        self.category2.set_filtered()
        self.link(self.category1, self.task1)
        self.link(self.category1, self.task2)
        self.assert_filter_hides_everything()


class TwoCategoriesAndTwoTasksInListModeTest(
    TwoCategoriesAndTwoTasksFixture, test.TestCase
):
    tree_mode = False


class TwoCategoriesAndTwoTasksInTreeModeTest(
    TwoCategoriesAndTwoTasksFixture, test.TestCase
):
    tree_mode = True


class OneCategoryAndParentAndChildTaskFixture(Fixture):
    def create_categories(self):
        self.category = category.Category("category")
        return [self.category]

    def create_tasks(self):
        self.parent_task = task.Task("parent")
        self.child_task = task.Task("child")
        self.parent_task.add_child(self.child_task)
        self.child_task.set_parent(self.parent_task)
        return [self.parent_task, self.child_task]

    def test_filter_contains_child_when_parent_is_categorized_and_filtered(
        self,
    ):
        self.link(self.category, self.parent_task)
        self.category.set_filtered()
        self.assert_filter_hides_nothing()

    def test_filter_contains_parent_of_filtered_child_only_in_tree_mode(
        self,
    ):
        self.link(self.category, self.child_task)
        self.category.set_filtered()
        self.assertEqual(2 if self.tree_mode else 1, len(self.filter))


class OneCategoryAndParentAndChildTaskInListModeTest(
    OneCategoryAndParentAndChildTaskFixture, test.TestCase
):
    tree_mode = False


class OneCategoryAndParentAndChildTaskInTreeModeTest(
    OneCategoryAndParentAndChildTaskFixture, test.TestCase
):
    tree_mode = True


class TwoCategoriesAndParentAndChildTaskFixture(Fixture):
    def create_categories(self):
        self.category1 = category.Category("category1")
        self.category2 = category.Category("category2")
        return [self.category1, self.category2]

    def create_tasks(self):
        self.parent_task = task.Task("parent")
        self.child_task = task.Task("child")
        self.parent_task.add_child(self.child_task)
        self.child_task.set_parent(self.parent_task)
        return [self.parent_task, self.child_task]

    def categorize(self):
        self.link(self.category1, self.parent_task)
        self.link(self.category2, self.child_task)

    def test_filter_contains_parent_and_child_matching_any_of_both(
        self,
    ):
        self.set_filter_on_any_category()
        self.category1.set_filtered()
        self.category2.set_filtered()
        self.assert_filter_hides_nothing()

    def test_filter_contains_parent_and_child_matching_all_of_both(
        self,
    ):
        self.set_filter_on_all_categories()
        self.category1.set_filtered()
        self.category2.set_filtered()
        self.assert_child_task_is_filtered()


class TwoCategoriesAndParentAndChildTaskInListModeTest(
    TwoCategoriesAndParentAndChildTaskFixture, test.TestCase
):
    tree_mode = False


class TwoCategoriesAndParentAndChildTaskInTreeModeTest(
    TwoCategoriesAndParentAndChildTaskFixture, test.TestCase
):
    tree_mode = True


class ParentAndChildCategoryAndParentAndChildTaskFixture(Fixture):
    def create_categories(self):
        self.parent_category = category.Category("parent")
        self.child_category = category.Category("child")
        self.parent_category.add_child(self.child_category)
        self.child_category.set_parent(self.parent_category)
        return [self.parent_category, self.child_category]

    def create_tasks(self):
        self.parent_task = task.Task("parent")
        self.child_task = task.Task("child")
        self.parent_task.add_child(self.child_task)
        self.child_task.set_parent(self.parent_task)
        return [self.parent_task, self.child_task]

    def test_filter_parent_task_in_parent_category_parent_filtered_shows_both(
        self,
    ):
        self.link(self.parent_category, self.parent_task)
        self.parent_category.set_filtered()
        self.assert_filter_hides_nothing()

    def test_filter_parent_task_in_parent_category_child_filtered_shows_none(
        self,
    ):
        self.link(self.parent_category, self.parent_task)
        self.child_category.set_filtered()
        self.assert_filter_hides_everything()

    def test_filter_parent_task_in_child_category_parent_filtered_shows_both(
        self,
    ):
        self.link(self.child_category, self.parent_task)
        self.parent_category.set_filtered()
        self.assert_filter_hides_nothing()

    def test_filter_parent_task_in_child_category_child_filtered_shows_both(
        self,
    ):
        self.link(self.child_category, self.parent_task)
        self.child_category.set_filtered()
        self.assert_filter_hides_nothing()

    def test_filter_child_task_in_parent_category_parent_filtered_shows_child(
        self,
    ):
        self.link(self.parent_category, self.child_task)
        self.parent_category.set_filtered()
        self.assert_child_task_is_filtered()

    def test_filter_child_task_in_parent_category_child_filtered_shows_none(
        self,
    ):
        self.link(self.parent_category, self.child_task)
        self.child_category.set_filtered()
        self.assert_filter_hides_everything()

    def test_filter_child_task_in_child_category_parent_filtered_shows_child(
        self,
    ):
        self.link(self.child_category, self.child_task)
        self.parent_category.set_filtered()
        self.assert_child_task_is_filtered()

    def test_filter_child_task_in_child_category_child_filtered_shows_child(
        self,
    ):
        self.link(self.child_category, self.child_task)
        self.child_category.set_filtered()
        self.assert_child_task_is_filtered()

    def test_filter_parent_task_in_child_category_both_filtered_shows_both(
        self,
    ):
        self.set_filter_on_all_categories()
        self.link(self.child_category, self.parent_task)
        self.parent_category.set_filtered()
        self.child_category.set_filtered()
        self.assert_filter_hides_nothing()

    def test_filter_child_task_in_child_category_both_filtered_shows_child(
        self,
    ):
        self.set_filter_on_all_categories()
        self.link(self.child_category, self.child_task)
        self.parent_category.set_filtered()
        self.child_category.set_filtered()
        self.assert_child_task_is_filtered()


class ParentAndChildCategoryAndParentAndChildTaskInListModeTest(
    ParentAndChildCategoryAndParentAndChildTaskFixture, test.TestCase
):
    tree_mode = False


class ParentAndChildCategoryAndParentAndChildTaskInTreeModeTest(
    ParentAndChildCategoryAndParentAndChildTaskFixture, test.TestCase
):
    tree_mode = True


class ParentAndChildCategoryAndParentAndGrandChildTaskFixture(Fixture):
    def create_categories(self):
        self.parent_category = category.Category("parent")
        self.child_category = category.Category("child")
        self.parent_category.add_child(self.child_category)
        self.child_category.set_parent(self.parent_category)
        return [self.parent_category, self.child_category]

    def create_tasks(self):
        self.parent_task = task.Task("parent")
        self.child_task = task.Task("child")
        self.grand_child_task = task.Task("grandchild")
        self.parent_task.add_child(self.child_task)
        self.child_task.set_parent(self.parent_task)
        self.child_task.add_child(self.grand_child_task)
        self.grand_child_task.set_parent(self.child_task)
        return [self.parent_task, self.child_task, self.grand_child_task]

    def test_filter_parent_task_in_filtered_child_category_shows_all(
        self,
    ):
        self.link(self.child_category, self.parent_task)
        self.parent_category.set_filtered()
        self.assert_filter_hides_nothing()

    def test_filter_parent_task_in_child_category_all_filtered_shows_all(
        self,
    ):
        self.set_filter_on_all_categories()
        self.link(self.child_category, self.parent_task)
        self.parent_category.set_filtered()
        self.child_category.set_filtered()
        self.assert_filter_hides_nothing()

    def test_filter_child_in_child_category_parent_filtered_shows_grandchild(
        self,
    ):
        self.link(self.child_category, self.child_task)
        self.parent_category.set_filtered()
        self.assertTrue(self.grand_child_task in self.filter)

    def test_filter_child_in_child_category_all_filtered_shows_grandchild(
        self,
    ):
        self.set_filter_on_all_categories()
        self.link(self.child_category, self.child_task)
        self.parent_category.set_filtered()
        self.child_category.set_filtered()
        self.assertTrue(self.grand_child_task in self.filter)

    def test_parent_filter_shows_grandparent_of_grandchild_in_child_category(
        self,
    ):
        self.link(self.child_category, self.grand_child_task)
        self.parent_category.set_filtered()
        self.assertEqual(
            (
                set(self.tasks)
                if self.tree_mode
                else set([self.grand_child_task])
            ),
            set(self.filter),
        )


class ParentAndChildCategoryAndParentAndGrandChildTaskInListModeTest(
    ParentAndChildCategoryAndParentAndGrandChildTaskFixture, test.TestCase
):
    tree_mode = False


class ParentAndChildCategoryAndParentAndGrandChildTaskInTreeModeTest(
    ParentAndChildCategoryAndParentAndGrandChildTaskFixture, test.TestCase
):
    tree_mode = True


class TwoCategoriesAndParentAndGrandChildTaskFixture(Fixture):
    def create_categories(self):
        self.category1 = category.Category("category1")
        self.category2 = category.Category("category2")
        return [self.category1, self.category2]

    def create_tasks(self):
        self.parent_task = task.Task("parent")
        self.child_task = task.Task("child")
        self.grand_child_task = task.Task("grandchild")
        self.parent_task.add_child(self.child_task)
        self.child_task.set_parent(self.parent_task)
        self.child_task.add_child(self.grand_child_task)
        self.grand_child_task.set_parent(self.child_task)
        return [self.parent_task, self.child_task, self.grand_child_task]

    def categorize(self):
        self.link(self.category1, self.parent_task)
        self.link(self.category2, self.grand_child_task)

    def test_filter_contains_grand_child_when_filtering_on_all_categories(
        self,
    ):
        self.set_filter_on_all_categories()
        self.category1.set_filtered()
        self.category2.set_filtered()
        self.assertEqual(
            (
                set(self.tasks)
                if self.tree_mode
                else set([self.grand_child_task])
            ),
            set(self.filter),
        )

    def test_filter_contains_grand_child_when_filtering_on_any_category(
        self,
    ):
        self.set_filter_on_any_category()
        self.category1.set_filtered()
        self.category2.set_filtered()
        self.assert_filter_hides_nothing()


class TwoCategoriesAndParentAndGrandChildTaskInListModeTest(
    TwoCategoriesAndParentAndGrandChildTaskFixture, test.TestCase
):
    tree_mode = False


class TwoCategoriesAndParentAndGrandChildTaskInTreeModeTest(
    TwoCategoriesAndParentAndGrandChildTaskFixture, test.TestCase
):
    tree_mode = True


class TwoCategoriesAndParentWithTwoChildTasksFixture(Fixture):
    def create_categories(self):
        self.category1 = category.Category("category1")
        self.category2 = category.Category("category2")
        return [self.category1, self.category2]

    def create_tasks(self):
        self.parent_task = task.Task("parent")
        self.child1_task = task.Task("child1")
        self.child2_task = task.Task("child2")
        self.parent_task.add_child(self.child1_task)
        self.parent_task.add_child(self.child2_task)
        self.child1_task.set_parent(self.parent_task)
        self.child2_task.set_parent(self.parent_task)
        return [self.parent_task, self.child1_task, self.child2_task]

    def categorize(self):
        self.link(self.category1, self.child1_task)
        self.link(self.category2, self.child2_task)

    def test_filter_all_shows_none_with_children_in_different_categories(
        self,
    ):
        self.set_filter_on_all_categories()
        self.category1.set_filtered()
        self.category2.set_filtered()
        self.assert_filter_hides_everything()

    def test_filter_any_shows_all_with_children_in_different_categories(
        self,
    ):
        self.set_filter_on_any_category()
        self.category1.set_filtered()
        self.category2.set_filtered()
        self.assertEqual(3 if self.tree_mode else 2, len(self.filter))

    def test_filter_hides_unfiltered_child(self):
        self.category1.set_filtered()
        self.assertFalse(self.child2_task in self.filter)


class TwoCategoriesAndParentWithTwoChildTasksInListModeTest(
    TwoCategoriesAndParentWithTwoChildTasksFixture, test.TestCase
):
    tree_mode = False


class TwoCategoriesAndParentWithTwoChildTasksInTreeModeTest(
    TwoCategoriesAndParentWithTwoChildTasksFixture, test.TestCase
):
    tree_mode = True


class ParentAndChildCategoryAndOneTaskFixture(Fixture):
    def create_categories(self):
        self.parent_category = category.Category("parent")
        self.child_category = category.Category("child")
        self.parent_category.add_child(self.child_category)
        self.child_category.set_parent(self.parent_category)
        return [self.parent_category, self.child_category]

    def create_tasks(self):
        self.task = task.Task("task")
        return [self.task]

    def test_filter_hides_task_with_child_category_when_parent_filtered(
        self,
    ):
        self.link(self.parent_category, self.task)
        self.child_category.set_filtered()
        self.assertFalse(self.filter)

    def test_filter_shows_task_with_parent_category_when_child_filtered(
        self,
    ):
        self.link(self.child_category, self.task)
        self.parent_category.set_filtered()
        self.assert_filter_hides_nothing()

    def test_filter_shows_task_with_both_categories_when_any_filtered(
        self,
    ):
        self.set_filter_on_any_category()
        self.link(self.parent_category, self.task)
        self.link(self.child_category, self.task)
        self.parent_category.set_filtered()
        self.child_category.set_filtered()
        self.assert_filter_hides_nothing()

    def test_filter_shows_task_with_both_categories_when_all_filtered(
        self,
    ):
        self.set_filter_on_all_categories()
        self.link(self.parent_category, self.task)
        self.link(self.child_category, self.task)
        self.parent_category.set_filtered()
        self.child_category.set_filtered()
        self.assert_filter_hides_nothing()


class ParentAndChildCategoryAndTaskInListModeTest(
    ParentAndChildCategoryAndOneTaskFixture, test.TestCase
):
    tree_mode = False


class ParentAndChildCategoryAndTaskInTreeModeTest(
    ParentAndChildCategoryAndOneTaskFixture, test.TestCase
):
    tree_mode = True


class CategoryFilterAndViewFilterFixtureAndCommonTestsMixin(
    CategoryFilterHelpersMixin
):
    def setUp(self):
        self.parent = task.Task("parent task")
        self.parent.set_should_mark_completed_when_all_children_completed(
            False
        )
        self.child = task.Task("child task")
        self.child.set_completion_date_time()
        self.child_category = category.Category("child category")
        self.child.add_category(self.child_category)
        self.parent.add_child(self.child)
        self.tasks = task.TaskList([self.parent, self.child])
        self.categories = category.CategoryList([self.child_category])
        self.view_filter = task.filter.ViewFilter(
            self.tasks, tree_mode=self.tree_mode
        )
        self.category_filter = category.filter.CategoryFilter(
            self.view_filter,
            categories=self.categories,
            tree_mode=self.tree_mode,
        )

    def test_that_parent_is_hidden_when_hidden_completed_child_is_filtered(
        self,
    ):
        self.view_filter.hide_task_status(task.status.completed)
        self.assertEqual(1, len(self.view_filter))
        self.child_category.set_filtered(True)
        self.assertEqual(0, len(self.category_filter))

    def test_that_parent_is_shown_when_hidden_completed_child_is_unfiltered(
        self,
    ):
        self.view_filter.hide_task_status(task.status.completed)
        self.child_category.set_filtered(True)
        self.assertEqual(0, len(self.category_filter))
        self.child_category.set_filtered(False)
        self.assertEqual(1, len(self.category_filter))

    def test_that_parent_is_hidden_when_filtered_completed_child_is_hidden(
        self,
    ):
        self.child_category.set_filtered(True)
        self.assertEqual(2, len(self.view_filter))
        self.view_filter.hide_task_status(task.status.completed)
        self.assertEqual(0, len(self.category_filter))

    def test_that_parent_is_shown_when_filtered_completed_child_is_unhidden(
        self,
    ):
        self.child_category.set_filtered(True)
        self.view_filter.hide_task_status(task.status.completed)
        self.assertEqual(0, len(self.category_filter))
        self.view_filter.hide_task_status(task.status.completed, False)
        self.assertEqual(2 if self.tree_mode else 1, len(self.category_filter))


class CategoryFilterAndViewFilterInListModeTest(
    CategoryFilterAndViewFilterFixtureAndCommonTestsMixin, test.TestCase
):
    tree_mode = False


class CategoryFilterAndViewFilterInTreeModeTest(
    CategoryFilterAndViewFilterFixtureAndCommonTestsMixin, test.TestCase
):
    tree_mode = True


class ViewFilterWrappingCategoryFilterFixture(CategoryFilterHelpersMixin):
    """Test the filter order used in the actual application:
    TaskList -> CategoryFilter -> ViewFilter

    This is the opposite order of CategoryFilterAndViewFilterFixture.
    The bug occurs when:
    1. Parent task has no category
    2. Child task has category A and is completed
    3. Category A filter is active
    4. Completed tasks are hidden

    Without the fix, the parent would still show because:
    - CategoryFilter adds parent as ancestor of categorized child
    - ViewFilter removes child (completed) but parent passes (not
      completed)

    With the fix, ViewFilter's recursive cleanup removes orphan
    ancestors."""

    tree_mode = True

    def setUp(self):
        # Parent task with no category
        self.parent = task.Task("parent task")
        self.parent.set_should_mark_completed_when_all_children_completed(
            False
        )
        # Child task with category, completed
        self.child = task.Task("child task")
        self.child.set_completion_date_time()
        self.child_category = category.Category("child category")
        self.child.add_category(self.child_category)
        self.parent.add_child(self.child)
        self.tasks = task.TaskList([self.parent, self.child])
        self.categories = category.CategoryList([self.child_category])
        # Filter order: TaskList -> CategoryFilter -> ViewFilter (like
        # the app)
        self.category_filter = category.filter.CategoryFilter(
            self.tasks,
            categories=self.categories,
            tree_mode=self.tree_mode,
        )
        self.view_filter = task.filter.ViewFilter(
            self.category_filter, tree_mode=self.tree_mode
        )

    def test_parent_hidden_when_category_filtered_and_child_completed(self):
        """The main bug scenario: parent should be hidden when its only
        categorized child is hidden due to completion status."""
        # First, filter by category
        self.child_category.set_filtered(True)
        # At this point, category_filter should have parent (as
        # ancestor) and child
        self.assertEqual(2, len(self.category_filter))
        # view_filter should also show both
        self.assertEqual(2, len(self.view_filter))
        # Now hide completed tasks
        self.view_filter.hide_task_status(task.status.completed)
        # view_filter should now be empty - parent has no visible
        # categorized children
        self.assertEqual(0, len(self.view_filter))

    def test_parent_shown_when_child_unhidden(self):
        """When we unhide completed tasks, parent should reappear."""
        self.child_category.set_filtered(True)
        self.view_filter.hide_task_status(task.status.completed)
        self.assertEqual(0, len(self.view_filter))
        # Unhide completed tasks
        self.view_filter.hide_task_status(task.status.completed, False)
        # Both should be visible again
        self.assertEqual(2, len(self.view_filter))

    def test_parent_shown_when_category_unfiltered(self):
        """When we remove category filter, parent should reappear."""
        self.child_category.set_filtered(True)
        self.view_filter.hide_task_status(task.status.completed)
        self.assertEqual(0, len(self.view_filter))
        # Remove category filter
        self.child_category.set_filtered(False)
        # Explicitly reset view_filter (in the app, UI refresh triggers
        # this): category_filter items don't change when removing the
        # filter, so no events fire to trigger view_filter reset
        self.view_filter.reset()
        # Parent should be visible (no category filter active)
        self.assertEqual(1, len(self.view_filter))


class ViewFilterWrappingCategoryFilterInTreeModeTest(
    ViewFilterWrappingCategoryFilterFixture, test.TestCase
):
    tree_mode = True


class ViewFilterWrappingCategoryFilterInListModeTest(
    ViewFilterWrappingCategoryFilterFixture, test.TestCase
):
    tree_mode = False

    def test_parent_hidden_when_category_filtered_and_child_completed(self):
        """In list mode, parent is not shown as ancestor, so behavior
        differs."""
        self.child_category.set_filtered(True)
        # In list mode, only child is shown (no ancestors)
        self.assertEqual(1, len(self.category_filter))
        self.assertEqual(1, len(self.view_filter))
        # Hide completed tasks
        self.view_filter.hide_task_status(task.status.completed)
        # Should be empty
        self.assertEqual(0, len(self.view_filter))

    def test_parent_shown_when_child_unhidden(self):
        """In list mode, only child is shown when unhidden."""
        self.child_category.set_filtered(True)
        self.view_filter.hide_task_status(task.status.completed)
        self.assertEqual(0, len(self.view_filter))
        self.view_filter.hide_task_status(task.status.completed, False)
        # Only child visible in list mode
        self.assertEqual(1, len(self.view_filter))
