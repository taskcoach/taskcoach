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

from taskcoachlib import meta
from taskcoachlib.i18n import po2dict
import string
import re
import test
import os
import shutil
import tempfile

HERE = os.path.dirname(__file__)
# Generated with xgettext (docs/TRANSLATIONS.md)
TEMPLATE = os.path.join(HERE, "..", "..", "i18n.in", "messages.pot")
LOCALES = os.path.join(HERE, "..", "..", "taskcoachlib", "i18n", "locales")


class TranslationIntegrityTestsMixin:
    """Unittests for translations. This class is subclassed below for
    each translated string in each language."""

    conversion_specification_re = re.compile(r"%\(\w+\)[sd]")

    @staticmethod
    def find_matches(regex, search_string):
        matches = set()
        for match in re.findall(regex, search_string):
            matches.add(match)
        return matches

    def test_matching_conversion_specifications(self):
        regex = self.conversion_specification_re
        matches_english = self.find_matches(regex, self.english_string)
        matches_translation = self.find_matches(regex, self.translated_string)
        self.assertEqual(
            matches_english, matches_translation, self.english_string
        )

    def test_matching_non_literals(self):
        for symbol in "\t", "|", "%s", "%d", "%.2f":
            self.assertEqual(
                self.english_string.count(symbol),
                self.translated_string.count(symbol),
                "Symbol ('%s') doesn't match for '%s' and '%s'"
                % (symbol, self.english_string, self.translated_string),
            )

    def test_matching_ampersands(self):
        # If the original string contains zero or one ampersands, it may
        # be an accelerator. In that case, we don't require the
        # translated string to have an accelerator as well, because many
        # translators don't use it and it doesn't break the application.
        # However, if the original string contains more than one
        # ampersand it's probably HTML. In that case we do require the
        # number of ampersands to match exactly in the original and
        # translated string.
        translated_string = self.remove_umlauts(self.translated_string)
        nr_english_ampersand = self.english_string.count("&")
        nr_translated_ampersand = translated_string.count("&")
        if nr_english_ampersand <= 1 and "\n" not in self.english_string:
            self.assertTrue(
                nr_translated_ampersand in [0, 1],
                "'%s' has more than one '&'" % self.translated_string,
            )
        else:
            self.assertEqual(
                nr_english_ampersand,
                nr_translated_ampersand,
                "'%s' has more or less '&'s than '%s'"
                % (self.translated_string, self.english_string),
            )

    used_shortcuts = dict()
    # Some keyboard shortcuts are used more than once, list those here:
    max_shortcuts = {"Ctrl-RETURN": 2, "Shift+Ctrl+T": 3}

    def test_unique_short_cut(self):
        if "\t" in self.translated_string:
            shortcut = self.translated_string.split("\t")[1]
            shortcut_key = shortcut, self.language
            times_used = self.used_shortcuts.get(shortcut_key, 0)
            times_allowed = self.max_shortcuts.get(shortcut, 1)
            self.assertFalse(
                times_used > times_allowed,
                "Shortcut ('%s') used more "
                "than once in language %s." % shortcut_key,
            )
            self.used_shortcuts[shortcut_key] = times_used + 1

    def test_matching_short_cut(self):
        for shortcut_prefix in (
            "Ctrl+",
            "Ctrl-",
            "Shift+",
            "Shift-",
            "Alt+",
            "Alt-",
            "Shift+Ctrl+",
            "Shift-Ctrl-",
            "Shift+Alt+",
            "Shift-Alt-",
        ):
            self.assertEqual(
                self.english_string.count("\t" + shortcut_prefix),
                self.translated_string.count("\t" + shortcut_prefix),
                "Shortcut prefix ('%s') doesn't match for '%s' "
                "and '%s'"
                % (
                    shortcut_prefix,
                    self.english_string,
                    self.translated_string,
                ),
            )

    def test_short_cut_is_ascii(self):
        """Test that the translated short cut key is using ASCII
        only."""
        if "\t" in self.translated_string:
            shortcut = set(self.translated_string.split("\t")[1])
            self.assertTrue(
                shortcut & set(string.ascii_letters + string.digits)
            )

    @staticmethod
    def ellipsis_count(text):
        return text.count("...") + text.count("…")

    def test_matching_ellipses(self):
        self.assertEqual(
            self.ellipsis_count(self.english_string),
            self.ellipsis_count(self.translated_string),
            "Ellipses ('...') don't match for '%s' and '%s'"
            % (self.english_string, self.translated_string),
        )

    umlaut_re = re.compile(r"&[A-Za-z]uml;")

    @classmethod
    def remove_umlauts(cls, text):
        return re.sub(cls.umlaut_re, "", text)


