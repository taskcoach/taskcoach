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

import wx
import test
import uuid
import weakref
from taskcoachlib import patterns
from taskcoachlib.domain import base, date


class AttributeOwner:
    def __init__(self):
        self.changes = 0
        self.modification_datetime = date.DateTime.min
        self.attribute = base.Attribute("old", self, self.on_change)
        self.computed_attribute = base.Attribute(
            "old", self, self.on_change, volatile=True
        )

    def on_change(self, event):
        self.changes += 1

    def modified_now(self, event=None):
        self.modification_datetime = date.Now()


class AttributeTest(test.TestCase):
    """An unchanged value creates no event: the master loop sets
    thousands of them."""

    def setUp(self):
        self.owner = AttributeOwner()
        self.events_created = 0
        self.original_event_class = patterns.observer.Event
        test_case = self

        class CountingEvent(self.original_event_class):
            def __init__(self, *args, **kwargs):
                test_case.events_created += 1
                super().__init__(*args, **kwargs)

        patterns.observer.Event = CountingEvent

    def tearDown(self):
        patterns.observer.Event = self.original_event_class
        super().tearDown()

    def test_unchanged_value_creates_no_event(self):
        self.assertFalse(self.owner.attribute.set("old"))
        self.assertEqual((0, 0), (self.events_created, self.owner.changes))

    def test_changed_value_calls_back_with_one_event(self):
        self.assertTrue(self.owner.attribute.set("new"))
        self.assertEqual("new", self.owner.attribute.get())
        self.assertEqual((1, 1), (self.events_created, self.owner.changes))

    def test_changed_value_sets_the_modification_date(self):
        before = date.Now()
        self.owner.attribute.set("new")
        self.assertTrue(before <= self.owner.modification_datetime)

    def test_unchanged_value_keeps_the_modification_date(self):
        self.owner.attribute.set("old")
        self.assertEqual(date.DateTime.min, self.owner.modification_datetime)

    def test_computed_value_keeps_the_modification_date(self):
        self.owner.computed_attribute.set("new")
        self.assertEqual(date.DateTime.min, self.owner.modification_datetime)


class ObjectSubclass(base.Object):
    pass


