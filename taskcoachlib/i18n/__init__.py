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

import builtins
import ctypes
import functools
import locale
import os

import wx

from taskcoachlib import patterns, operating_system
from taskcoachlib.meta.debug import log_step
from . import po2dict


def _log_i18n(msg):
    """Log i18n-related messages for debugging."""
    log_step(msg, prefix="i18n")


# Directory containing .po files
_LOCALES_DIR = os.path.join(os.path.dirname(__file__), "locales")


class Translator(metaclass=patterns.Singleton):
    def __init__(self, language):
        self.__locale = None
        self.__language = {}
        _log_i18n(f"Initializing Translator with language: {language!r}")

        self._load_translation(language)
        self._set_locale(language)

    def _load_translation(self, language):
        """Load translation from .po file in locales directory."""
        # If a full path to .po file is given, load it directly
        if language.endswith(".po") and os.path.isfile(language):
            self._load_po_file(language)
            return

        # Try to find .po file in locales directory
        for lang_code in self._locale_strings(language):
            po_file = os.path.join(_LOCALES_DIR, f"{lang_code}.po")
            if os.path.isfile(po_file):
                self._load_po_file(po_file)
                _log_i18n(f"Loaded translation: {po_file}")
                return
            _log_i18n(f"Translation file not found: {po_file}")

        _log_i18n(f"No translation found for '{language}'. Using English.")

    def _load_po_file(self, po_filename):
        """Load translation directly from a .po file."""
        try:
            translations, _encoding = po2dict.parse(po_filename)
            self.__language = translations
        except Exception as e:
            _log_i18n(f"Failed to load {po_filename}: {e}")

    def _set_locale(self, language):
        """Try to set the locale, trying possibly multiple locale
        strings.

        IMPORTANT: wx.Locale objects must be properly managed to avoid
        segfaults. The old locale must be deleted before creating a new
        one. See:
        https://discuss.wxpython.org/t/questions-on-the-locale-issue/36084
        """
        _log_i18n(f"Setting locale for language: {language!r}")

        if not operating_system.is_gtk():
            try:
                locale.setlocale(locale.LC_ALL, "")
                _log_i18n("Set Python locale to system default (non-GTK)")
            except locale.Error as e:
                _log_i18n(f"Failed to set Python locale: {e}")

        # Set the wxPython locale:
        locale_set = False
        for locale_string in self._locale_strings(language):
            _log_i18n(f"Trying wx.Locale for: {locale_string!r}")
            language_info = wx.Locale.FindLanguageInfo(locale_string)
            if language_info:
                _log_i18n(
                    f"Found wx language info: {language_info.CanonicalName} "
                    f"(Language={language_info.Language})"
                )

                # CRITICAL: Delete old locale before creating new one to
                # prevent segfaults. The C++ locale object must be
                # destroyed first.
                if self.__locale is not None:
                    _log_i18n("Deleting previous wx.Locale object")
                    del self.__locale
                    self.__locale = None

                try:
                    # Suppress wx warning dialog if locale can't be
                    # fully set
                    with wx.LogNull():
                        self.__locale = wx.Locale(language_info.Language)
                    # Check if locale was properly initialized
                    if not self.__locale.IsOk():
                        _log_i18n(
                            "wx.Locale created but IsOk() returned False"
                        )
                    else:
                        _log_i18n("Created wx.Locale successfully")

                    # Add the wxWidgets message catalog. This is
                    # really only for py2exe'ified versions, but it
                    # doesn't seem to hurt on other platforms...
                    locale_dir = os.path.join(
                        wx.StandardPaths.Get().GetResourcesDir(), "locale"
                    )
                    self.__locale.AddCatalogLookupPathPrefix(locale_dir)
                    self.__locale.AddCatalog("wxstd")
                    locale_set = True
                    break
                except Exception as e:
                    _log_i18n(
                        f"Failed to create wx.Locale for {locale_string}: {e}"
                    )
                    self.__locale = None
            else:
                _log_i18n(f"No wx language info found for: {locale_string!r}")

        if not locale_set:
            _log_i18n(
                f"WARNING: Could not set wx.Locale for language '{language}'"
            )

        if operating_system.is_gtk():
            try:
                locale.setlocale(locale.LC_ALL, "")
                _log_i18n("Set Python locale to system default (GTK)")
            except locale.Error as e:
                # Mmmh. wx will display a message box later, so don't do
                # anything.
                _log_i18n(f"Failed to set Python locale on GTK: {e}")

        self._fix_broken_locales()

    def _fix_broken_locales(self):
        try:
            current_language = locale.getlocale(locale.LC_TIME)[0]
        except Exception as e:
            _log_i18n(f"Failed to get LC_TIME locale: {e}")
            return

        if current_language and "_NO" in current_language:
            _log_i18n(
                f"Detected problematic Norwegian locale: {current_language}"
            )
            # nb_BO and ny_NO cause crashes in the wx.DatePicker. Set
            # the time part of the locale to some other locale. Since we
            # don't know which ones are available we try a few. First
            # we try the default locale of the user (''). It's probably
            # *_NO, but it might be some other language so we try just
            # in case. Then we try English (GB) so the user at least
            # gets a European date and time format if that works. If all
            # else fails we use the default 'C' locale.
            for lang in ["", "en_GB.utf8", "C"]:
                try:
                    locale.setlocale(locale.LC_TIME, lang)
                    _log_i18n(f"Set LC_TIME to: {lang!r}")
                except locale.Error as e:
                    _log_i18n(f"Failed to set LC_TIME to {lang!r}: {e}")
                    continue
                try:
                    current_language = locale.getlocale(locale.LC_TIME)[0]
                except Exception:
                    break
                if current_language and "_NO" in current_language:
                    continue
                else:
                    break

    def _locale_strings(self, language):
        """Extract language and language_country from language if
        possible."""
        locale_strings = []
        if language:
            locale_strings.append(language)
            if "_" in language:
                locale_strings.append(language.split("_")[0])
        return locale_strings

    def translate(self, string):
        """Look up string in the current language dictionary. Return the
        passed string if no language dictionary is available or if the
        dictionary doesn't contain the string."""
        return self.__language.get(string, string)


