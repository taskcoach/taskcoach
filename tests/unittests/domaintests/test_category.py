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
from taskcoachlib import patterns
from taskcoachlib.domain import category, categorizable, note, date


class CategoryTest(test.TestCase):
    def setUp(self):
        self.category = category.Category(subject="category")
        self.sub_category = category.Category(subject="subcategory")
        self.categorizable = categorizable.CategorizableCompositeObject(
            subject="parent"
        )
        self.child = categorizable.CategorizableCompositeObject(
            subject="child"
        )

    # Subject:

    def test_create_with_subject(self):
        self.assertEqual("category", self.category.subject())

    def test_set_subject(self):
        self.category.set_subject("New")
        self.assertEqual("New", self.category.subject())

    def test_set_subject_notification(self):
        event_type = category.Category.subject_changed_event_type()
        self.register_observer(event_type)
        self.category.set_subject("New")
        self.assertEqual(
            [patterns.Event(event_type, self.category, "New")], self.events
        )

    def test_setting_same_subject_causes_no_notification(
        self,
    ):
        event_type = category.Category.subject_changed_event_type()
        self.register_observer(event_type)
        self.category.set_subject(self.category.subject())
        self.assertFalse(self.events)

    # Description:

    def test_create_with_description(self):
        a_category = category.Category("subject", description="Description")
        self.assertEqual("Description", a_category.description())

    # Members: the items whose categories hold it

    def test_no_members_after_creation(self):
        self.assertEqual(set(), self.category.members())

    def test_an_item_claiming_it_is_a_member(self):
        self.categorizable.add_category(self.category)
        self.assertEqual({self.categorizable}, self.category.members())

    def test_membership_change_keeps_the_categorys_date(self):
        # The task owns its categories; the members are the reverse
        before = self.category.modification_date_time()
        self.categorizable.add_category(self.category)
        self.categorizable.remove_category(self.category)
        self.assertEqual(before, self.category.modification_date_time())

    def test_claiming_it_twice_is_one_member(self):
        self.categorizable.add_category(self.category)
        self.categorizable.add_category(self.category)
        self.assertEqual({self.categorizable}, self.category.members())

    def test_an_item_dropping_it_leaves(self):
        self.categorizable.add_category(self.category)
        self.categorizable.remove_category(self.category)
        self.assertFalse(self.category.members())

    def test_dropping_it_without_claiming_it(self):
        self.categorizable.remove_category(self.category)
        self.assertFalse(self.category.members())

    def test_members_given_at_creation_join_when_it_enters_the_file(self):
        cat = category.Category("category", [self.categorizable])
        members = [cat.members()]
        category.CategoryList([cat])
        members.append(cat.members())
        self.assertEqual([set(), {self.categorizable}], members)

    def test_members_given_at_creation_do_not_claim_it_yet(self):
        category.Category("category", [self.categorizable])
        self.assertEqual(set(), self.categorizable.categories())

    def test_members_of_subcategories_count_recursively(self):
        self.category.add_child(self.sub_category)
        self.categorizable.add_category(self.sub_category)
        self.assertEqual(
            set([self.categorizable]),
            self.category.members(recursive=True),
        )

    # Subcategories:

    def test_add_sub_category(self):
        self.category.add_child(self.sub_category)
        self.assertEqual([self.sub_category], self.category.children())

    def test_create_with_sub_categories(self):
        cat = category.Category("category", children=[self.sub_category])
        self.assertEqual([self.sub_category], cat.children())

    def test_parent_of_sub_category(self):
        self.category.add_child(self.sub_category)
        self.assertEqual(self.category, self.sub_category.parent())

    def test_parent_of_root_category(self):
        self.assertEqual(None, self.category.parent())

    # Equality:

    def test_equality_same_subject_and_no_parents(self):
        self.assertNotEqual(
            category.Category(self.category.subject()), self.category
        )
        self.assertNotEqual(
            self.category, category.Category(self.category.subject())
        )

    def test_equality_same_subject_different_parents(self):
        self.category.add_child(self.sub_category)
        self.assertNotEqual(
            category.Category(self.sub_category.subject()), self.sub_category
        )

    # Filter:

    def test_not_filtered_by_default(self):
        self.assertFalse(self.category.is_filtered())

    def test_set_filtered_on(self):
        self.category.set_filtered()
        self.assertTrue(self.category.is_filtered())

    def test_set_filtered_off(self):
        self.category.set_filtered(False)
        self.assertFalse(self.category.is_filtered())

    def test_set_filtered_via_constructor(self):
        filtered_category = category.Category("test", filtered=True)
        self.assertTrue(filtered_category.is_filtered())

    # Exclusive subcategories:

    def test_exclusive_subcategories_change_sets_the_modification_date(self):
        before = date.Now()
        self.category.make_subcategories_exclusive()
        self.assertTrue(before <= self.category.modification_date_time())

    def test_unchanged_exclusivity_keeps_the_modification_date(self):
        self.category.make_subcategories_exclusive(False)
        self.assertEqual(
            self.category.creation_date_time(),
            self.category.modification_date_time(),
        )

    # Style priority:

    def test_style_priority_is_zero_by_default(self):
        self.assertEqual(0, self.category.style_priority())

    def test_style_priority_change_notifies_with_the_category(self):
        self.register_observer(
            self.category.style_priority_changed_event_type(),
            event_source=self.category,
        )
        self.category.set_style_priority(3)
        self.assertEqual(3, self.category.style_priority())
        self.assertEqual(
            [
                patterns.Event(
                    self.category.style_priority_changed_event_type(),
                    self.category,
                    3,
                )
            ],
            self.events,
        )

    def test_style_priority_change_sets_the_modification_date(self):
        before = date.Now()
        self.category.set_style_priority(3)
        self.assertTrue(before <= self.category.modification_date_time())

    def test_unchanged_style_priority_keeps_the_modification_date(self):
        self.category.set_style_priority(0)
        self.assertEqual(
            self.category.creation_date_time(),
            self.category.modification_date_time(),
        )

    # Copy:

    def test_copy_subject_is_copied(self):
        self.category.set_subject("New subject")
        copy = self.category.copy()
        self.assertEqual(copy.subject(), self.category.subject())

    def test_copy_id_is_different(self):
        copy = self.category.copy()
        self.assertNotEqual(copy.id(), self.category.id())

    def test_copy_subject_is_different_from_original_subject(self):
        self.sub_category.set_subject("New subject")
        self.category.add_child(self.sub_category)
        copy = self.category.copy()
        self.sub_category.set_subject("Other subject")
        self.assertEqual("New subject", copy.children()[0].subject())

    def test_copy_filtered_status_is_copied(self):
        self.category.set_filtered()
        copy = self.category.copy()
        self.assertEqual(copy.is_filtered(), self.category.is_filtered())

    def test_a_copys_members_join_it_when_it_is_pasted(self):
        self.categorizable.add_category(self.category)
        copy = self.category.copy()
        category.CategoryList([copy])
        self.assertEqual(copy.members(), self.category.members())

    def test_a_copy_has_its_own_members(self):
        copy = self.category.copy()
        self.categorizable.add_category(self.category)
        self.assertFalse(self.categorizable in copy.members())

    def test_copy_children_are_copied(self):
        self.category.add_child(self.sub_category)
        copy = self.category.copy()
        self.assertEqual(
            self.sub_category.subject(), copy.children()[0].subject()
        )

    # Notifications:

    def test_joining_notifies(self):
        self.register_observer(category.Category.member_added_event_type())
        self.categorizable.add_category(self.category)
        self.assertEqual(1, len(self.events))

    def test_leaving_notifies(self):
        self.register_observer(category.Category.member_removed_event_type())
        self.categorizable.add_category(self.category)
        self.categorizable.remove_category(self.category)
        self.assertEqual(1, len(self.events))

    # Color:

    def test_get_default_foreground_color(self):
        self.assertEqual(None, self.category.foreground_color())

    def test_get_default_background_color(self):
        self.assertEqual(None, self.category.background_color())

    def test_set_foreground_color(self):
        self.category.set_foreground_color(wx.RED)
        self.assertEqual(wx.RED, self.category.foreground_color())

    def test_set_background_color(self):
        self.category.set_background_color(wx.RED)
        self.assertEqual(wx.RED, self.category.background_color())

    def test_copy_foreground_color_is_copied(self):
        self.category.set_foreground_color(wx.RED)
        copy = self.category.copy()
        self.assertEqual(wx.RED, copy.foreground_color())

    def test_copy_background_color_is_copied(self):
        self.category.set_background_color(wx.RED)
        copy = self.category.copy()
        self.assertEqual(wx.RED, copy.background_color())

    def test_foreground_color_change_notification(self):
        event_type = category.Category.appearance_changed_event_type()
        self.register_observer(event_type)
        self.category.set_foreground_color(wx.RED)
        self.assertEqual(1, len(self.events))

    def test_background_color_change_notification(self):
        event_type = category.Category.appearance_changed_event_type()
        self.register_observer(event_type)
        self.category.set_background_color(wx.RED)
        self.assertEqual(1, len(self.events))

    def test_subcategory_takes_parent_foreground_color(self):
        self.category.add_child(self.sub_category)
        self.category.set_foreground_color(wx.RED)
        self.assertEqual(
            wx.RED, test.styled(self.sub_category).shown_fg_color()
        )

    def test_subcategory_takes_parent_background_color(self):
        self.category.add_child(self.sub_category)
        self.category.set_background_color(wx.RED)
        self.assertEqual(
            wx.RED, test.styled(self.sub_category).shown_bg_color()
        )

    def test_sub_category_without_foreground_color_has_no_own_foreground_color(
        self,
    ):
        self.category.add_child(self.sub_category)
        self.category.set_foreground_color(wx.RED)
        self.assertEqual(None, self.sub_category.foreground_color())

    def test_sub_category_without_background_color_has_no_own_background_color(
        self,
    ):
        self.category.add_child(self.sub_category)
        self.category.set_background_color(wx.RED)
        self.assertEqual(None, self.sub_category.background_color())

    def test_parent_foreground_color_change_notification(self):
        event_type = category.Category.appearance_changed_event_type()
        self.register_observer(event_type)
        self.category.add_child(self.sub_category)
        self.category.set_foreground_color(wx.RED)
        self.assertEqual(1, len(self.events))

    def test_parent_background_color_change_notification(self):
        event_type = category.Category.appearance_changed_event_type()
        self.register_observer(event_type)
        self.category.add_child(self.sub_category)
        self.category.set_background_color(wx.RED)
        self.assertEqual(1, len(self.events))

    # Icon:

    def test_subcategory_shows_its_parents_icon_as_is(self):
        self.category.add_child(self.sub_category)
        self.category.set_icon_id("nuvola_mimetypes_inode-directory")
        self.assertEqual(
            "nuvola_mimetypes_inode-directory",
            test.styled(self.sub_category).shown_icon_id(),
        )

    def test_icon_change_names_its_items(self):
        # Their Category icons column shows it
        self.categorizable.add_category(self.category)
        events = test.ChangeRecorder(
            self.categorizable.effective_icon_changed_event_type()
        )
        self.category.set_icon_id("icon")
        self.assertIn(self.categorizable, events)

    # Notes:

    def test_add_note(self):
        a_note = note.Note(subject="Note")
        self.category.add_note(a_note)
        self.assertEqual([a_note], self.category.notes())

    # Exclusive subcategories:

    def test_subcategories_are_not_exclusive_by_default(self):
        self.assertFalse(self.category.has_exclusive_subcategories())

    def test_make_subcategories_exclusive(self):
        self.category.make_subcategories_exclusive()
        self.assertTrue(self.category.has_exclusive_subcategories())

    def test_make_subcategories_not_exclusive(self):
        self.category.make_subcategories_exclusive()
        self.category.make_subcategories_exclusive(False)
        self.assertFalse(self.category.has_exclusive_subcategories())

    def test_create_with_exclusive_subcategories(self):
        a_category = category.Category("subject", exclusive_subcategories=True)
        self.assertTrue(a_category.has_exclusive_subcategories())

    def test_exclusive_subcategories_notification(self):
        event_type = (
            category.Category.exclusive_subcategories_changed_event_type()
        )
        self.register_observer(event_type)
        self.category.make_subcategories_exclusive()
        self.assertEqual(
            [patterns.Event(event_type, self.category, True)], self.events
        )

    def test_no_exclusive_subcategories_notification_when_not_changed(self):
        event_type = (
            category.Category.exclusive_subcategories_changed_event_type()
        )
        self.register_observer(event_type)
        self.category.make_subcategories_exclusive(False)
        self.assertFalse(self.events)

    def test_make_subcategories_exclusive_unchecks_all_subcategories(self):
        self.sub_category.set_filtered(True)
        self.category.add_child(self.sub_category)
        self.category.make_subcategories_exclusive(True)
        self.assertFalse(self.sub_category.is_filtered())

    def test_make_subcategories_non_exclusive_unchecks_all_subcategories(self):
        self.category.make_subcategories_exclusive(True)
        self.sub_category.set_filtered(True)
        self.category.add_child(self.sub_category)
        self.category.make_subcategories_exclusive(False)
        self.assertFalse(self.sub_category.is_filtered())

    # Event types:

    def test_modification_event_types(self):
        self.assertEqual(
            super(category.Category, self.category).modification_event_types()
            + [
                self.category.filter_changed_event_type(),
                self.category.member_added_event_type(),
                self.category.member_removed_event_type(),
                self.category.exclusive_subcategories_changed_event_type(),
                self.category.style_priority_changed_event_type(),
            ],
            self.category.modification_event_types(),
        )
