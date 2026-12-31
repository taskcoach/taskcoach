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
import json
import test
from taskcoachlib import meta
from taskcoachlib.config import settings


class VersionCheckerUnderTest(meta.VersionChecker):
    def __init__(self, *args, **kwargs):
        self.version = kwargs.pop("version")
        self.retrieval_exception = kwargs.pop("retrieval_exception", None)
        self.parse_exception = kwargs.pop("parse_exception", None)
        self.user_notified = False
        super().__init__(*args, **kwargs)

    def retrieve_latest_release(self):
        """GitHub's answer, as its API gives it"""
        if self.retrieval_exception:
            raise self.retrieval_exception
        return io.BytesIO(
            json.dumps({"tag_name": "v" + self.version}).encode("utf-8")
        )

    def parse_release(self, answer):
        if self.parse_exception:
            raise self.parse_exception
        return super().parse_release(answer)

    def notify_user(self, *args, **kwargs):
        self.user_notified = True


class VersionCheckerTest(test.TestCase):
    def check_version(
        self, version, retrieval_exception=None, parse_exception=None
    ):
        checker = VersionCheckerUnderTest(
            version=version,
            retrieval_exception=retrieval_exception,
            parse_exception=parse_exception,
        )
        checker.run()
        return checker

    def assert_last_version_notified(
        self, version, retrieval_exception=None, parse_exception=None
    ):
        self.check_version(version, retrieval_exception, parse_exception)
        self.assertEqual(version, settings.get("version", "notified"))

    def test_latest_version_is_newer_than_last_version_notified(self):
        self.assert_last_version_notified("99.99.99")

    def test_latest_version_equals_last_version_notified(self):
        self.assert_last_version_notified(meta.data.version_full)

    def test_error_while_asking_github(self):
        import urllib.error

        retrieval_exception = urllib.error.HTTPError(
            None, None, None, None, None
        )
        self.assert_last_version_notified(
            meta.data.version_full, retrieval_exception
        )

    def test_unreadable_answer(self):
        self.assert_last_version_notified(
            meta.data.version_full, parse_exception=ValueError
        )

    def test_dont_notify_when_running_newer_than_last_notified(
        self,
    ):
        settings.set("version", "notified", "0.0")
        checker = self.check_version(meta.data.version_full)
        self.assertFalse(checker.user_notified)

    def test_9_is_not_newer_than_10(self):
        current_version = meta.data.version_full
        meta.data.version_full = "0.72.10"
        settings.set("version", "notified", "0.72.8")
        checker = self.check_version("0.72.9")
        self.assertFalse(checker.user_notified)
        meta.data.version_full = current_version

    def test_a_newer_release_is_shown(self):
        checker = self.check_version("99.0.0.0")
        self.assertTrue(checker.user_notified)

    def test_the_tag_is_read_without_its_v(self):
        answer = io.BytesIO(b'{"tag_name": "v2.0.2.26", "name": "x"}')
        self.assertEqual("2.0.2.26", meta.VersionChecker.parse_release(answer))

    def test_show_dialog(self):
        class DummyDialog:
            def __init__(self, *args, **kwargs):
                self.shown = False

            def Show(self):
                self.shown = True

        checker = meta.VersionChecker()
        dialog = checker.show_dialog(DummyDialog, "1.0")
        self.assertTrue(dialog.shown)
