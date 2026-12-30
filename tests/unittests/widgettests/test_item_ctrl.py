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

from unittest import mock

import wx
import test
from taskcoachlib import widgets


class CtrlWithColumnsTestCase(test.WxTestCase):
    def setUp(self):
        super().setUp()
        self.column1 = widgets.Column("Column 1", "eventType1")
        self.column2 = widgets.Column("Column 2", "eventType2")
        self.control = self.create_control()

    def create_control(self):
        raise NotImplementedError


class CtrlWithHideableColumnsUnderTest(
    widgets.itemctrl._CtrlWithHideableColumnsMixin,
    wx.ListCtrl,
):
    pass


class CtrlWithHideableColumnsTestsMixin:
    def test_column_is_visible_by_default(self):
        self.assertTrue(self.control.is_column_visible(self.column1))

    def test_hide_column(self):
        self.control.show_column(self.column1, show=False)
        self.assertFalse(self.control.is_column_visible(self.column1))

    def test_show_column(self):
        self.control.show_column(self.column1, show=False)
        self.control.show_column(self.column1, show=True)
        self.assertTrue(self.control.is_column_visible(self.column1))


class CtrlWithHideableColumnsTest(
    CtrlWithColumnsTestCase, CtrlWithHideableColumnsTestsMixin
):
    def create_control(self):
        return CtrlWithHideableColumnsUnderTest(
            self.frame,
            style=wx.LC_REPORT,
            columns=[self.column1, self.column2],
        )


class CtrlWithSortableColumnsUnderTest(
    widgets.itemctrl._CtrlWithSortableColumnsMixin,
    wx.ListCtrl,
):
    pass


class CtrlWithSortableColumnsTestsMixin:
    def assert_current_sort_column(self, expected_sort_column):
        current_sort_column = self.control._current_sort_column()
        self.assertEqual(expected_sort_column, current_sort_column)

    def test_default_sort_column(self):
        self.assert_current_sort_column(self.column1)

    def test_show_sort_column(self):
        self.control.show_sort_column(self.column2)
        self.assert_current_sort_column(self.column2)


class CtrlWithSortableColumnsTest(
    CtrlWithColumnsTestCase, CtrlWithSortableColumnsTestsMixin
):
    def create_control(self):
        return CtrlWithSortableColumnsUnderTest(
            self.frame,
            style=wx.LC_REPORT,
            columns=[self.column1, self.column2],
        )


class CtrlWithColumnsUnderTest(
    widgets.itemctrl.CtrlWithColumnsMixin, wx.ListCtrl
):
    pass


class CtrlWithColumnsTest(
    CtrlWithColumnsTestCase,
    CtrlWithHideableColumnsTestsMixin,
    CtrlWithSortableColumnsTestsMixin,
):
    def create_control(self):
        # NOTE: the resizeable_column is the column that is not hidden
        return CtrlWithColumnsUnderTest(
            self.frame,
            style=wx.LC_REPORT,
            columns=[self.column1, self.column2],
            resizeable_column=1,
            column_popup_menu=None,
        )


class DummyEvent:
    def __init__(self, event_object, column=0):
        self.event_object = event_object
        self.column = column

    def Skip(self, *args):
        pass

    def GetColumn(self):
        return self.column

    def GetEventObject(self):
        return self.event_object

    def GetPosition(self):
        return 0, 0


class ColumnPopupMenuTestsMixin:
    def test_column_header_popup_menu(self):
        # Not shown: a popup menu waits for the user
        with mock.patch.object(self.control, "PopupMenu") as popup:
            self.control.on_column_popup_menu(DummyEvent(self.control, 1))
        popup.assert_called_once_with(self.menu)
        # For its commands, which cannot tell the column otherwise
        self.assertEqual(1, self.menu.column_index)


class ListCtrlWithColumnPopupMenuTest(
    ColumnPopupMenuTestsMixin, CtrlWithColumnsTestCase
):
    def create_control(self):
        self.menu = wx.Menu()
        return CtrlWithColumnsUnderTest(
            self.frame,
            style=wx.LC_REPORT,
            columns=[self.column1, self.column2],
            resizeable_column=1,
            column_popup_menu=self.menu,
        )


class HyperListTreeCtrlWithColumnPopupMenuTest(
    ColumnPopupMenuTestsMixin, CtrlWithColumnsTestCase
):
    def create_control(self):
        self.menu = wx.Menu()
        return widgets.TreeListCtrl(
            self.frame,
            [self.column1, self.column2],
            None,
            None,
            None,
            None,
            column_popup_menu=self.menu,
        )
