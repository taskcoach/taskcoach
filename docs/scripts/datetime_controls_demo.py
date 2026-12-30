#!/usr/bin/env python
"""
Demo app for maskedtimectrl controls.
Shows different dropdown list scenarios: with choices, without choices,
and calendar popup. Also demonstrates DateTimeComboCtrl for flexible
table layouts.
"""

import sys
import os
import datetime

# Add taskcoachlib to path (go up two levels from docs/scripts/)
sys.path.insert(
    0,
    os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ),
)

# Import wx first and create App before importing controls
import wx
import wx.adv

app = wx.App()

from taskcoachlib.widgets.maskedtimectrl import (
    DurationCtrl,
    DurationCtrlVerbose,
    TimeCtrl,
    TimeWithSecondsCtrl,
    create_date_ctrl,
    DateTimeComboCtrl,
    DateCtrl,
)


class DemoFrame(wx.Frame):
    def __init__(self):
        display_h = wx.Display().GetClientArea().height
        super().__init__(
            None,
            title="DateTime Controls Demo",
            size=(900, int(display_h * 0.90)),
        )

        scrolled = wx.ScrolledWindow(self)
        scrolled.SetScrollRate(0, 10)

        panel = scrolled
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Title
        title = wx.StaticText(
            panel, label="maskedtimectrl Demo - Dropdown List Sources"
        )
        title.SetFont(title.GetFont().Bold().Scaled(1.5))
        main_sizer.Add(title, 0, wx.ALL | wx.EXPAND, 15)

        # =============================================================
        # Section 1: Individual Controls
        # =============================================================
        sec1_title = wx.StaticText(panel, label="1. Individual Controls")
        sec1_title.SetFont(sec1_title.GetFont().Bold().Scaled(1.3))
        main_sizer.Add(sec1_title, 0, wx.ALL | wx.EXPAND, 10)

        # Grid for controls
        grid = wx.FlexGridSizer(cols=3, hgap=15, vgap=10)
        grid.AddGrowableCol(2)

        # 1.1 DurationCtrl with NO choices (no dropdowns)
        grid.Add(
            wx.StaticText(panel, label="1.1 DurationCtrl:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        self.ctrl1 = DurationCtrl(panel, days=1, hours=2, minutes=30)
        grid.Add(self.ctrl1, 0, wx.ALIGN_CENTER_VERTICAL)
        lbl1 = wx.StaticText(panel, label="None = NO dropdowns")
        lbl1.SetForegroundColour(wx.RED)
        grid.Add(lbl1, 0, wx.ALIGN_CENTER_VERTICAL)

        # 1.2 DurationCtrl WITH choices (has dropdowns)
        grid.Add(
            wx.StaticText(panel, label="1.2 DurationCtrl:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        self.ctrl2 = DurationCtrl(
            panel,
            days=7,
            hours=8,
            minutes=0,
            day_choices=[1, 7, 14, 21, 28],
            hour_choices=[8, 9, 10, 17, 18],
            minute_choices=[0, 30],
        )
        grid.Add(self.ctrl2, 0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(
            wx.StaticText(
                panel,
                label="WITH choices: [1,7,14,21,28], [8,9,10,17,18], [0,30]",
            ),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )

        # 1.3 TimeCtrl with NO choices
        grid.Add(
            wx.StaticText(panel, label="1.3 TimeCtrl:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        self.ctrl3 = TimeCtrl(panel, hours=14, minutes=30)
        grid.Add(self.ctrl3, 0, wx.ALIGN_CENTER_VERTICAL)
        lbl3 = wx.StaticText(panel, label="None = NO dropdowns")
        lbl3.SetForegroundColour(wx.RED)
        grid.Add(lbl3, 0, wx.ALIGN_CENTER_VERTICAL)

        # 1.4 TimeCtrl WITH choices
        grid.Add(
            wx.StaticText(panel, label="1.4 TimeCtrl:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        self.ctrl4 = TimeCtrl(
            panel,
            hours=9,
            minutes=0,
            hour_choices=[9, 10, 11, 13, 14, 15, 16],
            minute_choices=[0, 15, 30, 45],
        )
        grid.Add(self.ctrl4, 0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(
            wx.StaticText(
                panel,
                label="WITH choices: [9,10,11,13,14,15,16], [0,15,30,45]",
            ),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )

        # 1.5 TimeWithSecondsCtrl with NO choices
        grid.Add(
            wx.StaticText(panel, label="1.5 TimeWithSecondsCtrl:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        self.ctrl5 = TimeWithSecondsCtrl(
            panel, hours=10, minutes=45, seconds=30
        )
        grid.Add(self.ctrl5, 0, wx.ALIGN_CENTER_VERTICAL)
        lbl5 = wx.StaticText(panel, label="None = NO dropdowns")
        lbl5.SetForegroundColour(wx.RED)
        grid.Add(lbl5, 0, wx.ALIGN_CENTER_VERTICAL)

        # 1.6 TimeWithSecondsCtrl with MIXED (some with choices, some
        # without)
        grid.Add(
            wx.StaticText(panel, label="1.6 TimeWithSecondsCtrl:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        self.ctrl6 = TimeWithSecondsCtrl(
            panel,
            hours=0,
            minutes=5,
            seconds=0,
            hour_choices=[0, 1, 2],
            minute_choices=None,  # No dropdown for minutes
            second_choices=[0, 15, 30, 45],
        )
        grid.Add(self.ctrl6, 0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(
            wx.StaticText(
                panel,
                label="MIXED: hours=[0,1,2], mins=None, secs=[0,15,30,45]",
            ),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )

        # 1.7 DurationCtrlVerbose with choices
        grid.Add(
            wx.StaticText(panel, label="1.7 DurationCtrlVerbose:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        self.ctrl7 = DurationCtrlVerbose(
            panel,
            days=3,
            hours=5,
            minutes=45,
            day_choices=[0, 1, 2, 3, 5, 7, 14, 30],
            hour_choices=list(range(24)),
            minute_choices=[0, 15, 30, 45],
        )
        grid.Add(self.ctrl7, 0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(
            wx.StaticText(
                panel, label="WITH choices: [0-30], [0-23], [0,15,30,45]"
            ),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )

        # 1.8 Raw DateCtrl (no popup, no ComboCtrl wrapper)
        grid.Add(
            wx.StaticText(panel, label="1.8 DateCtrl:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        self.ctrl8 = DateCtrl(
            panel, combo_ctrl=None, year=2026, month=2, day=4
        )
        grid.Add(self.ctrl8, 0, wx.ALIGN_CENTER_VERTICAL)
        lbl_8 = wx.StaticText(
            panel, label="(editable, raw - no popup, no themed frame)"
        )
        lbl_8.SetForegroundColour(wx.Colour(128, 128, 128))
        grid.Add(lbl_8, 0, wx.ALIGN_CENTER_VERTICAL)

        # 1.9 Native wx.adv.DatePickerCtrl (GTK on Linux, Win32 DTP on
        # Windows)
        grid.Add(
            wx.StaticText(panel, label="1.9 DatePickerCtrl:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        self.ctrl9 = wx.adv.DatePickerCtrl(panel, style=wx.adv.DP_DROPDOWN)
        grid.Add(self.ctrl9, 0, wx.ALIGN_CENTER_VERTICAL)
        lbl_9 = wx.StaticText(
            panel, label="(native wx.adv.DatePickerCtrl - for testing Windows)"
        )
        lbl_9.SetForegroundColour(wx.Colour(0, 0, 180))
        grid.Add(lbl_9, 0, wx.ALIGN_CENTER_VERTICAL)

        main_sizer.Add(grid, 0, wx.ALL | wx.EXPAND, 20)

        # Separator
        main_sizer.Add(
            wx.StaticLine(panel), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 20
        )

        # ==============================================================
        # Section 2: ComboCtrl-Based Date Controls
        # ==============================================================
        dc2_title = wx.StaticText(
            panel, label="2. ComboCtrl-Based Date Controls"
        )
        dc2_title.SetFont(dc2_title.GetFont().Bold().Scaled(1.3))
        main_sizer.Add(dc2_title, 0, wx.ALL | wx.EXPAND, 10)

        dc2_grid = wx.FlexGridSizer(cols=3, hgap=15, vgap=10)
        dc2_grid.AddGrowableCol(2)

        # 2.0 Standard ComboBox baseline reference
        dc2_grid.Add(
            wx.StaticText(panel, label="2.0 Baseline:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        self.dc2_baseline = wx.ComboBox(
            panel,
            value="Standard ComboBox (reference)",
            choices=["Standard ComboBox (reference)", "Option 2", "Option 3"],
            style=wx.CB_DROPDOWN,
        )
        dc2_grid.Add(
            self.dc2_baseline, 0, wx.ALIGN_CENTER_VERTICAL | wx.EXPAND
        )
        lbl_baseline = wx.StaticText(panel, label="(standard height baseline)")
        lbl_baseline.SetForegroundColour(wx.Colour(128, 128, 128))
        dc2_grid.Add(lbl_baseline, 0, wx.ALIGN_CENTER_VERTICAL)

        # 2.1 create_date_ctrl() standalone (no checkbox, no time)
        self.dc2_embed_date = create_date_ctrl(
            panel, year=2026, month=1, day=31
        )
        dc2_grid.Add(
            wx.StaticText(panel, label="2.1 create_date_ctrl():"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc2_grid.Add(self.dc2_embed_date, 0, wx.ALIGN_CENTER_VERTICAL)
        lbl_31 = wx.StaticText(
            panel, label="(standalone date control, no checkbox/time)"
        )
        lbl_31.SetForegroundColour(wx.Colour(0, 128, 0))
        dc2_grid.Add(lbl_31, 0, wx.ALIGN_CENTER_VERTICAL)

        # 2.2 create_date_ctrl() standalone read-only
        self.dc2_embed_date_ro = create_date_ctrl(
            panel, year=2026, month=1, day=19
        )
        self.dc2_embed_date_ro.SetReadOnly(True)
        dc2_grid.Add(
            wx.StaticText(panel, label="2.2 create_date_ctrl():"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc2_grid.Add(self.dc2_embed_date_ro, 0, wx.ALIGN_CENTER_VERTICAL)
        lbl_32 = wx.StaticText(
            panel, label="(standalone date control, read-only)"
        )
        lbl_32.SetForegroundColour(wx.Colour(128, 128, 128))
        dc2_grid.Add(lbl_32, 0, wx.ALIGN_CENTER_VERTICAL)

        # 2.7 create_date_ctrl() with explicit ISO format (YMD-)
        self.dc2_iso = create_date_ctrl(
            panel, year=2026, month=2, day=14, date_format="YMD-"
        )
        dc2_grid.Add(
            wx.StaticText(panel, label="2.7 create_date_ctrl():"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc2_grid.Add(self.dc2_iso, 0, wx.ALIGN_CENTER_VERTICAL)
        lbl_iso = wx.StaticText(panel, label="(explicit dateFormat='YMD-')")
        lbl_iso.SetForegroundColour(wx.Colour(0, 0, 180))
        dc2_grid.Add(lbl_iso, 0, wx.ALIGN_CENTER_VERTICAL)

        # 2.8 create_date_ctrl() with European format (DMY.)
        self.dc2_eur = create_date_ctrl(
            panel, year=2026, month=2, day=14, date_format="DMY."
        )
        dc2_grid.Add(
            wx.StaticText(panel, label="2.8 create_date_ctrl():"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc2_grid.Add(self.dc2_eur, 0, wx.ALIGN_CENTER_VERTICAL)
        lbl_eur = wx.StaticText(panel, label="(explicit dateFormat='DMY.')")
        lbl_eur.SetForegroundColour(wx.Colour(0, 0, 180))
        dc2_grid.Add(lbl_eur, 0, wx.ALIGN_CENTER_VERTICAL)

        main_sizer.Add(dc2_grid, 0, wx.ALL | wx.EXPAND, 20)

        # --- 3.3-3.6 DateTimeComboCtrl (create_date_ctrl()-based, same
        # API as section 1) ---
        dc3_grid = wx.FlexGridSizer(cols=5, hgap=10, vgap=8)

        # Header row
        dc3_grid.Add(wx.StaticText(panel, label=""), 0)
        dc3_grid.Add(wx.StaticText(panel, label=""), 0)
        hdr_date3 = wx.StaticText(panel, label="Date")
        hdr_date3.SetFont(hdr_date3.GetFont().Bold())
        dc3_grid.Add(hdr_date3, 0, wx.ALIGN_CENTER)
        hdr_time3 = wx.StaticText(panel, label="Time")
        hdr_time3.SetFont(hdr_time3.GetFont().Bold())
        dc3_grid.Add(hdr_time3, 0, wx.ALIGN_CENTER)
        dc3_grid.Add(wx.StaticText(panel, label=""), 0)

        # 2.3 Planned Start (checked, with dropdowns)
        self.dc3_planned_start_combo = DateTimeComboCtrl(
            panel,
            value=datetime.datetime(2026, 1, 20, 9, 0),
            hour_choices=[8, 9, 10, 11, 12],
            minute_choices=[0, 15, 30, 45],
        )
        dc3_grid.Add(
            wx.StaticText(panel, label="2.3 Planned Start:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            self.dc3_planned_start_combo.get_check_box(),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            self.dc3_planned_start_combo.get_date_ctrl(),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            self.dc3_planned_start_combo.get_time_ctrl(),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            wx.StaticText(panel, label="(checked, with time dropdowns)"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )

        # 2.4 Due Date (unchecked)
        self.dc3_due_date_combo = DateTimeComboCtrl(
            panel,
            value=None,
            hour_choices=[17, 18, 19, 20, 21],
            minute_choices=[0, 30],
        )
        dc3_grid.Add(
            wx.StaticText(panel, label="2.4 Due Date:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            self.dc3_due_date_combo.get_check_box(),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            self.dc3_due_date_combo.get_date_ctrl(),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            self.dc3_due_date_combo.get_time_ctrl(),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            wx.StaticText(panel, label="(unchecked, fields disabled)"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )

        # 2.5 Completed (read-only / editable toggle)
        self.dc3_completed_combo = DateTimeComboCtrl(
            panel, value=datetime.datetime(2026, 1, 19, 14, 30)
        )
        self.dc3_completed_combo.SetReadOnly()
        dc3_grid.Add(
            wx.StaticText(panel, label="2.5 Completed:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            self.dc3_completed_combo.get_check_box(),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            self.dc3_completed_combo.get_date_ctrl(),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            self.dc3_completed_combo.get_time_ctrl(),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        lbl_dc3_ro = wx.StaticText(
            panel, label="(Read-Only / Editable - Toggle Button below)"
        )
        lbl_dc3_ro.SetForegroundColour(wx.RED)
        dc3_grid.Add(lbl_dc3_ro, 0, wx.ALIGN_CENTER_VERTICAL)

        # 2.6 Reminder (checked, no time dropdowns)
        self.dc3_reminder_combo = DateTimeComboCtrl(
            panel, value=datetime.datetime(2026, 1, 21, 8, 0)
        )
        dc3_grid.Add(
            wx.StaticText(panel, label="2.6 Reminder:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            self.dc3_reminder_combo.get_check_box(),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            self.dc3_reminder_combo.get_date_ctrl(),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            self.dc3_reminder_combo.get_time_ctrl(),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        dc3_grid.Add(
            wx.StaticText(panel, label="(checked, no time dropdowns)"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )

        main_sizer.Add(dc3_grid, 0, wx.ALL | wx.EXPAND, 20)

        # Toggle button to test read-only/editable state on 3.5
        dc3_toggle_btn = wx.Button(
            panel, label="Toggle 2.5 'Completed' Read-Only / Editable"
        )
        dc3_toggle_btn.Bind(wx.EVT_BUTTON, self._on_toggle_dc3_completed)
        main_sizer.Add(dc3_toggle_btn, 0, wx.ALL | wx.ALIGN_CENTER, 10)

        # Separator
        main_sizer.Add(
            wx.StaticLine(panel), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 20
        )

        # ==============================================================
        # Section 3: Standard wxPython Date/Calendar Controls
        # ==============================================================
        std_title = wx.StaticText(
            panel, label="3. Standard wxPython Date/Calendar Controls"
        )
        std_title.SetFont(std_title.GetFont().Bold().Scaled(1.3))
        main_sizer.Add(std_title, 0, wx.ALL | wx.EXPAND, 10)

        std_grid = wx.FlexGridSizer(cols=3, hgap=15, vgap=10)
        std_grid.AddGrowableCol(2)

        # 3.1 DatePickerCtrl - Native dropdown (week start from locale)
        std_grid.Add(
            wx.StaticText(panel, label="3.1 DatePickerCtrl:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        self.std_date_picker_dd = wx.adv.DatePickerCtrl(
            panel, style=wx.adv.DP_DROPDOWN
        )
        std_grid.Add(self.std_date_picker_dd, 0, wx.ALIGN_CENTER_VERTICAL)
        std_grid.Add(
            wx.StaticText(
                panel,
                label="DP_DROPDOWN - native popup, week start from locale",
            ),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )

        # 3.2 DatePickerCtrlGeneric - locale week start
        std_grid.Add(
            wx.StaticText(panel, label="3.2 DatePickerCtrlGeneric:"),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        self.std_date_picker_gen = wx.adv.DatePickerCtrlGeneric(
            panel, style=wx.adv.DP_DROPDOWN
        )
        std_grid.Add(self.std_date_picker_gen, 0, wx.ALIGN_CENTER_VERTICAL)
        std_grid.Add(
            wx.StaticText(
                panel, label="Generic popup, week start from locale"
            ),
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )

        main_sizer.Add(std_grid, 0, wx.ALL | wx.EXPAND, 20)

        # Instructions
        instructions = wx.StaticText(
            panel,
            label=(
                "Dropdown List Behavior:\n"
                "- None: NO dropdown (Up/Down arrows still "
                "increment/decrement)\n"
                "- [1,2,3,...]: provides dropdown with those choices\n\n"
                "DateTimeComboCtrl States (checkbox state determined by "
                "value):\n"
                "- value=datetime -> checkbox ON, fields editable\n"
                "- value=None -> checkbox OFF, fields disabled\n"
                "- SetEditable(False) -> checkbox ON but disabled, fields "
                "greyed (read-only)\n\n"
                "Standard wxPython Date Pickers:\n"
                "- DatePickerCtrl (DP_DROPDOWN): Native popup, week start "
                "from locale only\n"
                "- DatePickerCtrlGeneric: Generic popup, week start from "
                "locale"
            ),
        )
        main_sizer.Add(instructions, 0, wx.ALL | wx.EXPAND, 20)

        panel.SetSizer(main_sizer)
        self.Centre()

    def _on_toggle_dc3_completed(self, event):
        """Toggle read-only/editable on the 2.5 Completed
        DateTimeComboCtrl."""
        if self.dc3_completed_combo.IsEditable():
            self.dc3_completed_combo.SetReadOnly()
        else:
            self.dc3_completed_combo.SetEditable()


def main():
    frame = DemoFrame()
    frame.Show()
    app.MainLoop()


if __name__ == "__main__":
    main()