class ObjectTest(test.TestCase):

    def test_a_subject_is_one_line_of_text(self):
        # docs/ATTRIBUTE_PATTERN.md, Text
        item = base.Object(subject="a\tb\r\nc\x00d")
        self.assertEqual("a b cd", item.subject())
        item.set_subject("e\nf\x0c")
        self.assertEqual("e f", item.subject())

    def test_a_description_keeps_tabs_and_line_breaks(self):
        item = base.Object(description="a\tb\r\nc\x00d\x85\ud800")
        self.assertEqual("a\tb\r\ncd", item.description())
        item.set_description("e\x0cf\ufffe")
        self.assertEqual("ef", item.description())

    def test_preview_hidden_by_default(self):
        self.assertFalse(self.object.is_preview_shown())

    def test_show_preview(self):
        self.object.show_preview()
        self.assertTrue(self.object.is_preview_shown())

    def test_hide_preview(self):
        self.object.show_preview()
        self.object.show_preview(False)
        self.assertFalse(self.object.is_preview_shown())

    def test_set_preview_state_via_constructor(self):
        self.assertTrue(base.Object(preview_shown=True).is_preview_shown())

    def test_show_preview_sets_no_modification_date(self):
        before = self.object.modification_date_time()
        self.object.show_preview()
        self.assertEqual(before, self.object.modification_date_time())

    def test_show_preview_sends_event(self):
        patterns.Publisher().register_observer(
            self.on_event,
            event_type=base.Object.preview_shown_changed_event_type(),
        )
        self.object.show_preview()
        self.assertEqual(1, len(self.events_received))

    def setUp(self):
        self.object = base.Object()
        self.subclass_object = ObjectSubclass()
        self.events_received = []
        for event_type in (
            self.object.subject_changed_event_type(),
            self.object.description_changed_event_type(),
            self.object.appearance_changed_event_type(),
        ):
            patterns.Publisher().register_observer(self.on_event, event_type)

    def on_event(self, event):
        self.events_received.append(event)

    # Basic tests:

    def test_cyclic_reference(self):
        domain_object = base.Object()
        weak = weakref.ref(domain_object)
        del domain_object  # Assuming CPython
        self.assertTrue(weak() is None)

    # Custom attributes tests:

    def test_custom_attributes(self):
        self.object.set_description(
            "\n[mailto:cc=foo@bar.com]\n[mailto:cc=baz@spam.com]\n"
        )
        self.assertEqual(
            self.object.custom_attributes("mailto"),
            set(["cc=foo@bar.com", "cc=baz@spam.com"]),
        )

    # Id tests:

    def test_set_id_on_creation(self):
        domain_object = base.Object(id="123")
        self.assertEqual("123", domain_object.id())

    def test_id_is_a_string(self):
        self.assertEqual(type(""), type(self.object.id()))

    def test_a_new_id_is_a_random_uuid(self):
        self.assertEqual(4, uuid.UUID(self.object.id()).version)

    def test_different_objects_have_different_ids(self):
        self.assertNotEqual(base.Object().id(), self.object.id())

    def test_copy_has_different_id(self):
        object_id = self.object.id()  # Force generation of id
        copy = self.object.copy()
        self.assertNotEqual(copy.id(), object_id)

    # Creation date/time tests:

    def test_set_creation_date_time_on_creation(self):
        creation_datetime = date.DateTime(2012, 12, 12, 10, 0, 0)
        domain_object = base.Object(creation_date_time=creation_datetime)
        self.assertEqual(creation_datetime, domain_object.creation_date_time())

    def test_creation_date_time_is_set_when_not_passed(self):
        now = date.Now()
        creation_datetime = self.object.creation_date_time()
        minute = date.TimeDelta(seconds=60)
        self.assertTrue(now - minute < creation_datetime < now + minute)
        self.assertIsInstance(creation_datetime, date.Timestamp)

    # Modification date/time tests:

    def test_set_modification_date_time_on_creation(self):
        modification_datetime = date.DateTime(2012, 12, 12, 10, 0, 0)
        domain_object = base.Object(
            modification_date_time=modification_datetime
        )
        self.assertEqual(
            modification_datetime, domain_object.modification_date_time()
        )

    def test_modification_date_starts_at_creation(self):
        self.assertEqual(
            self.object.creation_date_time(),
            self.object.modification_date_time(),
        )

    def test_stored_field_change_sets_the_modification_date(self):
        event_type = self.object.modification_datetime_changed_event_type()
        patterns.Publisher().register_observer(
            self.on_event, event_type, event_source=self.object
        )
        before = date.Now()
        self.object.set_subject("New subject")
        modification_datetime = self.object.modification_date_time()
        self.assertIsInstance(modification_datetime, date.Timestamp)
        self.assertTrue(before <= modification_datetime)
        self.assertEqual(
            [modification_datetime],
            [
                event.value(self.object, event_type)
                for event in self.events_received
                if event_type in event.types()
            ],
        )

    def test_computed_style_keeps_the_modification_date(self):
        self.object.set_derived_fg_color(wx.RED, "category")
        self.object.set_effective_fg_color(wx.RED, wx.BLACK, "category")
        self.assertEqual(wx.RED, self.object.effective_fg_color())
        self.assertEqual(
            self.object.creation_date_time(),
            self.object.modification_date_time(),
        )

    # Subject tests:

    def test_subject_is_empty_by_default(self):
        self.assertEqual("", self.object.subject())

    def test_set_subject_on_creation(self):
        domain_object = base.Object(subject="Hi")
        self.assertEqual("Hi", domain_object.subject())

    def test_set_subject(self):
        self.object.set_subject("New subject")
        self.assertEqual("New subject", self.object.subject())

    def test_set_subject_causes_notification(self):
        self.object.set_subject("New subject")
        self.assertEqual(
            patterns.Event(
                self.object.subject_changed_event_type(),
                self.object,
                "New subject",
            ),
            self.events_received[0],
        )

    def test_set_subject_unchanged_does_not_cause_notification(self):
        self.object.set_subject("")
        self.assertFalse(self.events_received)

    def test_subject_changed_notification_is_different_for_subclass(self):
        self.subclass_object.set_subject("New")
        self.assertFalse(self.events_received)

    # Description tests:

    def test_description_is_empty_by_default(self):
        self.assertFalse(self.object.description())

    def test_set_description_on_creation(self):
        domain_object = base.Object(description="Hi")
        self.assertEqual("Hi", domain_object.description())

    def test_set_description(self):
        self.object.set_description("New description")
        self.assertEqual("New description", self.object.description())

    def test_set_description_causes_notification(self):
        self.object.set_description("New description")
        self.assertEqual(
            patterns.Event(
                self.object.description_changed_event_type(),
                self.object,
                "New description",
            ),
            self.events_received[0],
        )

    def test_set_description_unchanged_does_not_cause_notification(self):
        self.object.set_description("")
        self.assertFalse(self.events_received)

    def test_description_changed_notification_is_different_for_subclass(self):
        self.subclass_object.set_description("New")
        self.assertFalse(self.events_received)

    # Copy tests:

    def test_copy_id_is_not_copied(self):
        copy = self.object.copy()
        self.assertNotEqual(copy.id(), self.object.id())

    def test_copy_creation_date_time_is_not_copied(self):
        copy = self.object.copy()
        # Use >= to prevent failures on fast computers with low time
        # granularity
        self.assertTrue(
            copy.creation_date_time() >= self.object.creation_date_time()
        )

    def test_copy_modification_date_time_is_not_copied(self):
        self.object.set_modification_datetime(
            date.DateTime(2013, 1, 1, 1, 0, 0)
        )
        copy = self.object.copy()
        self.assertEqual(
            copy.creation_date_time(), copy.modification_date_time()
        )

    def test_copy_subject_is_copied(self):
        self.object.set_subject("New subject")
        copy = self.object.copy()
        self.assertEqual(copy.subject(), self.object.subject())

    def test_copy_description_is_copied(self):
        self.object.set_description("New description")
        copy = self.object.copy()
        self.assertEqual(copy.description(), self.object.description())

    def test_copy_foreground_color_is_copied(self):
        self.object.set_foreground_color(wx.RED)
        copy = self.object.copy()
        self.assertEqual(
            copy.foreground_color(), self.object.foreground_color()
        )

    def test_copy_background_color_is_copied(self):
        self.object.set_background_color(wx.RED)
        copy = self.object.copy()
        self.assertEqual(
            copy.background_color(), self.object.background_color()
        )

    def test_copy_font_is_copied(self):
        self.object.set_font(wx.SWISS_FONT)
        copy = self.object.copy()
        self.assertEqual(copy.font(), self.object.font())

    def test_copy_icon_is_copied(self):
        self.object.set_icon_id("icon")
        copy = self.object.copy()
        self.assertEqual(copy.icon_id(), self.object.icon_id())

    def test_copy_should_use_subclass_for_copy(self):
        copy = self.subclass_object.copy()
        self.assertEqual(copy.__class__, self.subclass_object.__class__)

    # Color tests

    def test_default_foreground_color(self):
        self.assertEqual(None, self.object.foreground_color())

    def test_set_foreground_color(self):
        self.object.set_foreground_color(wx.GREEN)
        self.assertEqual(wx.GREEN, self.object.foreground_color())

    def test_set_foreground_color_with_tuple_color(self):
        self.object.set_foreground_color((255, 0, 0, 255))
        self.assertEqual(wx.RED, self.object.foreground_color())

    def test_set_foreground_color_on_creation(self):
        domain_object = base.Object(fg_color=wx.GREEN)
        self.assertEqual(wx.GREEN, domain_object.foreground_color())

    def test_foreground_color_changed_notification(self):
        self.object.set_foreground_color(wx.BLACK)
        self.assertEqual(1, len(self.events_received))

    def test_default_background_color(self):
        self.assertEqual(None, self.object.background_color())

    def test_set_background_color(self):
        self.object.set_background_color(wx.RED)
        self.assertEqual(wx.RED, self.object.background_color())

    def test_set_background_color_with_tuple_color(self):
        self.object.set_background_color((255, 0, 0, 255))
        self.assertEqual(wx.RED, self.object.background_color())

    def test_set_background_color_on_creation(self):
        domain_object = base.Object(bg_color=wx.GREEN)
        self.assertEqual(wx.GREEN, domain_object.background_color())

    def test_background_color_changed_notification(self):
        self.object.set_background_color(wx.BLACK)
        self.assertEqual(1, len(self.events_received))

    # Font tests:

    def test_default_font(self):
        self.assertEqual(None, self.object.font())

    def test_set_font(self):
        self.object.set_font(wx.SWISS_FONT)
        self.assertEqual(wx.SWISS_FONT, self.object.font())

    def test_set_font_on_creation(self):
        domain_object = base.Object(font=wx.SWISS_FONT)
        self.assertEqual(wx.SWISS_FONT, domain_object.font())

    def test_font_changed_notification(self):
        self.object.set_font(wx.SWISS_FONT)
        self.assertEqual(1, len(self.events_received))

    # Icon tests:

    def test_default_icon(self):
        self.assertEqual("", self.object.icon_id())

    def test_set_icon(self):
        self.object.set_icon_id("icon")
        self.assertEqual("icon", self.object.icon_id())

    def test_set_icon_on_creation(self):
        domain_object = base.Object(icon="icon")
        self.assertEqual("icon", domain_object.icon_id())

    def test_icon_changed_notification(self):
        self.object.set_icon_id("icon")
        self.assertEqual(1, len(self.events_received))

    # Event types:

    def test_modification_event_types(self):
        self.assertEqual(
            [
                self.object.subject_changed_event_type(),
                self.object.description_changed_event_type(),
                self.object.appearance_changed_event_type(),
                self.object.ordering_changed_event_type(),
            ],
            self.object.modification_event_types(),
        )


