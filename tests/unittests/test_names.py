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
from taskcoachlib.tools.names import snake_case


class SnakeCaseTest(test.TestCase):
    def test_a_lowercase_name_stays(self):
        self.assertEqual("subject", snake_case("subject"))

    def test_a_snake_case_name_stays(self):
        self.assertEqual("time_spent", snake_case("time_spent"))

    def test_each_capital_starts_a_word(self):
        self.assertEqual(
            "planned_start_date_time", snake_case("plannedStartDateTime")
        )

    def test_a_digit_ends_a_word(self):
        self.assertEqual("column2_name", snake_case("column2Name"))

    def test_capitals_in_a_row_are_one_word(self):
        self.assertEqual("sort_by_id_field", snake_case("sortByIDField"))

    def test_a_leading_dash_stays(self):
        """A descending sort key."""
        self.assertEqual("-due_date_time", snake_case("-dueDateTime"))
