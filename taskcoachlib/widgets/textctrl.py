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

from taskcoachlib import i18n, operating_system, patterns
from taskcoachlib.config import settings
from taskcoachlib.meta.debug import log_step
from taskcoachlib.tools import text as tools_text
from taskcoachlib.tools.markdown import markdown_to_html
import functools
import wx
import wx.stc as stc
import webbrowser
import re
from .htmlwindow import HtmlWindow

# Try to import enchant for spell checking
try:
    import enchant

    ENCHANT_AVAILABLE = True
except ImportError:
    ENCHANT_AVAILABLE = False

# Indicator number for spell check (0-31 available in Scintilla)
SPELLCHECK_INDICATOR = 0

wxEVT_PREVIEW_TOGGLED = wx.NewEventType()
EVT_PREVIEW_TOGGLED = wx.PyEventBinder(wxEVT_PREVIEW_TOGGLED, 1)


class PreviewToggledEvent(wx.PyCommandEvent):
    """F2 swapped the Markdown preview and the edit box.

    Posted by MultiLineTextCtrl after it toggled itself, so the
    editor holding it can keep its Preview button and the item's
    remembered state in step without toggling again.
    """

    def __init__(self, owner, show):
        super().__init__(wxEVT_PREVIEW_TOGGLED, owner.GetId())
        self.SetEventObject(owner)
        self.__show = show

    def GetValue(self):
        return self.__show


class SpellCheckMixin:
    """Utility class for spell check helper methods.

    Provides language detection and available languages list for the
    preferences UI. Actual spell checking is done by StyledTextCtrl.
    """

    @classmethod
    def _detect_language(cls):
        """Detect the system language for spell checking."""
        return i18n.system_language() or "en_US"

    @classmethod
    def get_available_languages(cls):
        """Get list of available spell check languages.

        Returns:
            List of language codes (e.g., ['en_US', 'de_DE', 'fr_FR'])
        """
        if not ENCHANT_AVAILABLE:
            return []
        try:
            return enchant.list_languages()
        except Exception as e:
            log_step("enchant.list_languages() failed: %s" % e, prefix="SPELL")
            return []


