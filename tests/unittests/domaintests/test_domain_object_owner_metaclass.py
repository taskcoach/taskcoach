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
from taskcoachlib.domain import base


class OwnerUnderTest(metaclass=base.domain_object_owner_metaclass):
    __owned_type__ = "foo"


class DomainObjectOwnerMetaclassTest(test.TestCase):
    def test_modification_event_types(self):
        owner = OwnerUnderTest()
        self.assertTrue(
            owner.foos_changed_event_type() in owner.modification_event_types()
        )
