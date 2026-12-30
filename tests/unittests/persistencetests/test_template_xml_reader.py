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

import io
import test
from taskcoachlib import persistence


class TemplateXMLReaderTestCase(test.TestCase):
    tskversion = 33

    def setUp(self):
        super().setUp()

        self.fd = io.StringIO()
        self.fd.name = "testfile.tsk"
        self.reader = persistence.TemplateXMLReader(self.fd)

    def write_and_read(self, xml):
        xml = (
            '<?taskcoach release="whatever" tskversion="%d"?>\n'
            % self.tskversion
            + xml
        )
        self.fd.write(xml)
        self.fd.seek(0)
        return self.reader.read()

    def test_missing_subject(self):
        template = self.write_and_read('<tasks><task status="0" /></tasks>')
        self.assertEqual("", template.subject())

    def test_subject(self):
        template = self.write_and_read(
            '<tasks><task status="0" subject="Subject"/></tasks>'
        )
        self.assertEqual("Subject", template.subject())

    def test_planned_start_date_tmpl(self):
        template = self.write_and_read(
            '<tasks><task status="0" subject="Subject" '
            'startdatetmpl="11:00 AM today" /></tasks>'
        )
        self.assertEqual(template.plannedstartdatetmpl, "11:00 AM today")

    def test_planned_start_date_tmpl_empty(self):
        template = self.write_and_read(
            '<tasks><task status="0" subject="Subject" /></tasks>'
        )
        self.assertEqual(template.plannedstartdatetmpl, None)

    def test_due_date_tmpl(self):
        template = self.write_and_read(
            '<tasks><task status="0" subject="Subject" '
            'duedatetmpl="11:00 AM today" /></tasks>'
        )
        self.assertEqual(template.duedatetmpl, "11:00 AM today")

    def test_due_date_tmpl_empty(self):
        template = self.write_and_read(
            '<tasks><task status="0" subject="Subject" /></tasks>'
        )
        self.assertEqual(template.duedatetmpl, None)

    def test_completion_date(self):
        template = self.write_and_read(
            '<tasks><task status="0" subject="Subject" '
            'completiondatetmpl="11:00 AM today" /></tasks>'
        )
        self.assertEqual(template.completiondatetmpl, "11:00 AM today")

    def test_completion_date_tmpl_empty(self):
        template = self.write_and_read(
            '<tasks><task status="0" subject="Subject" /></tasks>'
        )
        self.assertEqual(template.completiondatetmpl, None)

    def test_reminder_tmpl(self):
        template = self.write_and_read(
            '<tasks><task status="0" subject="Subject" '
            'remindertmpl="11:00 AM today" /></tasks>'
        )
        self.assertEqual(template.remindertmpl, "11:00 AM today")

    def test_reminder_tmpl_empty(self):
        template = self.write_and_read(
            '<tasks><task status="0" subject="Subject" /></tasks>'
        )
        self.assertEqual(template.remindertmpl, None)