class _StyledTextCtrl(stc.StyledTextCtrl):
    """Inner StyledTextCtrl with theme colours, URL handling, and spell
    check.

    Uses Scintilla for spell check highlighting (squiggly underlines)
    and manual URL detection with clickable links. Theme colours
    (foreground, background, caret, selection) are applied from system
    settings.

    Use MultiLineTextCtrl (wrapper panel) in application code - it
    provides the native border, padding, focus indication, and
    highlight.

    Args:
        single_line: If True, prevents Enter key from creating newlines.
    """

    # Shared spell checker instance cache (per language)
    _spell_dicts = {}
    _word_pattern = re.compile(r"\b[a-zA-Z\u00C0-\u024F\u1E00-\u1EFF]+\b")
    _url_pattern = re.compile(
        r'(https?://[^\s<>"{}|\\^`\[\]]+|www\.[^\s<>"{}|\\^`\[\]]+)',
        re.IGNORECASE,
    )

    # Indicator numbers (0-31 available in Scintilla)
    URL_INDICATOR = 1

    def __init__(
        self,
        parent,
        text="",
        *args,
        single_line=False,
        spell_check=True,
        **kwargs
    ):
        # Filter out TextCtrl-specific kwargs that don't apply to
        # StyledTextCtrl
        kwargs.pop("style", None)
        super().__init__(parent, style=wx.BORDER_NONE)

        self._single_line = single_line
        self._spell_check_requested = spell_check  # User requested spell check
        self._spell_check_enabled = False
        self._spell_check_language = None
        self._misspelled_ranges = []
        self._url_ranges = []
        self.__data = None

        # Configure text control mode
        self._setup_text_mode()

        # Configure indicators (spell check and URL)
        self._setup_indicators()

        # Initialize text
        if text:
            self.SetText(text)
            self.SetCurrentPos(0)
            self.SetAnchor(0)
        # Undo takes back the user's typing, not the text loaded
        self.EmptyUndoBuffer()

        # Initialize spell checking
        self._init_spell_check()

        # URL handling
        try:
            self.__webbrowser = webbrowser.get()
        except webbrowser.Error:
            self.__webbrowser = None

        self.Bind(wx.EVT_LEFT_DOWN, self._on_left_click)
        self.Bind(stc.EVT_STC_UPDATEUI, self._on_update_ui)

        # Clear Scintilla's default Tab binding so Tab navigates focus.
        # See: https://proton-ce.sourceforge.net/rc/scintilla/pyframe/www.pyframe.com/stc/keymap.html
        self.CmdKeyClear(stc.STC_KEY_TAB, 0)
        self.CmdKeyClear(stc.STC_KEY_TAB, stc.STC_SCMOD_SHIFT)
        self.Bind(wx.EVT_KEY_DOWN, self._on_key_down)

        # Single line mode: also block Enter from inserting newlines
        if self._single_line:
            self.CmdKeyClear(stc.STC_KEY_RETURN, 0)
            self.CmdKeyClear(stc.STC_KEY_RETURN, stc.STC_SCMOD_SHIFT)

        # The squiggle colour Preferences saves (OK or Apply)
        patterns.Publisher().register_observer(
            self._on_squiggle_colour_changed,
            event_type="spellcheck.colours.changed",
        )
        self.Bind(wx.EVT_WINDOW_DESTROY, self._on_destroy)

    def _on_squiggle_colour_changed(self, event):
        self.IndicatorSetForeground(
            SPELLCHECK_INDICATOR, self._get_squiggle_color()
        )
        self.Refresh()

    def _on_destroy(self, event):
        patterns.Publisher().remove_observer(
            self._on_squiggle_colour_changed,
            event_type="spellcheck.colours.changed",
        )
        event.Skip()

    def select_text(self):
        """Select all the text, so that typing replaces it."""
        if operating_system.is_windows():
            self.SetInsertionPoint(0)  # Scroll to the left first
        self.SelectAll()

    def on_tabbed_to(self):
        """Tab brought the focus: one line is selected, several keep
        their caret, both as in the system's own text fields
        (docs/FOCUS_MANAGEMENT.md, Tab Selects a One-Line Field)."""
        if self._single_line:
            self.select_text()

    def _on_key_down(self, event):
        """Intercept keys for text controls.

        All modes:
          Tab/Shift+Tab -> navigate focus (no literal tabs)

        Single-line only:
          Enter -> navigate focus forward
          Ctrl+V -> paste with newlines stripped

        Multiline:
          Enter -> insert newline (normal behavior)
        """
        key_code = event.GetKeyCode()
        # Tab/Shift+Tab: always navigate focus (no literal tabs)
        if key_code == wx.WXK_TAB:
            self.Navigate(not event.ShiftDown())
            return
        # Single-line: Enter navigates, Ctrl+V strips newlines
        if self._single_line:
            if key_code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
                self.Navigate(True)
                return
            if event.ControlDown() and key_code == ord("V"):
                self._paste_without_newlines()
                return
        event.Skip()

    def _paste_without_newlines(self):
        """Paste clipboard text as one line."""
        if wx.TheClipboard.Open():
            try:
                if wx.TheClipboard.IsSupported(
                    wx.DataFormat(wx.DF_UNICODETEXT)
                ):
                    data = wx.TextDataObject()
                    wx.TheClipboard.GetData(data)
                    # Insert at current position (replacing selection if
                    # any)
                    self.ReplaceSelection(
                        tools_text.single_line(data.GetText())
                    )
            finally:
                wx.TheClipboard.Close()

    def _setup_text_mode(self):
        """Configure StyledTextCtrl for editing."""
        # Hide margins (line numbers, fold markers, etc.)
        self.SetMarginWidth(0, 0)
        self.SetMarginWidth(1, 0)
        self.SetMarginWidth(2, 0)

        # Word wrap: enabled for multiline, disabled for single-line
        if self._single_line:
            self.SetWrapMode(stc.STC_WRAP_NONE)
            self.SetUseVerticalScrollBar(False)
            self.SetUseHorizontalScrollBar(False)
        else:
            self.SetWrapMode(stc.STC_WRAP_WORD)

        self._apply_theme_colours()

    def _apply_theme_colours(self):
        """Apply system theme colours to the control."""
        font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
        self.StyleSetFont(stc.STC_STYLE_DEFAULT, font)
        self.StyleSetForeground(
            stc.STC_STYLE_DEFAULT,
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT),
        )
        self.StyleSetBackground(
            stc.STC_STYLE_DEFAULT,
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW),
        )
        self.StyleClearAll()
        self.SetCaretForeground(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT)
        )
        self.SetSelBackground(
            True, wx.SystemSettings.GetColour(wx.SYS_COLOUR_HIGHLIGHT)
        )
        self.SetSelForeground(
            True, wx.SystemSettings.GetColour(wx.SYS_COLOUR_HIGHLIGHTTEXT)
        )
        self.IndicatorSetForeground(
            SPELLCHECK_INDICATOR, self._get_squiggle_color()
        )

    def _get_squiggle_color(self):
        """Get the squiggle color from settings, respecting light/dark
        theme."""
        try:
            section = (
                "spellcheck_dark"
                if settings.window.theme_is_dark
                else "spellcheck_light"
            )
            color_tuple = settings.get(section, "squiggle_color")
            return wx.Colour(*color_tuple)
        except Exception as e:
            log_step(
                "squiggle colour load failed, using RED: %s" % e,
                prefix="SPELL",
            )
            return wx.RED

    def _setup_indicators(self):
        """Set up indicators for spell check and URLs."""
        # Spell check: squiggly underline with configurable color
        self.IndicatorSetStyle(SPELLCHECK_INDICATOR, stc.STC_INDIC_SQUIGGLE)
        self.IndicatorSetForeground(
            SPELLCHECK_INDICATOR, self._get_squiggle_color()
        )

        # URLs: blue underline with hotspot
        self.IndicatorSetStyle(self.URL_INDICATOR, stc.STC_INDIC_PLAIN)
        self.IndicatorSetForeground(self.URL_INDICATOR, wx.BLUE)
        self.IndicatorSetHoverStyle(self.URL_INDICATOR, stc.STC_INDIC_PLAIN)
        self.IndicatorSetHoverForeground(self.URL_INDICATOR, wx.BLUE)

        # Enable hotspot clicking
        self.SetHotspotActiveUnderline(True)
        self.SetHotspotActiveForeground(True, wx.BLUE)
        self.Bind(stc.EVT_STC_HOTSPOT_CLICK, self._on_hotspot_click)

    def _init_spell_check(self):
        """Initialize spell checking."""
        if not ENCHANT_AVAILABLE or not self._spell_check_requested:
            return

        self._spell_check_enabled = settings.spellcheck.enabled
        self._spell_check_language = settings.spellcheck.language or None

        if self._spell_check_enabled:
            self._highlight_later = patterns.later.debounced(
                self, 300, self._perform_highlighting
            )
            self.Bind(stc.EVT_STC_MODIFIED, self._on_text_modified)
            self.Bind(wx.EVT_CONTEXT_MENU, self._on_spell_check_context_menu)
            # Initial spell check and URL detection
            patterns.later.soon(self, self._perform_highlighting)

    def _on_text_modified(self, event):
        """Handle text changes - schedule spell check and URL
        detection."""
        event.Skip()
        if event.GetModificationType() & (
            stc.STC_MOD_INSERTTEXT | stc.STC_MOD_DELETETEXT
        ):
            self._highlight_later()

    def _get_spell_dict(self):
        """Get spell dictionary for current language."""
        if not ENCHANT_AVAILABLE:
            return None

        language = self._spell_check_language
        if language is None:
            language = SpellCheckMixin._detect_language()

        if language not in self._spell_dicts:
            try:
                self._spell_dicts[language] = enchant.Dict(language)
            except enchant.errors.DictNotFoundError:
                base_lang = language.split("_")[0] if "_" in language else None
                if base_lang:
                    try:
                        self._spell_dicts[language] = enchant.Dict(base_lang)
                    except enchant.errors.DictNotFoundError:
                        self._spell_dicts[language] = None
                else:
                    self._spell_dicts[language] = None

        return self._spell_dicts.get(language)

    def _perform_highlighting(self):
        """Perform spell checking and URL detection."""
        text = self.GetText()
        text_bytes = text.encode("utf-8")

        # Clear all indicators
        self.SetIndicatorCurrent(SPELLCHECK_INDICATOR)
        self.IndicatorClearRange(0, len(text_bytes))
        self.SetIndicatorCurrent(self.URL_INDICATOR)
        self.IndicatorClearRange(0, len(text_bytes))

        # Spell check
        self._misspelled_ranges = []
        if self._spell_check_enabled and ENCHANT_AVAILABLE:
            spell_dict = self._get_spell_dict()
            if spell_dict:
                self.SetIndicatorCurrent(SPELLCHECK_INDICATOR)
                for match in self._word_pattern.finditer(text):
                    word = match.group()
                    if len(word) > 1 and not spell_dict.check(word):
                        start = len(text[: match.start()].encode("utf-8"))
                        length = len(word.encode("utf-8"))
                        self._misspelled_ranges.append(
                            (match.start(), match.end(), word)
                        )
                        self.IndicatorFillRange(start, length)

        # URL detection
        self._url_ranges = []
        self.SetIndicatorCurrent(self.URL_INDICATOR)
        for match in self._url_pattern.finditer(text):
            url = match.group()
            char_start = match.start()
            char_end = match.end()
            byte_start = len(text[:char_start].encode("utf-8"))
            byte_length = len(url.encode("utf-8"))
            self._url_ranges.append((char_start, char_end, url))
            self.IndicatorFillRange(byte_start, byte_length)
            # Apply link styling
            self.StartStyling(byte_start)

    def _on_left_click(self, event):
        """Handle left click for URL opening."""
        pos = self.PositionFromPoint(event.GetPosition())
        text = self.GetText()
        byte_text = text.encode("utf-8")
        char_pos = len(byte_text[:pos].decode("utf-8", errors="replace"))

        for start, end, url in self._url_ranges:
            if start <= char_pos < end:
                if self.__webbrowser:
                    # Add protocol if missing
                    if url.lower().startswith("www."):
                        url = "http://" + url
                    try:
                        self.__webbrowser.open(url)
                    except Exception as message:
                        wx.MessageBox(
                            str(message), i18n._("Error opening URL")
                        )
                    return
        event.Skip()

    def _on_hotspot_click(self, event):
        """Handle hotspot click (URLs)."""
        pos = event.GetPosition()
        text = self.GetText()
        byte_text = text.encode("utf-8")
        char_pos = len(byte_text[:pos].decode("utf-8", errors="replace"))

        for start, end, url in self._url_ranges:
            if start <= char_pos < end:
                if self.__webbrowser:
                    if url.lower().startswith("www."):
                        url = "http://" + url
                    try:
                        self.__webbrowser.open(url)
                    except Exception as message:
                        wx.MessageBox(
                            str(message), i18n._("Error opening URL")
                        )
                return

    def _on_update_ui(self, event):
        """Update cursor when hovering over URLs."""
        event.Skip()
        pos = self.GetCurrentPos()
        text = self.GetText()
        byte_text = text.encode("utf-8")
        if pos <= len(byte_text):
            char_pos = len(byte_text[:pos].decode("utf-8", errors="replace"))
            for start, end, _ in self._url_ranges:
                if start <= char_pos < end:
                    self.SetCursor(wx.Cursor(wx.CURSOR_HAND))
                    return
        self.SetCursor(wx.Cursor(wx.CURSOR_IBEAM))

    def _on_spell_check_context_menu(self, event):
        """Show context menu with spelling suggestions."""
        if not self._spell_check_enabled or not ENCHANT_AVAILABLE:
            event.Skip()
            return

        # Get click position in text
        pos = event.GetPosition()
        if pos == wx.DefaultPosition:
            text_pos = self.GetCurrentPos()
        else:
            pos = self.ScreenToClient(pos)
            text_pos = self.PositionFromPoint(pos)

        # Convert byte position to character position
        text = self.GetText()
        byte_text = text.encode("utf-8")
        char_pos = len(byte_text[:text_pos].decode("utf-8", errors="replace"))

        # Check if we clicked on a misspelled word
        misspelled_word = None
        word_start = None
        word_end = None

        for start, end, word in self._misspelled_ranges:
            if start <= char_pos <= end:
                misspelled_word = word
                word_start = start
                word_end = end
                break

        if misspelled_word:
            spell_dict = self._get_spell_dict()
            if spell_dict:
                suggestions = spell_dict.suggest(misspelled_word)[:5]

                menu = wx.Menu()
                if suggestions:
                    for suggestion in suggestions:
                        item = menu.Append(wx.ID_ANY, suggestion)
                        replace = functools.partial(
                            self._replace_word,
                            word_start,
                            word_end,
                            suggestion,
                        )
                        self.Bind(
                            wx.EVT_MENU, lambda _event, r=replace: r(), item
                        )
                    menu.AppendSeparator()

                add_item = menu.Append(wx.ID_ANY, i18n._("Add to dictionary"))
                self.Bind(
                    wx.EVT_MENU,
                    lambda evt, w=misspelled_word: self._add_to_dictionary(w),
                    add_item,
                )

                ignore_item = menu.Append(wx.ID_ANY, i18n._("Ignore"))
                self.Bind(
                    wx.EVT_MENU,
                    lambda evt: self._perform_highlighting(),
                    ignore_item,
                )

                menu.AppendSeparator()
                self._add_standard_context_menu_items(menu)

                self.PopupMenu(menu)
                menu.Destroy()
                return

        event.Skip()

    def _add_standard_context_menu_items(self, menu):
        """Add standard Cut/Copy/Paste items to context menu."""
        cut_item = menu.Append(wx.ID_CUT, i18n._("Cut"))
        copy_item = menu.Append(wx.ID_COPY, i18n._("Copy"))
        paste_item = menu.Append(wx.ID_PASTE, i18n._("Paste"))
        menu.AppendSeparator()
        select_all_item = menu.Append(wx.ID_SELECTALL, i18n._("Select All"))

        self.Bind(wx.EVT_MENU, lambda e: self.Cut(), cut_item)
        self.Bind(wx.EVT_MENU, lambda e: self.Copy(), copy_item)
        self.Bind(wx.EVT_MENU, lambda e: self.Paste(), paste_item)
        self.Bind(wx.EVT_MENU, lambda e: self.SelectAll(), select_all_item)

    def _replace_word(self, start, end, replacement):
        """Replace a misspelled word."""
        text = self.GetText()
        new_text = text[:start] + replacement + text[end:]
        self.SetText(new_text)
        self.SetSelection(start + len(replacement), start + len(replacement))
        patterns.later.soon(self, self._perform_highlighting)

    def _add_to_dictionary(self, word):
        """Add word to personal dictionary."""
        spell_dict = self._get_spell_dict()
        if spell_dict:
            try:
                spell_dict.add(word)
                patterns.later.soon(self, self._perform_highlighting)
            except Exception as e:
                log_step(
                    "add word to dictionary failed: %s" % e, prefix="SPELL"
                )

    # Compatibility methods to match wx.TextCtrl interface
    def GetValue(self):
        """Get the text value (TextCtrl compatibility)."""
        return tools_text.multi_line(self.GetText())

    def SetValue(self, value):
        """Set the text value (TextCtrl compatibility)."""
        self.SetText(value)
        self.EmptyUndoBuffer()
        patterns.later.soon(self, self._perform_highlighting)

    def AppendText(self, text):
        """Append text (TextCtrl compatibility)."""
        self.AddText(text)
        patterns.later.soon(self, self._perform_highlighting)

    def GetInsertionPoint(self):
        """Get cursor position (TextCtrl compatibility)."""
        return self.GetCurrentPos()

    def SetInsertionPoint(self, pos):
        """Set cursor position (TextCtrl compatibility)."""
        self.SetCurrentPos(pos)
        self.SetAnchor(pos)

    def GetRange(self, start, end):
        """Get text range (TextCtrl compatibility)."""
        return self.GetTextRange(start, end)

    def SetData(self, data):
        """Store arbitrary data with the control."""
        self.__data = data

    def GetData(self):
        """Get stored data."""
        return self.__data

    def set_spell_check_enabled(self, enabled):
        """Enable or disable spell checking."""
        self._spell_check_enabled = enabled
        self._perform_highlighting()

    def set_spell_check_language(self, language):
        """Set spell check language."""
        self._spell_check_language = language or None
        if self._spell_check_enabled:
            self._perform_highlighting()