class TranslationCoverageTestsMixin:
    def setUp(self):
        super().setUp()
        if not self.strings:
            self.skipTest("no template: generate %s" % TEMPLATE)

    def test_not_complete(self):
        if self.enabled:
            percent_done = 100.0 * len(self.translation) / len(self.strings)
            self.assertGreaterEqual(
                percent_done,
                90.0,
                "Translation for %s is only %.2f%% complete"
                % (self.language, percent_done),
            )

    def test_complete(self):
        if not self.enabled:
            percent_done = 100.0 * len(self.translation) / len(self.strings)
            self.assertLess(
                percent_done,
                90.0,
                "Translation for %s is %.2f%% complete but disabled"
                % (self.language, percent_done),
            )


def install_all_test_case_classes():
    all_strings = template_strings()
    for language, enabled in get_languages():
        install_test_case_classes(language, enabled, all_strings)


def template_strings():
    """Every translatable string: the template's msgids, or none when
    the template was not generated."""
    if not os.path.exists(TEMPLATE):
        return set()
    with tempfile.TemporaryDirectory() as folder:
        copy = os.path.join(folder, "messages.po")  # parse() reads .po
        shutil.copyfile(TEMPLATE, copy)
        po2dict.STRINGS.clear()
        po2dict.parse(copy)
    return po2dict.STRINGS - {""}  # Less the header


def get_languages():
    return [
        (language, enabled)
        for language, enabled in meta.data.languages.values()
        if language is not None
    ]


def install_test_case_classes(language, enabled, all_strings):
    # The .po files are read at startup, as the app does
    translation, _encoding = po2dict.parse(
        os.path.join(LOCALES, language + ".po")
    )
    for english_string, translated_string in translation.items():
        install_translation_test_case_class(
            language, english_string, translated_string
        )
    install_language_test_case_class(
        language, enabled, translation, all_strings
    )


def install_translation_test_case_class(
    language, english_string, translated_string
):
    test_case_class_name = translation_test_case_class_name(
        language, english_string
    )
    test_case_class = translation_test_case_class(
        test_case_class_name, language, english_string, translated_string
    )
    globals()[test_case_class_name] = test_case_class


def install_language_test_case_class(
    language, enabled, translation, all_strings
):
    test_case_class_name = language_test_case_class_name(language)
    test_case_class = language_test_case_class(
        test_case_class_name, language, enabled, translation, all_strings
    )
    globals()[test_case_class_name] = test_case_class


def translation_test_case_class_name(
    language, english_string, prefix="TranslationIntegrityTest"
):
    """Generate a class name for the test case class based on the
    language and the English string."""
    # Make sure we only use characters allowed in Python identifiers:
    english_string = english_string.replace(" ", "_")
    allowable_characters = string.ascii_letters + string.digits + "_"
    english_string = "".join(
        [char for char in english_string if char in allowable_characters]
    )
    class_name = "%s_%s_%s" % (prefix, language, english_string)
    count = 0
    while class_name in globals():  # Make sure className is unique
        count += 1
        class_name = "%s_%s_%s_%d" % (prefix, language, english_string, count)
    return class_name


def language_test_case_class_name(language, prefix="TranslationCoverageTests"):
    class_name = "%s_%s" % (prefix, language)
    count = 0
    while class_name in globals():
        count += 1
        class_name = "%s_%s_%s" % (prefix, language, count)
    return class_name


def translation_test_case_class(
    class_name, language, english_string, translated_string
):
    class_ = type(
        class_name, (TranslationIntegrityTestsMixin, test.TestCase), {}
    )
    class_.language = language
    class_.english_string = english_string
    class_.translated_string = translated_string
    return class_


def language_test_case_class(
    class_name, language, enabled, translation, all_strings
):
    class_ = type(
        class_name, (TranslationCoverageTestsMixin, test.TestCase), dict()
    )
    class_.translation = translation
    class_.enabled = enabled
    class_.strings = all_strings
    class_.language = language
    return class_


# Create all test cases and install them in the global name space:
install_all_test_case_classes()
