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
from taskcoachlib import patterns


class Numbered(metaclass=patterns.NumberedInstances):
    def __init__(self, instance_number=-1):
        self.instance_number = instance_number


class SubclassOfNumbered(Numbered):
    pass


class NumberedInstancesTestsMixin:
    """The tests below should work for a class with NumberedInstances as
    metaclass as well as for a subclass of a class with
    NumberedInstances as metaclass."""

    def test_counter_increases_after_each_instantation(self):
        instances = []
        for count in range(3):
            instance = self.class_under_test()
            self.assertEqual(count, instance.instance_number)
            instances.append(instance)

    def test_instance_numbers_are_reused_when_freed(self):
        instance1 = self.class_under_test()
        del instance1
        instance2 = self.class_under_test()
        self.assertEqual(0, instance2.instance_number)

    def test_instance_numbers_are_the_lowest_free_number(self):
        instance1 = self.class_under_test()
        instance2 = self.class_under_test()
        instance_2_number = instance2.instance_number
        del instance2
        instance3 = self.class_under_test()
        self.assertEqual(instance3.instance_number, instance_2_number)
        self.assertEqual(0, instance1.instance_number)  # Still held

    def test_instance_numbers_fill_the_gap(self):
        instances = []
        for count in range(10):
            instances.append(self.class_under_test())
        del instances[4:6]
        instance4 = self.class_under_test()
        self.assertEqual(4, instance4.instance_number)
        instance5 = self.class_under_test()
        self.assertEqual(5, instance5.instance_number)
        instance10 = self.class_under_test()
        self.assertEqual(10, instance10.instance_number)

    def test_duplicate_explicit_number_is_not_handed_out_again(self):
        # Resetting the window layout recreates viewer 0 while the old
        # viewer 0 is still registered.
        old = self.class_under_test(instance_number=0)
        new = self.class_under_test(instance_number=0)
        first = self.class_under_test()
        second = self.class_under_test()
        self.assertEqual(
            [0, 0, 1, 2],
            [
                instance.instance_number
                for instance in (old, new, first, second)
            ],
        )


class NumberedInstancesTest(NumberedInstancesTestsMixin, test.TestCase):
    class_under_test = Numbered


class SubclassOfNumberedInstancesTest(
    NumberedInstancesTestsMixin, test.TestCase
):
    class_under_test = SubclassOfNumbered

    def test_subclass_instances_have_their_own_numbers(self):
        numbered_instance = Numbered()
        subclass_of_numbered_instance = SubclassOfNumbered()
        self.assertEqual(0, numbered_instance.instance_number)
        self.assertEqual(0, subclass_of_numbered_instance.instance_number)