class PreviewHtmlWindow(HtmlWindow):
    """Read-only Markdown preview, links in the web browser.

    Same pattern as dialog.HtmlWindowThatUsesWebBrowserForExternalLinks,
    but every http/www/mailto link opens outside: the converter marks
    its links target _blank, bare addresses have no target at all.

    Shown in the theme's disabled text box, as a read-only date field
    is, its text in the edit box's colour (docs/MARKDOWN.md).
    """

    def __init__(self, parent):
        super().__init__(parent)
        normal = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
        fixed = wx.Font(
            normal.GetPointSize(),
            wx.FONTFAMILY_TELETYPE,
            wx.FONTSTYLE_NORMAL,
            wx.FONTWEIGHT_NORMAL,
        )
        # The system's own size for the text (wx.html's default is the
        # third), the headings scaled from it as on GitHub: 2, 1.5 and
        # 1.25 times for the first three levels
        base = normal.GetPointSize()
        self.SetFonts(
            normal.GetFaceName(),
            fixed.GetFaceName() or "Monospace",
            [
                round(base * scale)
                for scale in (0.75, 0.85, 1, 1, 1.25, 1.5, 2)
            ],
        )
        # No margin of its own: the box places it where the edit box
        # puts its text, so text the preview leaves as it is stays put
        self.SetBorders(0)
        # Long pages scroll like the edit box does: a vertical bar
        # always shows, since overlay scrollbars hide the only way
        # down; horizontal as needed for long code lines
        self.ShowScrollbars(wx.SHOW_SB_DEFAULT, wx.SHOW_SB_ALWAYS)

    def OnLinkClicked(self, link):
        href = link.GetHref()
        if href.lower().startswith("www."):
            href = "http://" + href
        # Anything else (a file, another scheme) would load into the
        # preview itself, replacing the text with no way back
        if href.lower().startswith(("http://", "https://", "mailto:")):
            try:
                webbrowser.open(href)
            except webbrowser.Error as message:
                wx.MessageBox(str(message), i18n._("Error opening URL"))


