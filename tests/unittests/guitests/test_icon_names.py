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
from taskcoachlib.gui.icons import icon_library


class OldIconNamesTest(test.TestCase):
    """The names of older releases, in task files and settings, become
    names of icons there are."""

    def test_every_one_becomes_an_icon_there_is(self):
        catalog = icon_library.icon_catalog
        missing = [
            (old, new)
            for old, new in icon_library._DEPRECATED_ICONS.items()
            if catalog.get_icon(new) is None
        ]
        self.assertEqual([], missing)

    def test_the_wrong_name_some_releases_saved(self):
        self.assertEqual(
            "nuvola_apps_remote",
            icon_library.icon_catalog.normalize_icon_id(
                "nuvola_devices_remote"
            ),
        )
