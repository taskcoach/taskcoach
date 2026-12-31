"""
Task Coach - Your friendly task manager
Copyright (C) 2011-2012 Task Coach developers <developers@taskcoach.org>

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

from taskcoachlib.tools import wxhelper
import wx
import wx.lib.colourselect as csel
from wx.lib import sized_controls
from taskcoachlib.i18n import _
from taskcoachlib.config import settings
from taskcoachlib.thirdparty.wxScheduler import (
    wxSCHEDULER_DAILY,
    wxSCHEDULER_WEEKLY,
    wxSCHEDULER_MONTHLY,
    wxSCHEDULER_HORIZONTAL,
    wxSCHEDULER_VERTICAL,
)


class CalendarConfigDialog(sized_controls.SizedDialog):
    VIEWTYPES = [wxSCHEDULER_DAILY, wxSCHEDULER_WEEKLY, wxSCHEDULER_MONTHLY]
    VIEWORIENTATIONS = [wxSCHEDULER_HORIZONTAL, wxSCHEDULER_VERTICAL]
    VIEWFILTERS = [
        (False, False, False),
        (False, True, False),
        (True, False, False),
        (True, True, False),
        (True, True, True),
    ]

    def __init__(self, settings_section, *args, **kwargs):
        self._options = settings.section(settings_section)
        kwargs.setdefault("style", wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        super().__init__(*args, **kwargs)
        pane = self.GetContentsPane()
        pane.SetSizerType("form")
        self.create_interior(pane)
        button_sizer = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
        self.SetButtonSizer(button_sizer)
        self.Fit()
        self.SetMinSize(self.GetSize())
        wxhelper.get_dialog_button(button_sizer, wx.ID_OK).Bind(
            wx.EVT_BUTTON, self.ok
        )

    def create_interior(self, pane):
        self.create_period_entry(pane)
        self.create_orientation_entry(pane)
        self.create_display_entry(pane)
        self.create_line_entry(pane)
        self.create_color_entry(pane)

    def create_period_entry(self, pane):
        label = wx.StaticText(
            pane, label=_("Kind of period displayed and its count")
        )
        label.SetSizerProps(valign="center")
        panel = sized_controls.SizedPanel(pane)
        panel.SetSizerType("horizontal")
        self._span_count = wx.SpinCtrl(panel, value="1", min=1)
        self._span_count.SetSizerProps(valign="center")
        periods = (_("Day(s)"), _("Week(s)"), _("Month"))
        self._span_type = wx.Choice(panel, choices=periods)
        self._span_type.SetSizerProps(valign="center")
        self._span_count.SetValue(self._options.periodcount)
        selection = self.VIEWTYPES.index(self._options.viewtype)
        self._span_type.SetSelection(selection)
        panel.SetSizerProps(valign="center")
        panel.Fit()
        self._span_type.Bind(wx.EVT_CHOICE, self.on_change_view_type)

    def create_orientation_entry(self, pane):
        label = wx.StaticText(pane, label=_("Calendar orientation"))
        label.SetSizerProps(valign="center")
        orientations = (_("Horizontal"), _("Vertical"))
        self._orientation = wx.Choice(pane, choices=orientations)
        self._orientation.SetSizerProps(valign="center")
        selection = self.VIEWORIENTATIONS.index(self._options.vieworientation)
        self._orientation.SetSelection(selection)

    def create_display_entry(self, pane):
        label = wx.StaticText(pane, label=_("Which tasks to display"))
        label.SetSizerProps(valign="center")
        choices = (
            _("Tasks with a planned start date and a due date"),
            _("Tasks with a planned start date"),
            _("Tasks with a due date"),
            _("All tasks, except unplanned tasks"),
            _("All tasks"),
        )
        self._display = wx.Choice(pane, choices=choices)
        self._display.SetSizerProps(valign="center")
        options = self._options
        selection = self.VIEWFILTERS.index(
            (options.shownostart, options.shownodue, options.showunplanned)
        )
        self._display.SetSelection(selection)

    def create_line_entry(self, pane):
        label = wx.StaticText(
            pane, label=_("Draw a line showing the current time")
        )
        label.SetSizerProps(valign="center")
        self._shownow = wx.CheckBox(pane)
        self._shownow.SetSizerProps(valign="center")
        self._shownow.SetValue(self._options.shownow)

    def create_color_entry(self, pane):
        label = wx.StaticText(
            pane, label=_("Color used to highlight the current day")
        )
        label.SetSizerProps(valign="center")
        hcolor = self._options.highlightcolor
        if not hcolor:
            # The highlight color is too dark
            color = wx.SystemSettings.GetColour(wx.SYS_COLOUR_HIGHLIGHT)
            color = wx.Colour(
                int((color.Red() + 255) / 2),
                int((color.Green() + 255) / 2),
                int((color.Blue() + 255) / 2),
            )
        else:
            color = wx.Colour(*tuple(map(int, hcolor.split(","))))
        self._highlight = csel.ColourSelect(pane, size=(44, 24))
        label.SetSizerProps(valign="center")
        self._highlight.SetColour(color)

    def on_change_view_type(self, event):
        if (
            self.VIEWTYPES[self._span_type.GetSelection()]
            == wxSCHEDULER_MONTHLY
        ):
            self._span_count.SetValue(1)
            self._span_count.Enable(False)
        else:
            self._span_count.Enable(True)

    def ok(self, event=None):
        options = self._options
        options.periodcount = self._span_count.GetValue()
        options.viewtype = self.VIEWTYPES[self._span_type.GetSelection()]
        options.vieworientation = self.VIEWORIENTATIONS[
            self._orientation.GetSelection()
        ]
        (
            options.shownostart,
            options.shownodue,
            options.showunplanned,
        ) = self.VIEWFILTERS[self._display.GetSelection()]
        options.shownow = self._shownow.GetValue()
        color = self._highlight.GetColour()
        options.highlightcolor = "%d,%d,%d" % (
            color.Red(),
            color.Green(),
            color.Blue(),
        )
        self.EndModal(wx.ID_OK)
