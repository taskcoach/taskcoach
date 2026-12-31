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
from taskcoachlib import gui
from taskcoachlib.config import settings


class PrinterTest(test.TestCase):
    def setUp(self):
        super().setUp()
        self.margins = dict(top=1, left=2, bottom=3, right=4)
        self.printer_settings = gui.printer.PrinterSettings()
        self.page_setup_data = wx.PageSetupDialogData()

    def tearDown(self):
        super().tearDown()
        self.reset_printer_settings()

    def reset_printer_settings(self):
        gui.printer.PrinterSettings.delete_instance()

    def test_initial_settings(self):
        printer_settings = self.printer_settings
        self.assertEqual(wx.Point(0, 0), printer_settings.GetMarginTopLeft())
        self.assertEqual(0, printer_settings.GetPaperId())
        self.assertEqual(wx.PORTRAIT, printer_settings.GetOrientation())

    def test_set_margin(self):
        self.page_setup_data.SetMarginTopLeft(wx.Point(10, 1))
        self.printer_settings.update_page_setup_data(self.page_setup_data)
        self.assertEqual(
            wx.Point(10, 1), self.printer_settings.GetMarginTopLeft()
        )

    def test_default_margins_from_settings(self):
        for margin in self.margins:
            self.assertEqual(0, settings.get("printer", "margin_" + margin))

    def test_set_paper_id(self):
        self.page_setup_data.SetPaperId(1)
        self.printer_settings.update_page_setup_data(self.page_setup_data)
        self.assertEqual(1, self.printer_settings.GetPaperId())

    def test_default_paper_id_from_settings(self):
        self.assertEqual(0, settings.get("printer", "paper_id"))

    def test_set_orientation(self):
        self.page_setup_data.GetPrintData().SetOrientation(wx.LANDSCAPE)
        self.printer_settings.update_page_setup_data(self.page_setup_data)
        self.assertEqual(wx.LANDSCAPE, self.printer_settings.GetOrientation())

    def test_default_orientation_from_settings(self):
        self.assertEqual(wx.PORTRAIT, settings.get("printer", "orientation"))

    def test_update_margins_in_page_setup_data_updates_settings(self):
        self.page_setup_data.SetMarginTopLeft(
            wx.Point(self.margins["left"], self.margins["top"])
        )
        self.page_setup_data.SetMarginBottomRight(
            wx.Point(self.margins["right"], self.margins["bottom"])
        )
        self.printer_settings.update_page_setup_data(self.page_setup_data)
        for margin in self.margins:
            self.assertEqual(
                self.margins[margin],
                settings.get("printer", "margin_" + margin),
            )

    def test_update_paper_id_in_page_setup_data_updates_settings(self):
        self.page_setup_data.SetPaperId(1)
        self.printer_settings.update_page_setup_data(self.page_setup_data)
        self.assertEqual(1, settings.get("printer", "paper_id"))

    def test_update_orientation_in_page_setup_data_updates_settings(self):
        self.page_setup_data.GetPrintData().SetOrientation(wx.LANDSCAPE)
        self.printer_settings.update_page_setup_data(self.page_setup_data)
        self.assertEqual(wx.LANDSCAPE, settings.get("printer", "orientation"))

    def test_margins_in_page_setup_data_are_updated_from_settings(self):
        self.reset_printer_settings()
        for margin in self.margins:
            settings.set("printer", "margin_" + margin, self.margins[margin])
        printer_settings = gui.printer.PrinterSettings()
        self.assertEqual(wx.Point(2, 1), printer_settings.GetMarginTopLeft())
        self.assertEqual(
            wx.Point(4, 3), printer_settings.GetMarginBottomRight()
        )

    def test_paper_id_in_page_setup_data_is_updated_from_settings(self):
        self.reset_printer_settings()
        settings.set("printer", "paper_id", 1)
        printer_settings = gui.printer.PrinterSettings()
        self.assertEqual(1, printer_settings.GetPaperId())

    def test_orientation_in_page_setup_data_is_updated_from_settings(self):
        self.reset_printer_settings()
        settings.set("printer", "orientation", wx.LANDSCAPE)
        printer_settings = gui.printer.PrinterSettings()
        self.assertEqual(wx.LANDSCAPE, printer_settings.GetOrientation())


class HTMLPrintoutTest(test.TestCase):
    def test_create(self):
        gui.printer.HTMLPrintout("<html></html>")
