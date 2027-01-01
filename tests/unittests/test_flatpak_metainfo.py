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

import os
import re
import tempfile
from xml.etree import ElementTree

import test
from taskcoachlib import meta
from tools import flatpak_metainfo


class FlatpakMetainfoTest(test.TestCase):
    """The version software centres show for the Flatpak
    (docs/FLATPAK.md, Version)."""

    def installed(self):
        with tempfile.TemporaryDirectory() as folder:
            output = os.path.join(folder, "share", "metainfo.xml")
            flatpak_metainfo.main(output)
            return ElementTree.parse(output).getroot()

    def test_its_only_release_is_the_version_built(self):
        releases = self.installed().findall("releases/release")
        self.assertEqual(
            [meta.data.version_full],
            [release.get("version") for release in releases],
        )
        self.assertEqual(
            "%s/releases/tag/v%s" % (meta.data.url, meta.data.version_full),
            releases[0].findtext("url"),
        )

    def test_its_date_is_the_release_date(self):
        date = self.installed().find("releases/release").get("date")
        self.assertRegex(date, r"^\d{4}-\d\d-\d\d$")
        year, month, day = map(int, date.split("-"))
        self.assertEqual(
            meta.data.date,
            "%s %d, %d" % (meta.data.months[month - 1], day, year),
        )

    def test_the_rest_is_the_file_as_it_is(self):
        with open(flatpak_metainfo.SOURCE, encoding="utf-8") as source:
            text = source.read()
        self.assertEqual(
            text,
            re.sub(
                r"(?s)\n  <releases>.*</releases>",
                "",
                flatpak_metainfo.with_release(text, "1.2", "2026-01-02", "u"),
            ),
        )

    def test_a_release_written_by_hand_stops_the_build(self):
        with self.assertRaises(ValueError):
            flatpak_metainfo.with_release(
                "<component>\n<releases/>\n</component>", "1", "d", "u"
            )