def is_locale_available(language_code):
    """Check if a locale is available on the system for the given
    language code.

    This tests whether wx.Locale can be created for this language
    without actually creating one (which would affect the running
    application).
    """
    if not language_code:
        return True  # Default/empty means system locale

    # Get locale strings to try (e.g., "tr_TR" -> ["tr_TR", "tr"])
    locale_strings = [language_code]
    if "_" in language_code:
        locale_strings.append(language_code.split("_")[0])

    for locale_string in locale_strings:
        language_info = wx.Locale.FindLanguageInfo(locale_string)
        if language_info:
            # wx knows about this language, but is the system locale
            # installed? Try to check if the locale exists on the system
            try:
                # Test if we can set this locale temporarily
                test_locale_str = language_info.CanonicalName
                # Try common locale name formats
                for suffix in [".UTF-8", ".utf8", ""]:
                    try:
                        locale.setlocale(
                            locale.LC_ALL, test_locale_str + suffix
                        )
                        locale.setlocale(locale.LC_ALL, "")  # Reset
                        return True
                    except locale.Error:
                        continue
            except Exception:
                pass

    return False


def system_language(locale=locale):
    """The user's language, or None (docs/LOCALE.md). On Windows its
    regional format, which only locale.getdefaultlocale() reads there.
    Elsewhere the first set of LC_ALL, LC_MESSAGES and LANG, in POSIX
    order; else on macOS the first of its preferred languages, else
    the locale's; getdefaultlocale() reads LC_CTYPE, not LC_MESSAGES.
    C and POSIX name none."""
    if operating_system.is_windows():
        return locale.getdefaultlocale()[0] or None
    language = ""
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        language = os.environ.get(name, "")
        if language:
            break
    # Strip the encoding suffix (e.g., "de_DE.UTF-8" -> "de_DE")
    language = language.split(".")[0]
    if language in ("", "C", "POSIX") and operating_system.is_mac():
        # Started from the Finder, the app has no locale variables,
        # and the bundle's launcher sets the locale to en_US
        language = (_mac_preferred_language() or "").replace("-", "_")
    if language in ("", "C", "POSIX"):
        try:
            language = locale.getlocale(locale.LC_MESSAGES)[0]
        except Exception:
            language = None
    return None if language in ("C", "POSIX") else language or None


@functools.cache
def _mac_preferred_language():
    """The first language of macOS's Language & Region settings, such
    as "fr-CA", as wx reads it for its own system language; None if
    unknown. Read once: a change applies to apps started after it, and
    every string translated asks (translate())."""
    try:
        cf = ctypes.cdll.LoadLibrary(
            "/System/Library/Frameworks/"
            "CoreFoundation.framework/CoreFoundation"
        )
        pointer, index = ctypes.c_void_p, ctypes.c_long
        cf.CFLocaleCopyPreferredLanguages.restype = pointer
        cf.CFLocaleCopyPreferredLanguages.argtypes = []
        cf.CFArrayGetCount.restype = index
        cf.CFArrayGetCount.argtypes = [pointer]
        cf.CFArrayGetValueAtIndex.restype = pointer
        cf.CFArrayGetValueAtIndex.argtypes = [pointer, index]
        cf.CFStringGetCString.restype = ctypes.c_bool
        cf.CFStringGetCString.argtypes = [
            pointer,
            ctypes.c_char_p,
            index,
            ctypes.c_uint32,
        ]
        cf.CFRelease.restype = None
        cf.CFRelease.argtypes = [pointer]
    except (OSError, AttributeError) as reason:
        _log_i18n(f"No macOS preferred language: {reason}")
        return None
    languages = cf.CFLocaleCopyPreferredLanguages()
    if not languages:
        return None
    try:
        if cf.CFArrayGetCount(languages) < 1:
            return None
        text = ctypes.create_string_buffer(64)
        utf8 = 0x08000100  # kCFStringEncodingUTF8
        if not cf.CFStringGetCString(
            cf.CFArrayGetValueAtIndex(languages, 0), text, len(text), utf8
        ):
            return None
        return text.value.decode("utf-8") or None
    finally:
        cf.CFRelease(languages)


def translate(string):
    return Translator(system_language() or "en_US").translate(string)


_ = translate  # This prevents a warning from pygettext.py

# Inject into builtins for 3rdparty packages
builtins.__dict__["_"] = _