class CompositeObjectTest(test.TestCase):
    def setUp(self):
        self.composite_object = base.CompositeObject()
        self.child = None
        self.events_received = []

    def on_event(self, event):
        self.events_received.append(event)

    def add_child(self, **kwargs):
        self.child = base.CompositeObject(**kwargs)
        self.composite_object.add_child(self.child)
        self.child.set_parent(self.composite_object)

    def remove_child(self):
        self.composite_object.remove_child(self.child)

    def test_is_expanded(self):
        self.assertFalse(self.composite_object.is_expanded())

    def test_expand(self):
        self.composite_object.expand()
        self.assertTrue(self.composite_object.is_expanded())

    def test_collapse(self):
        self.composite_object.expand()
        self.composite_object.expand(False)
        self.assertFalse(self.composite_object.is_expanded())

    def test_set_expansion_state_via_constructor(self):
        composite_object = base.CompositeObject(expanded_contexts=["None"])
        self.assertTrue(composite_object.is_expanded())

    def test_set_expansion_states_via_constructor(self):
        composite_object = base.CompositeObject(
            expanded_contexts=["context1", "context2"]
        )
        self.assertEqual(
            ["context1", "context2"],
            sorted(composite_object.expanded_contexts()),
        )

    def test_expand_in_context_keeps_expansion_in_default_context(
        self,
    ):
        self.composite_object.expand(context="some_viewer")
        self.assertFalse(self.composite_object.is_expanded())

    def test_expand_in_context_does_change_expansion_state_in_given_context(
        self,
    ):
        self.composite_object.expand(context="some_viewer")
        self.assertTrue(
            self.composite_object.is_expanded(context="some_viewer")
        )

    def test_is_expanded_in_unknown_context_returns_false(self):
        self.assertFalse(self.composite_object.is_expanded(context="whatever"))

    def test_get_contexts_where_expanded(self):
        self.assertEqual([], self.composite_object.expanded_contexts())

    def test_recursive_subject(self):
        self.composite_object.set_subject("parent")
        self.add_child(subject="child")
        self.assertEqual("parent -> child", self.child.subject(recursive=True))

    def test_subject_notification(self):
        self.add_child(subject="child")
        patterns.Publisher().register_observer(
            self.on_event,
            event_type=self.composite_object.subject_changed_event_type(),
            event_source=self.child,
        )
        self.composite_object.set_subject("parent")
        self.assertEqual(
            [
                patterns.Event(
                    self.composite_object.subject_changed_event_type(),
                    self.child,
                    "child",
                )
            ],
            self.events_received,
        )

    def test_icon_is_shown_as_is_with_or_without_children(self):
        # Plural icons are deprecated: a group shows its own icon
        self.composite_object.set_icon_id("nuvola_actions_ledblue")
        shown = [self.composite_object.shown_icon_id()]
        self.add_child()
        shown.append(self.composite_object.shown_icon_id())
        self.remove_child()
        shown.append(self.composite_object.shown_icon_id())
        self.assertEqual(["nuvola_actions_ledblue"] * 3, shown)

    def test_a_folder_icon_stays_a_folder(self):
        self.composite_object.set_icon_id("nuvola_mimetypes_inode-directory")
        self.assertEqual(
            "nuvola_mimetypes_inode-directory",
            self.composite_object.shown_icon_id(),
        )

    def test_copy(self):
        self.composite_object.expand(context="some_viewer")
        copy = self.composite_object.copy()
        self.assertEqual(
            copy.expanded_contexts(), self.composite_object.expanded_contexts()
        )
        self.composite_object.expand(context="another_viewer")
        self.assertFalse("another_viewer" in copy.expanded_contexts())

    def test_modification_event_types(self):
        self.assertEqual(
            [
                self.composite_object.add_child_event_type(),
                self.composite_object.remove_child_event_type(),
                self.composite_object.subject_changed_event_type(),
                self.composite_object.description_changed_event_type(),
                self.composite_object.appearance_changed_event_type(),
                self.composite_object.ordering_changed_event_type(),
                self.composite_object.expansion_changed_event_type(),
            ],
            self.composite_object.modification_event_types(),
        )


class BaseCollectionTest(test.TestCase):
    def setUp(self):
        self.collection = base.Collection()

    def test_lookup_by_id_when_collection_is_empty_raises_index_error(self):
        self.assertRaises(IndexError, self.collection.get_object_by_id, "id")

    def test_lookup_id_when_object_is_in_collection(self):
        domain_object = base.CompositeObject()
        self.collection.append(domain_object)
        self.assertEqual(
            domain_object, self.collection.get_object_by_id(domain_object.id())
        )
