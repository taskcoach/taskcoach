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
from taskcoachlib.domain import base, date
from taskcoachlib import patterns


class OwnerUnderTest(
    base.Object, metaclass=base.domain_object_owner_metaclass
):
    __owned_type__ = "Foo"


class Foo(base.Object):
    pass


class OwnerTest(test.TestCase):
    def setUp(self):
        self.owner = OwnerUnderTest()
        self.events = []

    def on_event(self, event):
        self.events.append(event)

    def test_set_objects_no_notification_when_unchanged(self):
        patterns.Publisher().register_observer(
            self.on_event, self.owner.foos_changed_event_type()
        )
        self.owner.set_foos([])
        self.assertFalse(self.events)

    def test_set_objects_notification_when_canged(self):
        patterns.Publisher().register_observer(
            self.on_event, self.owner.foos_changed_event_type()
        )
        self.owner.set_foos([Foo()])
        self.assertEqual(1, len(self.events))

    def test_owner_change_sets_the_owned_objects_date(self):
        foo = Foo(modification_date_time=date.DateTime(2020, 1, 1))
        self.owner.add_foo(foo)
        self.assertTrue(
            date.DateTime(2020, 1, 1) < foo.modification_date_time()
        )

    def test_owner_change_keeps_the_owners_date(self):
        before = self.owner.modification_date_time()
        self.owner.add_foo(Foo())
        self.assertEqual(before, self.owner.modification_date_time())

    def test_remove_no_objects(self):
        self.owner.remove_foos()
        self.assertFalse(self.owner.foos())
