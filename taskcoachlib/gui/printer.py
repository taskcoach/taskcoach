"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2008 Rob McMullen <rob.mcmullen@gmail.com>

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

from taskcoachlib import persistence, patterns
from taskcoachlib.config import settings
from taskcoachlib.i18n import _
import wx


class PrinterSettings(metaclass=patterns.Singleton):
    edges = ("top", "left", "bottom", "right")

    def __init__(self):
        self.print_data = wx.PrintData()
        self.page_setup_data = wx.PageSetupDialogData(self.print_data)
        self.__initialize_from_settings()

    def update_page_setup_data(self, data):
        self.page_setup_data = wx.PageSetupDialogData(data)
        self.__update_print_data(data.GetPrintData())
        self.__save_to_settings()

    def __update_print_data(self, print_data):
        self.print_data = wx.PrintData(print_data)
        self.page_setup_data.SetPrintData(self.print_data)

    def __getattr__(self, attr):
        try:
            return getattr(self.page_setup_data, attr)
        except AttributeError:
            return getattr(self.print_data, attr)

    def __initialize_from_settings(self):
        """Load the printer settings from the user settings."""
        margin = dict()
        for edge in self.edges:
            margin[edge] = self.__get_setting("margin_" + edge)
        top_left = wx.Point(margin["left"], margin["top"])
        bottom_right = wx.Point(margin["right"], margin["bottom"])
        self.SetMarginTopLeft(top_left)
        self.SetMarginBottomRight(bottom_right)
        self.SetPaperId(self.__get_setting("paper_id"))
        self.SetOrientation(self.__get_setting("orientation"))

    def __save_to_settings(self):
        """Save the printer settings to the user settings."""
        margin = dict()
        margin["left"], margin["top"] = self.GetMarginTopLeft()
        margin["right"], margin["bottom"] = self.GetMarginBottomRight()
        for edge in self.edges:
            self.__set_setting("margin_" + edge, margin[edge])
        self.__set_setting("paper_id", self.GetPaperId())
        self.__set_setting("orientation", self.GetOrientation())

    @staticmethod
    def __get_setting(option):
        return settings.get("printer", option)

    @staticmethod
    def __set_setting(option, value):
        settings.set("printer", option, int(value))


class HTMLPrintout(wx.html.HtmlPrintout):
    def __init__(self, html_text):
        super().__init__()
        self.SetHtmlText(html_text)
        self.SetFooter(_("Page") + " @PAGENUM@/@PAGESCNT@", wx.html.PAGE_ALL)
        # Font sizes for HTML logical font sizes -2 to +4 (7 values
        # required)
        # These are typical default sizes used by wxHtmlWindow
        default_font_sizes = [7, 8, 10, 12, 16, 22, 30]
        self.SetFonts("Arial", "Courier", default_font_sizes)
        printer_settings = PrinterSettings()
        left, top = printer_settings.page_setup_data.GetMarginTopLeft()
        right, bottom = printer_settings.page_setup_data.GetMarginBottomRight()
        self.SetMargins(top, bottom, left, right)


class DCPrintout(wx.Printout):
    def __init__(self, widget):
        self.widget = widget
        super().__init__()

    def OnPrintPage(self, page):
        self.widget.Draw(self.GetDC())

    def GetPageInfo(self):
        return (1, 1, 1, 1)


def printout(viewer, print_selection_only=False, two_printouts=False):
    """The printout of the view; a calendar's takes the page
    settings."""
    widget = viewer.get_widget()
    if hasattr(widget, "get_printout"):
        _printout = widget.get_printout
    elif hasattr(widget, "Draw"):

        def _printout(printer_settings):
            return DCPrintout(widget)

    else:
        html_text = persistence.viewer2html(
            viewer, selection_only=print_selection_only
        )[0]

        def _printout(printer_settings):
            return HTMLPrintout(html_text)

    result = _printout(PrinterSettings())
    if two_printouts:
        result = (result, _printout(PrinterSettings()))
    return result
