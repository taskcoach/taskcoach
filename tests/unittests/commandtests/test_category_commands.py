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

from unittests import asserts
from .command_test_case import CommandTestCase
from taskcoachlib import patterns, command
from taskcoachlib.domain import category, task


class CategoryCommandTestCase(CommandTestCase, asserts.CommandAssertsMixin):
    def setUp(self):
        super().setUp()
        self.categories = self.task_file.categories()


class NewCategoryCommandTest(CategoryCommandTestCase):
    def new(self):
        new_category_command = command.NewCategoryCommand(self.categories)
        new_category = new_category_command.items[0]
        new_category_command.do()
        return new_category

    def test_new_category(self):
        new_category = self.new()
        self.assert_do_undo_redo(
            lambda: self.assertEqual([new_category], self.categories),
            lambda: self.assertEqual([], self.categories),
        )


class NewSubCategoryCommandTest(CategoryCommandTestCase):
    def setUp(self):
        super().setUp()
        self.category = category.Category("category")
        self.categories.append(self.category)

    def new_sub_category(self, categories=None):
        new_sub_category = command.NewSubCategoryCommand(
            self.categories, categories or []
        )
        new_sub_category.do()

    def test_new_sub_category_without_selection(self):
        self.new_sub_category()
        self.assert_do_undo_redo(
            lambda: self.assertEqual([self.category], self.categories)
        )

    def test_new_sub_category(self):
        self.new_sub_category([self.category])
        new_sub_category = self.category.children()[0]
        self.assert_do_undo_redo(
            lambda: self.assertEqual(
                [new_sub_category], self.category.children()
            ),
            lambda: self.assertEqual([self.category], self.categories),
        )


class DragAndDropCategoryCommandTest(CategoryCommandTestCase):
    def setUp(self):
        super().setUp()
        self.parent = category.Category("parent")
        self.child = category.Category("child")
        self.grandchild = category.Category("grandchild")
        self.parent.add_child(self.child)
        self.child.add_child(self.grandchild)
        self.categories.extend([self.parent, self.child])

    def drag_and_drop(self, drop_target, categories=None):
        command.DragAndDropCategoryCommand(
            self.categories, categories or [], drop=drop_target
        ).do()

    def test_cannot_drop_on_parent(self):
        self.drag_and_drop([self.parent], [self.child])
        self.assertFalse(patterns.CommandHistory().has_history())

    def test_cannot_drop_on_child(self):
        self.drag_and_drop([self.child], [self.parent])
        self.assertFalse(patterns.CommandHistory().has_history())

    def test_cannot_drop_on_grandchild(self):
        self.drag_and_drop([self.grandchild], [self.parent])
        self.assertFalse(patterns.CommandHistory().has_history())

    def test_drop_as_root_task(self):
        self.drag_and_drop([], [self.grandchild])
        self.assert_do_undo_redo(
            lambda: self.assertEqual(None, self.grandchild.parent()),
            lambda: self.assertEqual(self.child, self.grandchild.parent()),
        )


class CopyAndPasteCommandTest(CategoryCommandTestCase):
    def setUp(self):
        super().setUp()
        self.original = category.Category("original")
        self.categories.append(self.original)
        self.task = task.Task()

    def copy(self, categories_to_copy):
        command.CopyCommand(self.categories, categories_to_copy).do()

    def paste(self):
        command.PasteCommand(self.categories).do()

    def test_paste_one_category(self):
        self.copy([self.original])
        self.paste()
        self.assert_do_undo_redo(
            lambda: self.assertEqual(2, len(self.categories)),
            lambda: self.assertEqual([self.original], self.categories),
        )

    def test_copy_one_category_with_tasks(self):
        self.task.add_category(self.original)
        self.copy([self.original])
        self.assert_do_undo_redo(
            lambda: self.assertEqual(
                set([self.original]), self.task.categories()
            )
        )

    def test_paste_one_category_with_tasks(self):
        self.task.add_category(self.original)
        self.copy([self.original])
        self.paste()
        self.assert_do_undo_redo(
            lambda: self.assertEqual(2, len(self.task.categories())),
            lambda: self.assertEqual(
                set([self.original]), self.task.categories()
            ),
        )

    def test_paste_category_with_sub_category(self):
        child_cat = category.Category("child")
        self.categories.append(child_cat)
        self.original.add_child(child_cat)
        self.task.add_category(child_cat)
        self.copy([self.original])
        self.paste()
        self.assert_do_undo_redo(
            lambda: self.assertEqual(2, len(self.task.categories())),
            lambda: self.assertEqual(set([child_cat]), self.task.categories()),
        )


class EditExclusiveSubcategoriesCommandTest(CategoryCommandTestCase):
    def setUp(self):
        super().setUp()
        self.category = category.Category("category")

    def test_edit(self):
        self.categories.append(self.category)
        edit = command.EditExclusiveSubcategoriesCommand(
            self.categories, [self.category], new_value=True
        )
        edit.do()
        self.assert_do_undo_redo(
            lambda: self.assertTrue(
                self.category.has_exclusive_subcategories()
            ),
            lambda: self.assertFalse(
                self.category.has_exclusive_subcategories()
            ),
        )
