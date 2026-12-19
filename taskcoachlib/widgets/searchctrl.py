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

import re
import wx
from taskcoachlib import patterns
from taskcoachlib.gui.icons.icon_library import icon_catalog, LIST_ICON_SIZE
from taskcoachlib.widgets import tooltip
from taskcoachlib.i18n import _


class _SearchCtrlInner(tooltip.ToolTipMixin, wx.SearchCtrl):
    """Inner search control with all the search functionality.

    This is wrapped by SearchCtrl (wx.Panel) for Wayland-compatible popup positioning.
    """

    # Debounce delay in milliseconds - wait this long after user stops typing
    # before triggering the search. This prevents expensive operations on every keystroke.
    SEARCH_DEBOUNCE_DELAY_MS = 500

    def __init__(self, parent, wrapper, *args, **kwargs):
        self.__wrapper = wrapper  # The wrapping Panel for popup positioning
        self.__callback = kwargs.pop("callback")
        self.__match_case = kwargs.pop("matchCase", False)
        self.__include_sub_items = kwargs.pop("includeSubItems", False)
        self.__search_description = kwargs.pop("searchDescription", False)
        self.__regular_expression = kwargs.pop("regularExpression", False)
        self.__bitmap_size = kwargs.pop(
            "size", (LIST_ICON_SIZE, LIST_ICON_SIZE)
        )
        self.__debounce_delay = kwargs.pop(
            "debounceDelay", self.SEARCH_DEBOUNCE_DELAY_MS
        )
        value = kwargs.pop("value", "")
        super().__init__(parent, *args, **kwargs)
        self.SetSearchMenuBitmap(
            self.get_bitmap("taskcoach_actions_magnifier_glass_dropdown_icon")
        )
        self.SetSearchBitmap(self.get_bitmap("nuvola_apps_xmag"))
        self.SetCancelBitmap(self.get_bitmap("nuvola_status_dialog-error"))
        self.__find_later = patterns.later.debounced(
            self, self.__debounce_delay, lambda: self.on_find(None)
        )
        self.__recent_searches = []
        self.__max_recent_searches = 5
        self.__tooltip = tooltip.SimpleToolTip(self)
        self.create_menu()
        self.bind_event_handlers()
        self.SetValue(value)

    def GetMainWindow(self):
        return self

    def get_text_ctrl(self):
        text_ctrl = [
            child
            for child in self.GetChildren()
            if isinstance(child, wx.TextCtrl)
        ]
        return text_ctrl[0] if text_ctrl else self

    def get_bitmap(self, icon_id):
        return icon_catalog.get_bitmap(icon_id, self.__bitmap_size[0])

    def create_menu(self):
        # pylint: disable=W0201
        menu = wx.Menu()
        self.__match_case_menu_item = menu.AppendCheckItem(
            wx.ID_ANY, _("&Match case"), _("Match case when filtering")
        )
        self.__match_case_menu_item.Check(self.__match_case)
        self.__include_sub_items_menu_item = menu.AppendCheckItem(
            wx.ID_ANY,
            _("&Include sub items"),
            _("Include sub items of matching items in the search results"),
        )
        self.__include_sub_items_menu_item.Check(self.__include_sub_items)
        self.__search_description_menu_item = menu.AppendCheckItem(
            wx.ID_ANY,
            _("&Search description too"),
            _("Search both subject and description"),
        )
        self.__search_description_menu_item.Check(self.__search_description)
        self.__regular_expression_menu_item = menu.AppendCheckItem(
            wx.ID_ANY,
            _("&Regular Expression"),
            _("Consider search text as a regular expression"),
        )
        self.__regular_expression_menu_item.Check(self.__regular_expression)
        self.SetMenu(menu)

    def _on_search_button(self, event):  # pylint: disable=W0613
        """Handle search dropdown button click with Wayland-compatible positioning.

        On Wayland, popups position relative to their transient parent window.
        By calling PopupMenu on the wrapper Panel (not on self), we establish
        the Panel as the transient parent. Position arguments are irrelevant -
        Wayland's compositor handles placement.

        See docs/PYTHON3_MIGRATION_3.md, Search Drop-down Position on
        Wayland.
        """
        self.hide_tip()
        menu = self.GetMenu()
        if menu:
            self.__wrapper.PopupMenu(menu)
        # Don't Skip - we handle the menu ourselves

    def bind_event_handlers(self):
        # pylint: disable=W0142,W0612,W0201
        for args in [
            (wx.EVT_TEXT_ENTER, self.on_find),
            (wx.EVT_TEXT, self.on_find_later),
            (wx.EVT_SEARCHCTRL_CANCEL_BTN, self.on_cancel),
            (wx.EVT_SEARCHCTRL_SEARCH_BTN, self._on_search_button),
        ]:
            self.Bind(*args)
        # The menu's own: wx offers a popup menu's events to the menu
        # first, whichever window pops it up (src/common/menucmn.cpp,
        # DoProcessEvent()): this control, or the panel around it
        # (_on_search_button(), Alt+Down)
        menu = self.GetMenu()
        for handler, item in [
            (self.on_match_case_menu_item, self.__match_case_menu_item),
            (
                self.on_include_sub_items_menu_item,
                self.__include_sub_items_menu_item,
            ),
            (
                self.on_search_description_menu_item,
                self.__search_description_menu_item,
            ),
            (
                self.on_regular_expression_menu_item,
                self.__regular_expression_menu_item,
            ),
        ]:
            menu.Bind(wx.EVT_MENU, handler, item)
        # Precreate menu item ids for the recent searches and bind the event
        # handler for those menu item ids. It's no problem that the actual menu
        # items don't exist yet.
        # Consecutive, for the range binding; the references keep them
        # reserved
        self.__recent_search_id_refs = wx.NewIdRef(
            count=self.__max_recent_searches
        )
        self.__recent_search_menu_item_ids = [
            int(ref) for ref in self.__recent_search_id_refs
        ]
        menu.Bind(
            wx.EVT_MENU_RANGE,
            self.on_recent_search_menu_item,
            id=self.__recent_search_menu_item_ids[0],
            id2=self.__recent_search_menu_item_ids[-1],
        )

    def is_valid(self):
        if self.__regular_expression:
            try:
                re.compile(self.GetValue())
            except re.error:
                return False
        return True

    def on_find_later(self, event):  # pylint: disable=W0613
        """
        Debounce search operations using a timer.

        This implements the "search-as-you-type" debouncing pattern:
        - Restarts the timer on each keystroke
        - Only triggers the actual search after user stops typing
        - Prevents expensive filtering operations on every character

        This is a best practice for search UX, used by Google, VS Code, etc.
        """
        self.__find_later()

    def on_find(self, event):  # pylint: disable=W0613
        """
        Execute the actual search operation.

        This is called either:
        - After the debounce timer expires (user stopped typing)
        - Immediately when user presses Enter (EVT_TEXT_ENTER)
        - Immediately when changing search options via menu

        Best practice: Stop any pending timer to prevent double execution.
        """
        # Cancel any pending debounced search
        self.__find_later.cancel()
        if not self.IsEnabled():
            return
        if not self.is_valid():
            self.__tooltip.set_data(
                [
                    (
                        None,
                        [
                            _("This is an invalid regular expression."),
                            _("Defaulting to substring search."),
                        ],
                    )
                ]
            )
            x, y = self.GetParent().ClientToScreen(*self.GetPosition())
            height = self.GetClientSize()[1]
            self.do_show_tip(x + 3, y + height + 4, self.__tooltip)
        else:
            self.hide_tip()
        search_string = self.GetValue()
        if search_string:
            self.remember_search_string(search_string)
        self.ShowCancelButton(bool(search_string))
        self.__callback(
            search_string,
            self.__match_case,
            self.__include_sub_items,
            self.__search_description,
            self.__regular_expression,
        )

    def on_cancel(self, event):
        """
        Handle search cancellation (clear button clicked).

        Best practice: Clear search immediately without debouncing.
        Users expect instant feedback when clearing a search.
        """
        self.SetValue("")
        self.on_find(event)  # Immediate search, not debounced
        event.Skip()

    def on_match_case_menu_item(self, event):
        self.__match_case = event.IsChecked()
        self.on_find(event)
        # XXXFIXME: when skipping on OS X, we receive several events with different
        # IsChecked(), the last one being False. I can't reproduce this in a unit
        # test. Not skipping the event doesn't harm on other platforms (tested by
        # hand)

    def on_include_sub_items_menu_item(self, event):
        self.__include_sub_items = event.IsChecked()
        self.on_find(event)

    def on_search_description_menu_item(self, event):
        self.__search_description = event.IsChecked()
        self.on_find(event)

    def on_regular_expression_menu_item(self, event):
        self.__regular_expression = event.IsChecked()
        self.on_find(event)

    def on_recent_search_menu_item(self, event):
        self.SetValue(
            self.__recent_searches[
                event.GetId() - self.__recent_search_menu_item_ids[0]
            ]
        )
        self.on_find(event)
        # Don't call event.Skip(). It will result in this event handler being
        # called again with the next menu item since wxPython thinks the
        # event has not been dealt with (on Mac OS X at least).

    def remember_search_string(self, search_string):
        if search_string in self.__recent_searches:
            self.__recent_searches.remove(search_string)
        self.__recent_searches.insert(0, search_string)
        if len(self.__recent_searches) > self.__max_recent_searches:
            self.__recent_searches.pop()
        self.update_recent_searches()

    def update_recent_searches(self):
        menu = self.GetMenu()
        self.remove_recent_searches(menu)
        self.add_recent_searches(menu)

    def remove_recent_searches(self, menu):
        while menu.GetMenuItemCount() > 4:
            item = menu.FindItemByPosition(4)
            menu.DestroyItem(item)

    def add_recent_searches(self, menu):
        menu.AppendSeparator()
        item = menu.Append(wx.ID_ANY, _("Recent searches"))
        item.Enable(False)
        for index, search_string in enumerate(self.__recent_searches):
            menu.Append(
                self.__recent_search_menu_item_ids[index], search_string
            )

    def Enable(self, enable=True):  # pylint: disable=W0221
        """When wx.SearchCtrl is disabled it doesn't grey out the buttons,
        so we remove those."""
        self.SetValue("" if enable else _("Viewer not searchable"))
        super().Enable(enable)
        self.ShowCancelButton(enable and bool(self.GetValue()))
        self.ShowSearchButton(enable)

    def on_before_show_tooltip(self, x, y):
        return None