class MultiLineTextCtrl(wx.Panel):
    """Text control with native border, focus indication, and spell
    check.

    Wraps _StyledTextCtrl in a panel that draws the native text control
    border using RendererNative, providing proper focus indication on
    GTK3. StyledTextCtrl (Scintilla) cannot display native focus borders
    on its own.

    A Markdown preview (docs/MARKDOWN.md) swaps a read-only wx.html
    window in for the box; the text stays as typed, only the display is
    converted."""

    _native_padding = None  # Cached native padding value

    @classmethod
    def _get_native_padding(cls, parent):
        """Get the native TextCtrl padding by querying the GTK theme."""
        if cls._native_padding is not None:
            return cls._native_padding

        # Try to get padding from GTK directly via PyGObject
        if operating_system.is_gtk():
            try:
                import gi

                gi.require_version("Gtk", "3.0")
                from gi.repository import Gtk

                entry = Gtk.Entry()
                padding = entry.get_style_context().get_padding(
                    Gtk.StateFlags.NORMAL
                )
                if padding.left > 0:
                    cls._native_padding = padding.left
                    return cls._native_padding
            except Exception as e:
                log_step("GTK padding probe failed: %s" % e, prefix="TEXTCTRL")

        # Fallback: try wxPython GetMargins (works on Windows)
        try:
            temp = wx.TextCtrl(
                parent, -1, "X", style=wx.TE_MULTILINE | wx.BORDER_DEFAULT
            )
            margins = temp.GetMargins()
            temp.Destroy()
            if margins.x > 0:
                cls._native_padding = margins.x
                return cls._native_padding
        except Exception as e:
            log_step(
                "wxPython GetMargins probe failed: %s" % e, prefix="TEXTCTRL"
            )

        # Last fallback
        cls._native_padding = 6
        return cls._native_padding

    def __init__(
        self,
        parent,
        text="",
        *args,
        single_line=False,
        spell_check=True,
        **kwargs
    ):
        style = kwargs.pop("style", 0)
        super().__init__(parent, style=wx.BORDER_NONE)

        self._single_line = single_line
        self._has_focus = False
        self._padding = self._get_native_padding(parent)

        # Create the inner text control
        self._text_ctrl = _StyledTextCtrl(
            self,
            text,
            *args,
            single_line=single_line,
            spell_check=spell_check,
            style=style,
            **kwargs
        )
        self._preview_ctrl = None  # Made when preview first shows
        self._is_preview = False
        self._preview_in_box = True  # Set at each render

        # Don't set explicit bg - inherit from parent so corners
        # auto-update on theme change (explicit bg prevents inheritance)

        # Use sizer to add padding
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(self._text_ctrl, 1, wx.EXPAND | wx.ALL, self._padding)
        self.SetSizer(sizer)
        self._sizer = sizer

        # For single-line mode, constrain height to one line
        if single_line:
            font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
            dc = wx.ScreenDC()
            dc.SetFont(font)
            text_height = dc.GetTextExtent("Ay")[1]
            total_height = text_height + (self._padding * 2) + 4
            self.SetMinSize((-1, total_height))
            self.SetMaxSize((-1, total_height))

        # Bind focus events to update focus state and repaint
        self._text_ctrl.Bind(wx.EVT_SET_FOCUS, self._on_focus)
        self._text_ctrl.Bind(wx.EVT_KILL_FOCUS, self._on_kill_focus)
        # F2 swaps the Markdown preview and the edit box, in
        # either mode (docs/MARKDOWN.md). Bound after the inner
        # box's own key handler so a plain F2 never reaches it.
        self._text_ctrl.Bind(wx.EVT_KEY_DOWN, self._on_preview_key)

        # Bind paint event to draw native border
        self.Bind(wx.EVT_PAINT, self._on_paint)
        self._last_window_bg = wx.SystemSettings.GetColour(
            wx.SYS_COLOUR_WINDOW
        )

    def _on_focus(self, event):
        """Update focus state and repaint."""
        self._has_focus = True
        self.Refresh()
        event.Skip()

    def _on_kill_focus(self, event):
        """Update focus state and repaint."""
        self._has_focus = False
        self.Refresh()
        event.Skip()

    def _on_paint(self, event):
        """Draw native TextCtrl border using RendererNative."""
        # Also for a preview: wx's documentation requires one in every
        # paint handler (wxMSW 3.3 copes without, validating the
        # window itself)
        dc = wx.PaintDC(self)
        self._paint_border(dc)
        # Detect theme change here: EVT_SYS_COLOUR_CHANGED does not get
        # past the AuiManager of an AGW AuiNotebook (editor pages)
        window_bg = wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW)
        if self._last_window_bg != window_bg:
            self._last_window_bg = window_bg
            patterns.later.soon(
                self._text_ctrl, self._text_ctrl._apply_theme_colours
            )
            if self._is_preview and self._preview_ctrl is not None:
                patterns.later.soon(self, self._render_preview)

    def _paint_border(self, dc):
        """The edit box: the theme's text box, focused while it has the
        focus. The preview: the theme's disabled text box, as a
        read-only date field shows; while it has the focus, the focused
        edit box's highlight over it (docs/FOCUS_MANAGEMENT.md): a
        theme may draw no focus on a disabled box. Both drawn by the
        system theme, never in colours or sizes of ours."""
        rect = self.GetClientRect()
        renderer = wx.RendererNative.Get()
        if not self._is_preview:
            flags = wx.CONTROL_FOCUSED if self._has_focus else 0
            renderer.DrawTextCtrl(self, dc, rect, flags)
            return
        if self._preview_in_box:
            renderer.DrawTextCtrl(self, dc, rect, wx.CONTROL_DISABLED)
        if self._has_focus:
            dc.DrawBitmap(self._focused_frame(rect.GetSize()), 0, 0, True)

    def _disabled_field_colour(self):
        """The disabled text box's field as the theme draws it, read in
        its middle: no system colour names it. The preview's page takes
        it, so box and page show as one field."""
        size = self.GetClientSize()
        size.IncTo(wx.Size(32, 32))  # Before the first layout
        bitmap = wx.Bitmap(size)
        dc = wx.MemoryDC(bitmap)
        dc.SetBackground(
            wx.Brush(self._preview_window().GetBackgroundColour())
        )
        dc.Clear()
        wx.RendererNative.Get().DrawTextCtrl(
            self, dc, wx.Rect(size), wx.CONTROL_DISABLED
        )
        dc.SelectObject(wx.NullBitmap)
        return self._middle_colour(bitmap)

    def _focused_frame(self, size):
        """The focused edit box as the theme draws it, its field left
        out: the theme draws field and frame in one call, so the
        field's colour, read in the middle, is masked. What is left is
        the theme's own focus highlight, on the window's colour."""
        bitmap = wx.Bitmap(size)
        dc = wx.MemoryDC(bitmap)
        dc.SetBackground(
            wx.Brush(self._preview_window().GetBackgroundColour())
        )
        dc.Clear()
        wx.RendererNative.Get().DrawTextCtrl(
            self, dc, wx.Rect(size), wx.CONTROL_FOCUSED
        )
        dc.SelectObject(wx.NullBitmap)
        field = self._middle_colour(bitmap)
        bitmap.SetMask(wx.Mask(bitmap, field))
        return bitmap

    @staticmethod
    def _middle_colour(bitmap):
        """The colour in the middle of a bitmap, read from its image: a
        memory DC on macOS reads no pixel (wxWidgets 3.3.1,
        wxGCDCImpl::DoGetPixel gives an invalid colour)."""
        image = bitmap.ConvertToImage()
        x, y = image.GetWidth() // 2, image.GetHeight() // 2
        return wx.Colour(
            image.GetRed(x, y), image.GetGreen(x, y), image.GetBlue(x, y)
        )

    def is_preview(self):
        """Whether the read-only Markdown preview shows instead of the
        box."""
        return self._is_preview

    def set_preview(self, show=True):
        """Show the Markdown preview (True) or go back to editing
        (False)."""
        if self._single_line or show == self._is_preview:
            return
        if show:
            if self._preview_ctrl is None:
                self._preview_ctrl = PreviewHtmlWindow(self)
                self._preview_ctrl.Bind(wx.EVT_KEY_DOWN, self._on_preview_key)
                # Its focus shown as the edit box's is (_paint_border)
                self._preview_ctrl.Bind(wx.EVT_SET_FOCUS, self._on_focus)
                self._preview_ctrl.Bind(wx.EVT_KILL_FOCUS, self._on_kill_focus)
                # Where the edit box puts its text: inside the same
                # padding, after Scintilla's own left margin, read from
                # it; the row hides with the preview
                row = wx.BoxSizer(wx.HORIZONTAL)
                row.Add(
                    self._preview_ctrl,
                    1,
                    wx.EXPAND | wx.LEFT,
                    self._text_ctrl.GetMarginLeft(),
                )
                self._sizer.Add(row, 1, wx.EXPAND | wx.ALL, self._padding)
            self._render_preview()
            self._text_ctrl.Hide()
            self._preview_ctrl.Show()
        else:
            self._preview_ctrl.Hide()
            self._text_ctrl.Show()
        self._is_preview = show
        self._sizer.Layout()
        self.Refresh()

    def toggle_preview(self):
        """Swap the preview and the edit box."""
        self.set_preview(not self._is_preview)

    def _on_preview_key(self, event):
        """Swap the preview and the edit box on plain F2.

        The default when the focus is on the long text box,
        whether the preview or the edit box shows: the toggle
        itself stays in the shared box so every description gets
        it, and the editor holding it follows through
        EVT_PREVIEW_TOGGLED (its button, the remembered state).
        """
        if (
            event.GetKeyCode() == wx.WXK_F2
            and not event.HasAnyModifiers()
            and not self._single_line
        ):
            self.toggle_preview()
            if self._is_preview:
                if self._preview_ctrl is not None:
                    self._preview_ctrl.SetFocus()
            else:
                self._text_ctrl.SetFocus()
            wx.PostEvent(self, PreviewToggledEvent(self, self._is_preview))
            return
        event.Skip()

    def _preview_window(self):
        """The window whose colour shows around the box: its own, not
        the panel's stock grey on GTK."""
        return wx.GetTopLevelParent(self) or self

    @staticmethod
    def _html_colour(colour):
        return "#%02x%02x%02x" % (colour.Red(), colour.Green(), colour.Blue())

    def _preview_colours(self):
        """The page and text colours: the disabled box's field and the
        edit box's text. Where the box drawn stays light in dark mode
        (wxWidgets 3.3.1 on Windows and macOS: docs/MARKDOWN.md), its
        light text would not show on it: there the preview stays the
        window's text on the window, without the box, as released."""
        window = self._preview_window()
        field = self._disabled_field_colour()
        background = window.GetBackgroundColour()
        self._preview_in_box = (field.GetLuminance() < 0.5) == (
            background.GetLuminance() < 0.5
        )
        if self._preview_in_box:
            return field, wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT)
        return background, window.GetForegroundColour()

    def _render_preview(self):
        """Render the text again, in the theme's colours."""
        page, text = self._preview_colours()
        # The code's shade goes with the page the theme really draws,
        # not the Mode setting: with the dark Mode chosen on a light
        # desktop the box stays light
        dark = page.GetLuminance() < 0.5
        grey = wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        self._preview_ctrl.SetPage(
            markdown_to_html(
                self.GetValue(),
                code_background="#3d3d3d" if dark else "#f0f0f0",
                quote_colour=self._html_colour(grey),
                text_colour=self._html_colour(text),
            )
        )
        # Reasserted after every page: the window manages its own bars
        # on layout and long pages must keep a visible way down
        self._preview_ctrl.ShowScrollbars(
            wx.SHOW_SB_DEFAULT, wx.SHOW_SB_ALWAYS
        )
        self._preview_ctrl.SetBackgroundColour(page)
        if self._is_preview:
            self.Refresh()  # The box too, should it come or go
            self._preview_ctrl.Refresh()

    # Proxy common TextCtrl methods to the inner control
    def GetValue(self, *args, **kwargs):
        return self._text_ctrl.GetValue(*args, **kwargs)

    def SetValue(self, *args, **kwargs):
        result = self._text_ctrl.SetValue(*args, **kwargs)
        if self._is_preview and self._preview_ctrl is not None:
            self._render_preview()
        return result

    def AppendText(self, *args, **kwargs):
        return self._text_ctrl.AppendText(*args, **kwargs)

    def SetFont(self, *args, **kwargs):
        return self._text_ctrl.SetFont(*args, **kwargs)

    def GetFont(self, *args, **kwargs):
        return self._text_ctrl.GetFont(*args, **kwargs)

    def SetForegroundColour(self, *args, **kwargs):
        return self._text_ctrl.SetForegroundColour(*args, **kwargs)

    def SetBackgroundColour(self, colour):
        super().SetBackgroundColour(colour)
        if hasattr(self, "_text_ctrl"):
            self._text_ctrl.SetBackgroundColour(colour)

    def SetData(self, data):
        return self._text_ctrl.SetData(data)

    def GetData(self):
        return self._text_ctrl.GetData()

    def CanUndo(self):
        return self._text_ctrl.CanUndo()

    def Undo(self):
        return self._text_ctrl.Undo()

    def CanRedo(self):
        return self._text_ctrl.CanRedo()

    def Redo(self):
        return self._text_ctrl.Redo()

    def SetInsertionPoint(self, *args, **kwargs):
        return self._text_ctrl.SetInsertionPoint(*args, **kwargs)

    def GetInsertionPoint(self):
        return self._text_ctrl.GetInsertionPoint()

    def GetRange(self, *args, **kwargs):
        return self._text_ctrl.GetRange(*args, **kwargs)

    def SetFocus(self):
        if self._is_preview and self._preview_ctrl is not None:
            return self._preview_ctrl.SetFocus()
        return self._text_ctrl.SetFocus()

    def Bind(self, event, handler, *args, **kwargs):
        # Text and focus events go to inner control; others to panel
        if event in (
            wx.EVT_TEXT_URL,
            wx.EVT_TEXT_ENTER,
            wx.EVT_SET_FOCUS,
            wx.EVT_KILL_FOCUS,
        ):
            return self._text_ctrl.Bind(event, handler, *args, **kwargs)
        return super().Bind(event, handler, *args, **kwargs)

    def SetSelection(self, from_pos, to_pos):
        # wx.TextCtrl convention: (-1, -1) means "select all"
        if from_pos == -1 and to_pos == -1:
            return self._text_ctrl.SelectAll()
        return self._text_ctrl.SetSelection(from_pos, to_pos)

    def SelectAll(self):
        return self._text_ctrl.SelectAll()

    def select_text(self):
        self._text_ctrl.select_text()

    def set_spell_check_enabled(self, enabled):
        return self._text_ctrl.set_spell_check_enabled(enabled)

    def set_spell_check_language(self, language):
        return self._text_ctrl.set_spell_check_language(language)


def single_line_text_ctrl(parent, value="", spell_check=True, **kwargs):
    """Single-line text control with optional spell checking.

    This is a convenience wrapper that creates a MultiLineTextCtrl with
    single_line=True, which prevents Enter from creating newlines.

    Args:
        spell_check: Enable spell checking (default True). Set False
            for fields like file paths or URLs.
    """
    return MultiLineTextCtrl(
        parent, value, single_line=True, spell_check=spell_check, **kwargs
    )


def read_only_text(parent, value="", multiline=False):
    """A value the user cannot change, drawn as the window's text, not
    in an input box (docs/DEVELOPMENT.md, Design, "Read-only looks
    read-only"). One line is a label, cut at the end when too long, with
    the whole value as its tooltip. Several lines scroll in a read-only
    box with the window's colour."""
    if multiline:
        style = wx.TE_READONLY | wx.TE_MULTILINE | wx.TE_DONTWRAP
        ctrl = wx.TextCtrl(parent, value=value, style=style)
        ctrl.SetBackgroundColour(parent.GetBackgroundColour())
        return ctrl
    ctrl = wx.StaticText(parent, label=value, style=wx.ST_ELLIPSIZE_END)
    if value:
        ctrl.SetToolTip(value)
    return ctrl
