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

import wx
import test
from taskcoachlib import gui, persistence
from taskcoachlib.domain import note, base
from taskcoachlib.tools import wxhelper
from unittests import dummy


class EditorUnderTest(gui.dialog.editor.NoteEditor):
    def __init__(self, *args, **kwargs):
        kwargs["call_after"] = lambda f, *args, **kwargs: f(*args, **kwargs)
        super().__init__(*args, **kwargs)
        self.editor_closed = False

    def on_close_editor(self, event):
        self.editor_closed = True
        super().on_close_editor(event)


class EditorTestCase(test.WxTestCase):
    def setUp(self):
        super().setUp()
        self.task_file = persistence.TaskFile()
        self.items = base.filter.SearchFilter(self.task_file.notes())
        self.item = note.Note(subject="item")
        self.items.append(self.item)
        self.editor = EditorUnderTest(
            self.frame, [self.item], self.items, self.task_file
        )
        self.appearance = self.editor._interior.get_page("appearance")

    def tearDown(self):
        super().tearDown()
        self.task_file.close()
        self.task_file.stop()

    def test_the_editor_is_laid_out_before_it_shows(self):
        # Its first frame shows the tabs and fields, not a gray window
        # waiting for the notebook's queued layouts
        def geometry():
            return [
                (window.GetPosition(), window.GetSize(), window.IsShown())
                for window in wxhelper.descendants(self.editor._interior)
            ]

        before = geometry()
        test.settle()
        self.assertEqual(before, geometry())

    def test_close_editor_when_item_is_deleted(self):
        self.items.remove(self.item)
        self.assertTrue(self.editor.editor_closed)

    def test_dont_close_editor_when_item_is_filtered(self):
        self.items.set_search_filter("abc")
        self.assertFalse(self.editor.editor_closed)

    def test_very_long_subject(self):
        long_subject = "Subject" * 1000
        self.item.set_subject(long_subject)
        self.assertEqual(
            long_subject, self.editor._interior[0]._subject_entry.GetValue()
        )

    def test_that_picking_a_foreground_color_changes_the_item_foreground_color(
        self,
    ):
        self.appearance._foreground_color_entry.SetValue(wx.RED)
        self.appearance._foreground_color_sync.on_attribute_edited(
            dummy.Event()
        )
        self.assertEqual(wx.RED, self.item.foreground_color())

    def test_changing_item_foreground_color_affects_foreground_color_button(
        self,
    ):
        self.item.set_foreground_color(wx.RED)
        self.assertEqual(
            wx.RED, self.appearance._foreground_color_entry.GetValue()
        )

    def test_that_picking_a_background_color_changes_the_item_background_color(
        self,
    ):
        self.appearance._background_color_entry.SetValue(wx.RED)
        self.appearance._background_color_sync.on_attribute_edited(
            dummy.Event()
        )
        self.assertEqual(wx.RED, self.item.background_color())

    def test_changing_item_background_color_affects_background_color_button(
        self,
    ):
        self.item.set_background_color(wx.RED)
        self.assertEqual(
            wx.RED, self.appearance._background_color_entry.GetValue()
        )

    def test_that_picking_a_font_changes_the_item_font(self):
        font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
        font.SetPointSize(font.GetPointSize() + 1)
        self.appearance._font_entry.SetValue(font)
        self.appearance._font_sync.on_attribute_edited(dummy.Event())
        self.assertEqual(font, self.item.font())

    def test_that_changing_the_item_font_affects_the_font_button(self):
        font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
        font.SetPointSize(font.GetPointSize() + 1)
        self.item.set_font(font)
        self.assertEqual(font, self.appearance._font_entry.GetValue())

    def test_that_picking_a_colored_font_changes_the_item_color(self):
        self.appearance._font_entry.set_color(wx.RED)
        self.appearance._font_color_sync.on_attribute_edited(dummy.Event())
        self.assertEqual(wx.RED, self.item.foreground_color())

    def test_that_changing_the_item_color_affects_the_font_button(self):
        self.item.set_foreground_color(wx.RED)
        self.assertEqual(wx.RED, self.appearance._font_entry.get_color())

    def test_that_picking_a_colored_font_changes_the_color_button(self):
        self.appearance._font_entry.set_color(wx.RED)
        self.appearance._font_color_sync.on_attribute_edited(dummy.Event())
        self.assertEqual(
            wx.RED, self.appearance._foreground_color_entry.GetValue()
        )

    def test_that_picking_a_color_changes_the_font_button_color(self):
        self.appearance._foreground_color_entry.SetValue(wx.RED)
        self.appearance._foreground_color_sync.on_attribute_edited(
            dummy.Event()
        )
        self.assertEqual(wx.RED, self.appearance._font_entry.get_color())

    def test_that_picking_an_icon_changes_the_item_icon(self):
        self.appearance._icon_entry.SetValue("nuvola_apps_clanbomber")
        self.appearance._icon_sync.on_attribute_edited(dummy.Event())
        self.assertEqual("nuvola_apps_clanbomber", self.item.icon_id())

    def test_that_changing_the_item_icon_affects_the_icon_entry(self):
        self.item.set_icon_id("nuvola_apps_clanbomber")
        self.assertEqual(
            "nuvola_apps_clanbomber", self.appearance._icon_entry.GetValue()
        )

    def test_preview_button_shares_the_description_labels_cell(self):
        page = self.editor._interior[0]
        cell = page._preview_button.GetParent().GetChildren()
        labels = [child for child in cell if isinstance(child, wx.StaticText)]
        self.assertEqual(
            ["Description"], [label.GetLabel() for label in labels]
        )
        sizer = page._sizer
        self.assertEqual(
            sizer.GetItemPosition(page._description_entry).GetRow(),
            sizer.GetItemPosition(page._preview_button.GetParent()).GetRow(),
        )

    def test_tab_reaches_the_description_before_its_preview_button(self):
        page = self.editor._interior[0]
        order = list(page.GetChildren())
        positions = [
            order.index(window)
            for window in (
                page._subject_entry,
                page._description_entry,
                page._preview_button.GetParent(),
            )
        ]
        self.assertEqual(sorted(positions), positions)

    def test_preview_button_toggles_the_description_preview(self):
        page = self.editor._interior[0]
        page.on_preview_toggle(dummy.Event())
        self.assertTrue(page._description_entry.is_preview())
        page.on_preview_toggle(dummy.Event())
        self.assertFalse(page._description_entry.is_preview())

    def test_markdown_icon_comes_in_the_toolbar_sizes(self):
        from taskcoachlib.gui.icons.icon_library import icon_catalog

        for size in (16, 22, 32):
            bitmap = icon_catalog.get_bitmap(
                "taskcoach_actions_markdown_icon", size
            )
            self.assertTrue(bitmap.IsOk())
            self.assertEqual((size, size), tuple(bitmap.GetSize()))

    def test_preview_button_is_never_pressed(self):
        # Its icon and label change; a pressed look read as locked in
        # editing while the preview showed
        page = self.editor._interior[0]
        self.assertNotIsInstance(page._preview_button, wx.ToggleButton)

    def test_preview_button_names_what_a_click_does(self):
        page = self.editor._interior[0]
        self.assertEqual("Preview", page._preview_button.GetLabel())
        page.on_preview_toggle(dummy.Event())
        self.assertEqual("Edit", page._preview_button.GetLabel())
        page.on_preview_toggle(dummy.Event())
        self.assertEqual("Preview", page._preview_button.GetLabel())

    def test_preview_toggle_is_remembered_on_the_item(self):
        page = self.editor._interior[0]
        page.on_preview_toggle(dummy.Event())
        self.assertTrue(self.item.is_preview_shown())

    def test_editor_opens_in_preview_when_the_item_shows_it(self):
        self.item.show_preview()
        editor = EditorUnderTest(
            self.frame, [self.item], self.items, self.task_file
        )
        page = editor._interior[0]
        self.assertTrue(page._description_entry.is_preview())
        self.assertEqual("Edit", page._preview_button.GetLabel())

    def test_f2_in_the_description_keeps_the_button_in_step(self):
        page = self.editor._interior[0]
        event = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        event.SetKeyCode(wx.WXK_F2)
        event.SetEventObject(page._description_entry._text_ctrl)
        page._description_entry._text_ctrl.GetEventHandler().ProcessEvent(
            event
        )
        wx.Yield()
        self.assertTrue(page._description_entry.is_preview())
        self.assertEqual("Edit", page._preview_button.GetLabel())
        self.assertTrue(self.item.is_preview_shown())

    def press_f2_on(self, window):
        event = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        event.SetKeyCode(wx.WXK_F2)
        event.SetEventObject(window)
        window.GetEventHandler().ProcessEvent(event)

    def test_f2_on_the_preview_button_swaps_the_box(self):
        page = self.editor._interior[0]
        self.press_f2_on(page._preview_button)
        self.assertTrue(page._description_entry.is_preview())
        self.assertEqual("Edit", page._preview_button.GetLabel())
        self.assertTrue(self.item.is_preview_shown())
        self.press_f2_on(page._preview_button)
        self.assertFalse(page._description_entry.is_preview())
        self.assertEqual("Preview", page._preview_button.GetLabel())

    def test_f2_in_the_preview_goes_back_to_editing(self):
        page = self.editor._interior[0]
        page.on_preview_toggle(dummy.Event())
        event = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        event.SetKeyCode(wx.WXK_F2)
        event.SetEventObject(page._description_entry._preview_ctrl)
        page._description_entry._preview_ctrl.GetEventHandler().ProcessEvent(
            event
        )
        wx.Yield()
        self.assertFalse(page._description_entry.is_preview())
        self.assertEqual("Preview", page._preview_button.GetLabel())
        self.assertFalse(self.item.is_preview_shown())