class SearchCtrl(wx.Panel):
    """SearchCtrl wrapped in a tight-fitting Panel for Wayland popup compatibility.

    On Wayland, popup menus must be positioned relative to their transient parent.
    By wrapping the SearchCtrl in a tight-fitting Panel and calling PopupMenu
    on the Panel, we establish the correct transient parent relationship.

    This is the modern best practice for Wayland-compatible popup positioning.
    See docs/PYTHON3_MIGRATION_3.md, Search Drop-down Position on
    Wayland.
    """

    def __init__(self, parent, *args, **kwargs):
        # Extract style before passing to Panel (style is for inner SearchCtrl)
        style = kwargs.pop("style", 0)
        super().__init__(parent)

        # Create sizer and inner search control
        # Use proportion=0 to prevent Panel from stretching beyond SearchCtrl size
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        self.__search_ctrl = _SearchCtrlInner(
            self, self, *args, style=style, **kwargs
        )
        sizer.Add(self.__search_ctrl, 0, wx.EXPAND)
        self.SetSizer(sizer)
        # Fit Panel tightly to SearchCtrl for correct popup positioning
        self.Fit()

    # Delegate methods to inner search control
    def GetMainWindow(self):
        return self.__search_ctrl.GetMainWindow()

    def get_text_ctrl(self):
        return self.__search_ctrl.get_text_ctrl()

    def GetValue(self):
        return self.__search_ctrl.GetValue()

    def SetValue(self, value):
        return self.__search_ctrl.SetValue(value)

    def SetFocus(self):
        return self.__search_ctrl.SetFocus()

    def Enable(self, enable=True):
        super().Enable(enable)
        return self.__search_ctrl.Enable(enable)

    def IsEnabled(self):
        return self.__search_ctrl.IsEnabled()

    def SetMinSize(self, size):
        self.__search_ctrl.SetMinSize(size)
        super().SetMinSize(size)

    def GetMenu(self):
        return self.__search_ctrl.GetMenu()

    def show_options_menu(self):
        """Show the search options menu (Alt+Down), placed by the inner
        control's _on_search_button(). Not named PopupMenu: that call
        there is wx's, on this panel."""
        self.__search_ctrl._on_search_button(None)
