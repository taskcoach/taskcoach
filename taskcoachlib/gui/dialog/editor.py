"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2012 Nicola Chiapolini <nicola.chiapolini@physik.uzh.ch>
Copyright (C) 2008 Rob McMullen <rob.mcmullen@gmail.com>
Copyright (C) 2008 Carl Zmola <zmola@acm.org>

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

from taskcoachlib import widgets, patterns, command, operating_system, render
from taskcoachlib import meta
from taskcoachlib.config import settings
from taskcoachlib.gui.icons.icon_library import icon_catalog, LIST_ICON_SIZE
from taskcoachlib.meta.debug import log_step
from taskcoachlib.domain import (
    task,
    date,
    note,
    attachment,
    base,
)
from taskcoachlib.gui import viewer, uicommand, windowdimensionstracker
from taskcoachlib.gui.dialog import entry, attributesync
from taskcoachlib.gui.dialog.entry import (
    get_suggested_hour_choices,
    get_suggested_minute_choices,
    get_suggested_second_choices,
)
from taskcoachlib.tools import wxhelper
from taskcoachlib.gui.newid import IdProvider
from taskcoachlib.i18n import _
from taskcoachlib.help.balloontips import BalloonTipManager
import datetime
import functools
import os.path
import traceback
import wx

# --- System Theme Resolution Helpers ---
# Single point for converting domain symbolic constants to wx values.
# Domain SSOT methods return these constants; UI uses these helpers to
# resolve.


def resolve_color(value):
    """Convert domain color value to wx.Colour.

    Args:
        value: Color tuple (r,g,b), symbolic constant, or wx.Colour

    Returns:
        wx.Colour instance
    """
    if value == base.SYSTEM_FG_COLOR:
        return wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT)
    elif value == base.SYSTEM_BG_COLOR:
        return wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW)
    elif isinstance(value, (tuple, list)):
        return wx.Colour(*value)
    elif isinstance(value, wx.Colour):
        return value
    else:
        import inspect

        caller = inspect.stack()[1]
        log_step(
            "resolve_color: unhandled value",
            repr(value),
            "from %s:%d in %s" % (caller[1], caller[2], caller[3]),
            prefix="APPEARANCE-BUG",
        )
        return wx.NullColour


def resolve_font(value):
    """Convert domain font value to wx.Font.

    Args:
        value: wx.Font or symbolic constant (SYSTEM_FONT)

    Returns:
        wx.Font instance, or wx.NullFont if value is unhandled (bug)
    """
    if value == base.SYSTEM_FONT:
        return wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
    elif isinstance(value, wx.Font):
        return value
    else:
        import inspect

        caller = inspect.stack()[1]
        log_step(
            "resolve_font: unhandled value",
            repr(value),
            "from %s:%d in %s" % (caller[1], caller[2], caller[3]),
            prefix="APPEARANCE-BUG",
        )
        return wx.NullFont


def _end_subscriptions(page):
    """A page's subscriptions end with it, its field syncs' too
    (docs/PUBLISHER_OBSERVER.md, Signaling System Cleanup)."""
    page.remove_instance()
    for each in vars(page).values():
        if isinstance(each, attributesync.AttributeSync):
            patterns.Publisher().remove_observers_of(each)


def _focus_and_select(the_entry):
    """Focus an entry, its text selected so that typing replaces it.
    Only text boxes need the selection: spin boxes and masked fields
    select their value when focused, lists hold no text."""
    the_entry.SetFocus()
    if isinstance(the_entry, widgets.MultiLineTextCtrl):
        the_entry.select_text()


def _label_preview_button(button, shown):
    """Say on the Markdown preview button what a click does: the
    Markdown mark and "Preview" while editing, the pencil and "Edit"
    while the preview shows. A plain button, never pressed: a pressed
    look read as locked in editing while the preview showed
    (docs/MARKDOWN.md)."""
    if shown:
        label, icon_id = _("Edit"), "nuvola_actions_draw-freehand"
        tip = _("Go back to editing the text")
    else:
        label, icon_id = _("Preview"), "taskcoach_actions_markdown_icon"
        tip = _("Show the text formatted as Markdown")
    button.SetLabel(label)
    button.SetBitmap(icon_catalog.get_bitmap(icon_id, LIST_ICON_SIZE))
    button.SetToolTip(tip)
    button.InvalidateBestSize()
    button.GetParent().Layout()


def _preview_toggle_button(parent, toggle):
    """The Markdown preview button, calling toggle when clicked. F2 on
    it clicks it, as F2 swaps the box from the box itself
    (docs/MARKDOWN.md); the focus stays on it, as with Space."""
    button = wx.Button(parent)
    button.Bind(wx.EVT_BUTTON, toggle)

    def on_key(event):
        if event.GetKeyCode() == wx.WXK_F2 and not event.HasAnyModifiers():
            toggle(event)
        else:
            event.Skip()

    button.Bind(wx.EVT_KEY_DOWN, on_key)
    return button


def _description_label(page):
    """The Description label with its Preview toggle underneath, in the
    label's own cell (docs/MARKDOWN.md): the toggle reuses the dead
    space beside the tall box instead of adding a row. The toggle
    calls back to the page's on_preview_toggle."""
    panel = wx.Panel(page)
    label = wx.StaticText(panel, label=_("Description"))
    button = _preview_toggle_button(panel, page.on_preview_toggle)
    _label_preview_button(button, False)
    sizer = wx.BoxSizer(wx.VERTICAL)
    sizer.Add(label, 0, wx.ALIGN_LEFT)
    sizer.Add(button, 0, wx.TOP | wx.ALIGN_LEFT, 5)
    panel.SetSizerAndFit(sizer)
    return panel, button


class Page(patterns.Observer, widgets.BookPage):
    columns = 2

    def __init__(self, items, *args, **kwargs):
        self.items = items
        super().__init__(columns=self.columns, *args, **kwargs)
        # Remove this page's Publisher subscriptions when it
        # is destroyed, however that happens (close handler, parent
        # destroy, app exit), so none can outlive the page. See
        # docs/PUBLISHER_OBSERVER.md, Signaling System Cleanup.
        self.Bind(wx.EVT_WINDOW_DESTROY, self.__on_destroy)
        self.add_entries()
        self.fit()

    def selected(self):
        """Called when this page is selected. Override in subclasses for
        lazy initialization."""
        pass

    def add_entries(self):
        raise NotImplementedError

    def entries(self):
        """A mapping of names of columns to entries on this editor
        page."""
        return dict()

    def set_focus_on_entry(self, column_name):
        try:
            the_entry = self.entries()[column_name]
        except KeyError:
            the_entry = self.entries().get("firstEntry")
            if the_entry is None:
                return
        _focus_and_select(the_entry)

    def __on_destroy(self, event):
        if event.GetEventObject() is self:
            _end_subscriptions(self)
        event.Skip()

    def close(self):
        self.remove_instance()


class ScrolledPage(patterns.Observer, widgets.ScrolledBookPage):
    """A scrollable page for dialogs with lots of content (e.g.,
    Appearance tab)."""

    columns = 2

    def __init__(self, items, *args, **kwargs):
        self.items = items
        super().__init__(columns=self.columns, *args, **kwargs)
        # Remove this page's Publisher subscriptions when it
        # is destroyed, however that happens (close handler, parent
        # destroy, app exit), so none can outlive the page. See
        # docs/PUBLISHER_OBSERVER.md, Signaling System Cleanup.
        self.Bind(wx.EVT_WINDOW_DESTROY, self.__on_destroy)
        self.add_entries()
        self.fit()

    def selected(self):
        pass

    def add_entries(self):
        raise NotImplementedError

    def entries(self):
        """A mapping of names of columns to entries on this editor
        page."""
        return dict()

    def set_focus_on_entry(self, column_name):
        try:
            the_entry = self.entries()[column_name]
        except KeyError:
            the_entry = self.entries().get("firstEntry")
            if the_entry is None:
                return
        _focus_and_select(the_entry)

    def __on_destroy(self, event):
        if event.GetEventObject() is self:
            _end_subscriptions(self)
        event.Skip()

    def close(self):
        self.remove_instance()


class SubjectPage(Page):
    page_name = "subject"
    page_title = _("Description")
    page_icon = "nuvola_actions_draw-freehand"

    def add_entries(self):
        self.add_subject_entry()
        self.add_description_entry()
        self.add_creation_date_time_entry()
        self.add_modification_date_time_entry()

    def add_subject_entry(self):
        current_subject = (
            self.items[0].subject()
            if len(self.items) == 1
            else _("Edit to change all subjects")
        )
        self._subject_entry = widgets.single_line_text_ctrl(
            self, current_subject
        )
        self._subject_sync = attributesync.AttributeSync(
            "subject",
            self._subject_entry,
            current_subject,
            self.items,
            command.EditSubjectCommand,
            wx.EVT_KILL_FOCUS,
            self.items[0].subject_changed_event_type(),
        )
        self.add_entry(
            _("Subject"),
            self._subject_entry,
            flags=[None, wx.ALL | wx.EXPAND],
        )

    def add_description_entry(self):
        def combined_description(items):
            return "[%s]\n\n" % _(
                "Edit to change all descriptions"
            ) + "\n\n".join(item.description() for item in items)

        current_description = (
            self.items[0].description()
            if len(self.items) == 1
            else combined_description(self.items)
        )
        self._description_entry = widgets.MultiLineTextCtrl(
            self, current_description
        )
        self._description_sync = attributesync.AttributeSync(
            "description",
            self._description_entry,
            current_description,
            self.items,
            command.EditDescriptionCommand,
            wx.EVT_KILL_FOCUS,
            self.items[0].description_changed_event_type(),
        )
        label, self._preview_button = _description_label(self)
        self._description_entry.Bind(
            widgets.EVT_PREVIEW_TOGGLED, self.on_preview_toggled
        )
        self.add_entry(
            label,
            self._description_entry,
            growable=True,
            flags=[None, wx.ALL | wx.EXPAND],
        )
        # Tab goes from the subject to the text, then to the button
        label.MoveAfterInTabOrder(self._description_entry)
        if len(self.items) == 1 and self.items[0].is_preview_shown():
            self._description_entry.set_preview(True)
            _label_preview_button(self._preview_button, True)

    def on_preview_toggle(self, event):
        show = not self._description_entry.is_preview()
        _label_preview_button(self._preview_button, show)
        self._description_entry.set_preview(show)
        if len(self.items) == 1:
            self.items[0].show_preview(show)

    def on_preview_toggled(self, event):
        """F2 swapped the preview in the shared box: keep the
        button and the remembered state in step with it."""
        show = event.GetValue()
        _label_preview_button(self._preview_button, show)
        if len(self.items) == 1:
            self.items[0].show_preview(show)

    def add_creation_date_time_entry(self):
        creation_datetimes = [item.creation_date_time() for item in self.items]
        min_creation_datetime = min(creation_datetimes)
        max_creation_datetime = max(creation_datetimes)
        creation_text = render.date_time(
            min_creation_datetime, human_readable=True
        )
        if max_creation_datetime - min_creation_datetime > date.ONE_MINUTE:
            creation_text += " - %s" % render.date_time(
                max_creation_datetime, human_readable=True
            )
        self.add_entry(_("Creation date"), creation_text)

    def add_modification_date_time_entry(self):
        self._modification_text_entry = wx.StaticText(
            self, label=self.__modification_text()
        )
        self.add_entry(_("Modification date"), self._modification_text_entry)
        for item in self.items:
            patterns.Publisher().register_observer(
                self.on_modification_datetime_changed,
                event_type=item.modification_datetime_changed_event_type(),
                event_source=item,
            )

    def __modification_text(self):
        modification_datetimes = [
            item.modification_date_time() for item in self.items
        ]
        min_modification_datetime = min(modification_datetimes)
        max_modification_datetime = max(modification_datetimes)
        modification_text = render.date_time(
            min_modification_datetime, human_readable=True
        )
        if (
            max_modification_datetime - min_modification_datetime
            > date.ONE_MINUTE
        ):
            modification_text += " - %s" % render.date_time(
                max_modification_datetime, human_readable=True
            )
        return modification_text

    def on_modification_datetime_changed(self, event):
        self._modification_text_entry.SetLabel(self.__modification_text())

    def close(self):
        super().close()
        patterns.Publisher().remove_observer(
            self.on_modification_datetime_changed
        )

    def entries(self):
        return {
            "firstEntry": self._subject_entry,
            "subject": self._subject_entry,
            "description": self._description_entry,
            "creationDateTime": self._subject_entry,
            "modificationDateTime": self._subject_entry,
        }


class TaskSubjectPage(SubjectPage):
    def add_entries(self):
        # Override to insert a priority entry between the description
        # and the creation date/time entry
        self.add_subject_entry()
        self.add_description_entry()
        self.add_priority_entry()
        self.add_creation_date_time_entry()
        self.add_modification_date_time_entry()

    def add_priority_entry(self):
        current_priority = (
            self.items[0].priority() if len(self.items) == 1 else 0
        )
        self._priority_entry = widgets.SpinCtrl(
            self, size=(100, -1), value=current_priority
        )
        self._priority_sync = attributesync.AttributeSync(
            "priority",
            self._priority_entry,
            current_priority,
            self.items,
            command.EditPriorityCommand,
            wx.EVT_SPINCTRL,
            self.items[0].priority_changed_event_type(),
        )
        self.add_entry(_("Priority"), self._priority_entry)

    def entries(self):
        entries = super().entries()
        entries["priority"] = self._priority_entry
        return entries


class CategorySubjectPage(SubjectPage):
    def add_entries(self):
        # Override to insert an exclusive subcategories entry
        # between the description and the creation date/time entry
        self.add_subject_entry()
        self.add_description_entry()
        self.add_exclusive_subcategories_entry()
        self.add_style_priority_entry()
        self.add_creation_date_time_entry()
        self.add_modification_date_time_entry()

    def add_exclusive_subcategories_entry(self):
        current_exclusivity = (
            self.items[0].has_exclusive_subcategories()
            if len(self.items) == 1
            else False
        )
        panel = wx.Panel(self)
        panel_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self._exclusive_subcategories_check_box = wx.CheckBox(panel)
        self._exclusive_subcategories_check_box.SetValue(current_exclusivity)
        panel_sizer.Add(
            self._exclusive_subcategories_check_box,
            0,
            wx.ALIGN_CENTER_VERTICAL,
        )
        hint_text = wx.StaticText(
            panel, label=_("Subcategories are mutually exclusive")
        )
        hint_text.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )
        panel_sizer.Add(hint_text, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 5)
        panel.SetSizer(panel_sizer)
        self._exclusive_subcategories_sync = attributesync.AttributeSync(
            "has_exclusive_subcategories",
            self._exclusive_subcategories_check_box,
            current_exclusivity,
            self.items,
            command.EditExclusiveSubcategoriesCommand,
            wx.EVT_CHECKBOX,
            self.items[0].exclusive_subcategories_changed_event_type(),
        )
        self.add_entry(_("Mutually exclusive"), panel)

    def add_style_priority_entry(self):
        current_priority = (
            self.items[0].style_priority() if len(self.items) == 1 else 0
        )
        self._style_priority_entry = widgets.SpinCtrl(
            self, size=(100, -1), value=current_priority, min=-999, max=999
        )
        self._style_priority_sync = attributesync.AttributeSync(
            "style_priority",
            self._style_priority_entry,
            current_priority,
            self.items,
            command.EditStylePriorityCommand,
            wx.EVT_SPINCTRL,
            self.items[0].style_priority_changed_event_type(),
        )
        self.add_entry(_("Style priority"), self._style_priority_entry)


class AttachmentSubjectPage(SubjectPage):
    # Map type_ values to human-readable names and icons
    TYPE_INFO = {
        "file": (_("File"), "nuvola_mimetypes_application-x-dvi"),
        "folder": (_("Folder"), "nuvola_mimetypes_inode-directory"),
        "uri": (_("Link"), "nuvola_categories_applications-internet"),
        "mail": (_("Email"), "nuvola_apps_email"),
        "unknown": (_("Unknown"), None),
    }

    def _is_folder_uri(self, item):
        """Check if a URI attachment points to a local folder."""
        if item.type_ != "uri":
            return False
        location = item.location()
        if location.startswith("file://"):
            import urllib.request
            import os

            try:
                path = urllib.request.url2pathname(location[7:])
                return os.path.isdir(path)
            except Exception:
                return False
        return False

    def add_entries(self):
        # Override to insert type and location entries
        self.add_subject_entry()
        self.add_type_entry()
        self.add_location_entry()
        if len(self.items) == 1 and self.__has_mail():
            self.add_mail_entries()
        self.add_description_entry()
        self.add_creation_date_time_entry()
        self.add_modification_date_time_entry()

    def __has_mail(self):
        # A mail's fields show the mail as it is: the user's are its
        # description and the other pages (docs/EMAIL_ATTACHMENTS.md)
        return any(item.type_ == "mail" for item in self.items)

    def __add_read_only_entry(self, label, text):
        entry = widgets.read_only_text(self, text)
        self.add_entry(label, entry, flags=[None, wx.ALL | wx.EXPAND])
        return entry

    def add_subject_entry(self):
        if self.__has_mail():
            self._subject_entry = self.__add_read_only_entry(
                _("Subject"),
                self.items[0].subject() if len(self.items) == 1 else "",
            )
        else:
            super().add_subject_entry()

    def add_mail_entries(self):
        mail = self.items[0]
        self._from_name_entry = self.__add_read_only_entry(
            _("From"), mail.from_name()
        )
        self._from_address_entry = self.__add_read_only_entry(
            _("From address"), mail.from_address()
        )
        self.add_entry(
            _("Sent"),
            render.date_time(mail.sent_datetime(), human_readable=True),
        )

    def entries(self):
        entries = super().entries()
        if self.__has_mail():
            # The only field the user can change takes the focus
            return {name: self._description_entry for name in entries}
        entries["location"] = self._location_entry
        return entries

    def add_type_entry(self):
        """Add a read-only type field with icon."""
        import os

        if len(self.items) == 1:
            item = self.items[0]
            if self._is_folder_uri(item):
                type_name, icon_id = self.TYPE_INFO.get("folder")
            else:
                item_type = item.type_
                type_name, icon_id = self.TYPE_INFO.get(
                    item_type, (item_type, None)
                )
                # Check if file exists for file attachments
                if item_type == "file":
                    attachment_base = settings.file.attachmentbase
                    if not os.path.exists(
                        item.normalized_location(attachment_base)
                    ):
                        icon_id = "taskcoach_actions_fileopen_red"
        else:
            # Multiple items - show type if all same, otherwise "Mixed"
            types = set(item.type_ for item in self.items)
            if len(types) == 1:
                item_type = types.pop()
                type_name, icon_id = self.TYPE_INFO.get(
                    item_type, (_("Unknown"), None)
                )
            else:
                type_name = _("Mixed")
                icon_id = None

        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        if icon_id:
            bitmap = icon_catalog.get_bitmap(icon_id, LIST_ICON_SIZE)
            if bitmap.IsOk():
                icon = wx.StaticBitmap(panel, bitmap=bitmap)
                sizer.Add(icon, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)
        type_label = wx.StaticText(panel, label=type_name)
        sizer.Add(type_label, 0, wx.ALIGN_CENTER_VERTICAL)
        panel.SetSizer(sizer)
        self.add_entry(
            _("Type"), panel, flags=[None, wx.ALIGN_CENTER_VERTICAL]
        )

    def add_location_entry(self):
        if self.__has_mail():
            self._location_entry = self.__add_read_only_entry(
                _("Location"),
                self.items[0].location() if len(self.items) == 1 else "",
            )
            return
        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        current_location = (
            self.items[0].location()
            if len(self.items) == 1
            else _("Edit to change location of all attachments")
        )
        self._location_entry = widgets.single_line_text_ctrl(
            panel,
            current_location,
            spell_check=False,  # File paths/URLs shouldn't be spell checked
        )
        self._location_sync = attributesync.AttributeSync(
            "location",
            self._location_entry,
            current_location,
            self.items,
            command.EditAttachmentLocationCommand,
            wx.EVT_KILL_FOCUS,
            self.items[0].location_changed_event_type(),
        )
        sizer.Add(self._location_entry, 1, wx.EXPAND)
        if all(item.type_ == "file" for item in self.items):
            button = wx.Button(panel, wx.ID_ANY, _("Browse"))
            sizer.Add(button, 0, wx.LEFT, 5)
            button.Bind(wx.EVT_BUTTON, self.on_select_location)
        panel.SetSizer(sizer)
        self.add_entry(_("Location"), panel, flags=[None, wx.EXPAND])

    def on_select_location(self, event):
        # Here: iocontroller imports the dialogs
        from taskcoachlib.gui import iocontroller

        filename = widgets.attachment_selector(
            default_path=iocontroller.attachment_folder()
        )

        if filename:
            iocontroller.remember_attachment_folder(filename)
            if settings.file.attachmentbase:
                filename = attachment.get_relative_path(
                    filename, settings.file.attachmentbase
                )
            self._subject_entry.SetValue(os.path.split(filename)[-1])
            self._location_entry.SetValue(filename)
            self._subject_sync.on_attribute_edited(event)
            self._location_sync.on_attribute_edited(event)


class _DisplayPanel(wx.Panel):
    """A read-only display panel: never a tab stop.

    The static bitmaps and texts it shows take no part in tab
    traversal; neither does the panel itself. Focus reaching it
    by any other path is handed on (widgets.skip_focus).
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        widgets.skip_focus(self)

    def AcceptsFocusFromKeyboard(self):
        return False


class TaskAppearancePage(ScrolledPage):
    """Appearance tab with scrollbar support for all domain object
    types."""

    page_name = "appearance"
    page_title = _("Appearance")
    page_icon = "nuvola_apps_kcoloredit"
    columns = 3  # Label, Control, Source
    _vgap = 2
    _hgap = 5
    _border_width = 2

    def add_entries(self):
        self.add_calculated_section()
        # Show "Override values" header for all single-item edits
        if len(self.items) == 1:
            self.add_line()
            self.add_section_header(_("Override values"))
        self.add_icon_entry()
        self.add_color_entries()
        self.add_font_entry()
        self.add_effective_section()
        # Update derived values now that all widgets exist
        if len(self.items) == 1:
            self._update_derived_values()

    def add_section_header(self, title, source_label=None):
        """Add a bold section header spanning columns 0-1, optional
        label in column 2."""
        header = wx.StaticText(self, label=title)
        header.SetFont(header.GetFont().Bold())
        flag = wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_LEFT
        self._sizer.Add(
            header,
            self._position.next(2),
            span=(1, 2),
            flag=flag,
            border=self._border_width,
        )
        if source_label:
            source = wx.StaticText(self, label=source_label)
            source.SetFont(source.GetFont().Bold())
            self._sizer.Add(
                source,
                self._position.next(1),
                span=(1, 1),
                flag=flag,
                border=self._border_width,
            )
        else:
            self._sizer.Add((0, 0), self._position.next(1), span=(1, 1))

    def add_calculated_section(self):
        """Add read-only display of derived appearance values.

        Layout: 3 columns - Label, Control, Source
        - Tasks: derived from category/parent/status
        - Categories: derived from parent category
        - Notes: derived from parent note (or System Theme)
        - Efforts/Attachments: always System Theme (no inheritance)
        """
        if len(self.items) != 1:
            return
        item = self.items[0]

        self.add_section_header(_("Derived values"), _("Source"))
        entry_flags = [
            wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_LEFT,  # Label
            wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_LEFT,  # Control
            wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_LEFT,  # Source
        ]

        # Icon - panel with both bitmap and "N/A" text (show one or the
        # other)
        self._derived_icon_panel = _DisplayPanel(self, style=0)
        icon_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self._derived_icon_display = wx.StaticBitmap(self._derived_icon_panel)
        self._derived_icon_name = wx.StaticText(
            self._derived_icon_panel, label=""
        )
        self._derived_icon_na = wx.StaticText(
            self._derived_icon_panel, label=_("N/A")
        )
        self._derived_icon_na.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )
        icon_sizer.Add(self._derived_icon_display, 0, wx.ALIGN_CENTER_VERTICAL)
        icon_sizer.Add(
            self._derived_icon_name, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 5
        )
        icon_sizer.Add(self._derived_icon_na, 0, wx.ALIGN_CENTER_VERTICAL)
        self._derived_icon_panel.SetSizer(icon_sizer)
        self._derived_icon_source = wx.StaticText(self, label="")
        self._derived_icon_source.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )
        self.add_entry(
            _("Icon"),
            self._derived_icon_panel,
            self._derived_icon_source,
            flags=entry_flags,
        )

        # Foreground
        self._derived_fg_picker = widgets.ColourPickerCtrl(
            self, colour=wx.BLACK, read_only=True
        )
        self._derived_fg_source = wx.StaticText(self, label="")
        self._derived_fg_source.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )
        self.add_entry(
            _("Foreground"),
            self._derived_fg_picker,
            self._derived_fg_source,
            flags=entry_flags,
        )

        # Background
        self._derived_bg_picker = widgets.ColourPickerCtrl(
            self, colour=wx.WHITE, read_only=True
        )
        self._derived_bg_source = wx.StaticText(self, label="")
        self._derived_bg_source.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )
        self.add_entry(
            _("Background"),
            self._derived_bg_picker,
            self._derived_bg_source,
            flags=entry_flags,
        )

        # Font
        default_font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
        self._derived_font_picker = widgets.FontPickerCtrl(
            self, font=default_font, colour=(0, 0, 0, 255), read_only=True
        )
        self._derived_font_source = wx.StaticText(self, label="")
        self._derived_font_source.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )
        self.add_entry(
            _("Font"),
            self._derived_font_picker,
            self._derived_font_source,
            flags=entry_flags,
        )

        # add_entries() calls _update_derived_values() at its end, once
        # every widget exists

        # Subscribe to SSOT derived change events for automatic updates
        for event_type in (
            item.derived_fg_color_changed_event_type(),
            item.derived_bg_color_changed_event_type(),
            item.derived_icon_changed_event_type(),
            item.derived_font_changed_event_type(),
        ):
            self.register_observer(
                self._on_derived_appearance_changed,
                event_type=event_type,
                event_source=item,
            )

    def _on_derived_appearance_changed(self, event):
        """Update derived display when SSOT appearance changes."""
        self._update_derived_values()

    def _update_derived_values(self):
        """Refresh the derived icon and color displays (pre-override
        values).

        Unified display logic for all item types. Always shows pickers
        with system theme colors as fallback. No N/A, no hiding.
        """
        if len(self.items) != 1:
            return
        # Guard: only update if derived display widgets exist
        if not hasattr(self, "_derived_icon_display"):
            return

        # Get derived values based on item type
        (
            icon_value,
            icon_source,
            fg_value,
            fg_source,
            bg_value,
            bg_source,
            font_value,
            font_source,
        ) = self._get_derived_values_for_item(self.items[0])

        # Display derived values (unified for all item types)
        self._display_derived_values(
            icon_value,
            icon_source,
            fg_value,
            fg_source,
            bg_value,
            bg_source,
            font_value,
            font_source,
        )

    def _get_derived_values_for_item(self, item):
        """Get derived appearance values from SSOT accessors.

        Returns: (icon_value, icon_source, fg_value, fg_source,
        bg_value, bg_source, font_value, font_source)

        Uses separate derived_xxx() and derived_xxx_source() accessors.
        """
        # Get derived values and sources using separate accessors
        icon_actual = item.derived_icon()
        icon_source = item.derived_icon_source()
        fg_actual = item.derived_fg_color()
        fg_source = item.derived_fg_color_source()
        bg_actual = item.derived_bg_color()
        bg_source = item.derived_bg_color_source()
        font_actual = item.derived_font()
        font_source = item.derived_font_source()

        # Get defaults for fallback
        fg_default = (
            item.effective_fg_color_default()
            if hasattr(item, "effective_fg_color_default")
            else base.SYSTEM_FG_COLOR
        )
        bg_default = (
            item.effective_bg_color_default()
            if hasattr(item, "effective_bg_color_default")
            else base.SYSTEM_BG_COLOR
        )
        font_default = (
            item.effective_font_default()
            if hasattr(item, "effective_font_default")
            else base.SYSTEM_FONT
        )

        # Resolve to wx values: use actual if set, otherwise default
        icon_value = icon_actual or ""
        fg_value = resolve_color(fg_actual if fg_actual else fg_default)
        bg_value = resolve_color(bg_actual if bg_actual else bg_default)
        font_value = resolve_font(font_actual if font_actual else font_default)

        return (
            icon_value,
            icon_source,
            fg_value,
            fg_source,
            bg_value,
            bg_source,
            font_value,
            font_source,
        )

    def _display_derived_values(
        self,
        icon_value,
        icon_source,
        fg_value,
        fg_source,
        bg_value,
        bg_source,
        font_value,
        font_source,
    ):
        """Display derived values in the UI.

        Domain SSOT methods (derived_xxx) return:
        - Actual value + source when inherited from parent
        - Symbolic constant (e.g., base.SYSTEM_FG_COLOR) + "System
          Theme" when no parent

        This method uses resolve_color/resolve_font helpers to convert
        symbolic constants to actual wx values. No fallback logic here -
        domain is the single source of truth.

        Icons are special: no system theme exists, so empty icon shows
        "N/A"."""
        # --- Icon ---
        # Icons have no system theme - show "N/A" when no inherited
        # value
        if icon_value:
            from taskcoachlib.gui.icons.icon_library import icon_catalog

            icon_id = icon_value
            self._derived_icon_display.SetBitmap(
                icon_catalog.get_bitmap(icon_id, LIST_ICON_SIZE)
            )
            self._derived_icon_display.Show()
            icon = icon_catalog.get_icon(icon_id)
            self._derived_icon_name.SetLabel(icon.label if icon else icon_id)
            self._derived_icon_name.Show()
            self._derived_icon_na.Hide()
            self._derived_icon_source.SetLabel(
                icon_source or _("Initializing...")
            )
        else:
            self._derived_icon_display.Hide()
            self._derived_icon_name.Hide()
            self._derived_icon_na.Show()
            self._derived_icon_source.SetLabel(_("N/A"))
        self._derived_icon_panel.Layout()

        # --- Foreground Color ---
        # fg_value is either a color tuple or base.SYSTEM_FG_COLOR
        # fgSource is either "[Category] Name" or "System Theme"
        derived_fg_colour = resolve_color(fg_value)
        self._derived_fg_picker.SetColour(derived_fg_colour)
        self._derived_fg_picker.Show()
        self._derived_fg_source.SetLabel(fg_source or _("Initializing..."))

        # --- Background Color ---
        # bg_value is either a color tuple or base.SYSTEM_BG_COLOR
        # bgSource is either "[Category] Name" or "System Theme"
        derived_bg_colour = resolve_color(bg_value)
        self._derived_bg_picker.SetColour(derived_bg_colour)
        self._derived_bg_picker.Show()
        self._derived_bg_source.SetLabel(bg_source or _("Initializing..."))

        # --- Font ---
        # font_value is either a wx.Font or base.SYSTEM_FONT
        # fontSource is either "[Category] Name" or "System Theme"
        derived_font = resolve_font(font_value)
        self._derived_font_picker.SetSelectedFont(derived_font)
        self._derived_font_picker.Show()
        self._derived_font_source.SetLabel(font_source or _("Initializing..."))

        # Update font picker demo colors to match derived colors
        self._derived_font_picker.SetSelectedColour(derived_fg_colour)
        self._derived_font_picker.set_selected_bg_colour(derived_bg_colour)

        # Note: override entries now track effective values, not derived
        # (updated in _update_effective_values)

    def add_color_entries(self):
        self.add_color_entry(_("Foreground"), "foreground", wx.BLACK)
        self.add_color_entry(_("Background"), "background", wx.WHITE)

    def add_color_entry(self, label_text, color_type, default_color):
        current_color = (
            getattr(self.items[0], "%s_color" % color_type)()
            if len(self.items) == 1
            else None
        )
        color_entry = entry.ColorEntry(self, current_color, default_color)
        setattr(self, "_%s_color_entry" % color_type, color_entry)
        command_class = getattr(
            command, "Edit%sColorCommand" % color_type.capitalize()
        )
        color_sync = attributesync.AttributeSync(
            "%s_color" % color_type,
            color_entry,
            current_color,
            self.items,
            command_class,
            entry.EVT_COLORENTRY,
            self.items[0].appearance_changed_event_type(),
        )
        setattr(self, "_%s_color_sync" % color_type, color_sync)
        self.add_entry(
            label_text,
            color_entry,
            flags=[None, wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_LEFT],
        )

    def add_font_entry(self):
        current_font = self.items[0].font() if len(self.items) == 1 else None
        # The override colours if set, else the effective ones
        override_fg_color = self._foreground_color_entry.GetValue()
        override_bg_color = self._background_color_entry.GetValue()
        if len(self.items) == 1:
            item = self.items[0]
            current_color = override_fg_color or item.effective_fg_color()
            current_bg_color = override_bg_color or item.effective_bg_color()
        else:
            current_color = override_fg_color
            current_bg_color = override_bg_color
        # Convert to wx.Colour using generic resolve helper (handles
        # tuples and symbolic constants)
        current_color = resolve_color(current_color) if current_color else None
        current_bg_color = (
            resolve_color(current_bg_color) if current_bg_color else None
        )
        self._font_entry = entry.FontEntry(
            self, current_font, current_color, current_bg_color
        )
        self._font_sync = attributesync.AttributeSync(
            "font",
            self._font_entry,
            current_font,
            self.items,
            command.EditFontCommand,
            entry.EVT_FONTENTRY,
            self.items[0].appearance_changed_event_type(),
        )
        self._font_color_sync = attributesync.FontColorSync(
            "foreground_color",
            self._font_entry,
            current_color,
            self.items,
            command.EditForegroundColorCommand,
            entry.EVT_FONTENTRY,
            self.items[0].appearance_changed_event_type(),
        )
        self.add_entry(
            _("Font"),
            self._font_entry,
            flags=[None, wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_LEFT],
        )

    def add_effective_section(self):
        """Add read-only display of effective/final appearance values.

        Layout: 3 columns - Label, Control, Source
        - Tasks/Categories: have effective_xxx() SSOT methods
        - Notes: effective = override or parent (recursive lookup)
        - Attachments: effective = override or System Theme
        """
        if len(self.items) != 1:
            return
        item = self.items[0]

        self.add_line()
        self.add_section_header(_("Effective values"), _("Source"))
        entry_flags = [
            wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_LEFT,  # Label
            wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_LEFT,  # Control
            wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_LEFT,  # Source
        ]

        # Icon - panel with bitmap and "N/A" text (show one or the
        # other)
        self._effective_icon_panel = _DisplayPanel(self, style=0)
        icon_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self._effective_icon_display = wx.StaticBitmap(
            self._effective_icon_panel
        )
        self._effective_icon_name = wx.StaticText(
            self._effective_icon_panel, label=""
        )
        self._effective_icon_na = wx.StaticText(
            self._effective_icon_panel, label=_("N/A")
        )
        self._effective_icon_na.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )
        icon_sizer.Add(
            self._effective_icon_display, 0, wx.ALIGN_CENTER_VERTICAL
        )
        icon_sizer.Add(
            self._effective_icon_name, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 5
        )
        icon_sizer.Add(self._effective_icon_na, 0, wx.ALIGN_CENTER_VERTICAL)
        self._effective_icon_panel.SetSizer(icon_sizer)
        self._effective_icon_source = wx.StaticText(self, label="")
        self._effective_icon_source.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )
        self.add_entry(
            _("Icon"),
            self._effective_icon_panel,
            self._effective_icon_source,
            flags=entry_flags,
        )

        # Foreground - read-only color picker with source
        self._effective_fg_picker = widgets.ColourPickerCtrl(
            self, colour=wx.BLACK, read_only=True
        )
        self._effective_fg_source = wx.StaticText(self, label="")
        self._effective_fg_source.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )
        self.add_entry(
            _("Foreground"),
            self._effective_fg_picker,
            self._effective_fg_source,
            flags=entry_flags,
        )

        # Background - read-only color picker with source
        self._effective_bg_picker = widgets.ColourPickerCtrl(
            self, colour=wx.WHITE, read_only=True
        )
        self._effective_bg_source = wx.StaticText(self, label="")
        self._effective_bg_source.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )
        self.add_entry(
            _("Background"),
            self._effective_bg_picker,
            self._effective_bg_source,
            flags=entry_flags,
        )

        # Font - read-only font picker with source
        default_font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
        self._effective_font_picker = widgets.FontPickerCtrl(
            self,
            font=default_font,
            colour=wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT),
            bg_colour=wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW),
            read_only=True,
        )
        self._effective_font_source = wx.StaticText(self, label="")
        self._effective_font_source.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )
        self.add_entry(
            _("Font"),
            self._effective_font_picker,
            self._effective_font_source,
            flags=entry_flags,
        )

        # Initial update
        self._update_effective_values()

        # Subscribe to SSOT effective change events for automatic
        # updates
        for event_type in (
            item.effective_fg_color_changed_event_type(),
            item.effective_bg_color_changed_event_type(),
            item.effective_icon_changed_event_type(),
            item.effective_font_changed_event_type(),
        ):
            self.register_observer(
                self._on_effective_appearance_changed,
                event_type=event_type,
                event_source=item,
            )

    def _on_effective_appearance_changed(self, event):
        self._update_effective_values()
        self._update_font_demo_colors()

    def _update_effective_values(self):
        """Refresh the effective appearance display from item's
        effective fields.

        All domain objects (Task, Category, Note, Attachment) use the
        same SSOT accessor pattern: effective_xxx(),
        effective_xxx_source(), and effective_xxx_default() (except icon
        which has no default).
        """
        if len(self.items) != 1:
            return
        if not hasattr(self, "_effective_icon_display"):
            return
        item = self.items[0]

        # --- Icon ---
        icon_actual = item.effective_icon()
        icon_source = item.effective_icon_source()
        # Icons have no system default - use empty string if no value
        icon_value = icon_actual if icon_actual else ""
        if icon_value:
            from taskcoachlib.gui.icons.icon_library import icon_catalog

            icon_id = (
                icon_value  # iconValue follows the *Value/*Source pattern
            )
            self._effective_icon_display.SetBitmap(
                icon_catalog.get_bitmap(icon_id, LIST_ICON_SIZE)
            )
            self._effective_icon_display.Show()
            icon = icon_catalog.get_icon(icon_id)
            self._effective_icon_name.SetLabel(icon.label if icon else icon_id)
            self._effective_icon_name.Show()
            self._effective_icon_na.Hide()
            self._effective_icon_source.SetLabel(
                icon_source or _("Initializing...")
            )
        else:
            self._effective_icon_display.Hide()
            self._effective_icon_name.Hide()
            # None by the "No icon" override, else none from anywhere
            overridden = icon_source == "[Override]"
            self._effective_icon_na.SetLabel(
                _("No icon") if overridden else _("N/A")
            )
            self._effective_icon_na.Show()
            self._effective_icon_source.SetLabel(icon_source or _("N/A"))
        self._effective_icon_panel.Layout()

        # --- Foreground Color ---
        fg_actual = item.effective_fg_color()
        fg_default = item.effective_fg_color_default()
        fg_source = item.effective_fg_color_source()
        effective_fg_colour = resolve_color(
            fg_actual if fg_actual else fg_default
        )
        self._effective_fg_picker.SetColour(effective_fg_colour)
        self._effective_fg_source.SetLabel(fg_source or _("Initializing..."))

        # --- Background Color ---
        bg_actual = item.effective_bg_color()
        bg_default = item.effective_bg_color_default()
        bg_source = item.effective_bg_color_source()
        effective_bg_colour = resolve_color(
            bg_actual if bg_actual else bg_default
        )
        self._effective_bg_picker.SetColour(effective_bg_colour)
        self._effective_bg_source.SetLabel(bg_source or _("Initializing..."))

        # --- Font ---
        font_actual = item.effective_font()
        font_default = item.effective_font_default()
        font_source = item.effective_font_source()
        self._effective_font_picker.SetSelectedFont(
            resolve_font(font_actual if font_actual else font_default)
        )
        self._effective_font_source.SetLabel(
            font_source or _("Initializing...")
        )

        # Update font picker demo colors
        self._effective_font_picker.SetSelectedColour(effective_fg_colour)
        self._effective_font_picker.set_selected_bg_colour(effective_bg_colour)

        # Update override entries to track effective values
        # (shown when override checkbox is unchecked; always for colors
        # on font picker)
        effective_font = resolve_font(
            font_actual if font_actual else font_default
        )
        if hasattr(self, "_foreground_color_entry"):
            self._foreground_color_entry.set_effective_color(
                effective_fg_colour
            )
        if hasattr(self, "_background_color_entry"):
            self._background_color_entry.set_effective_color(
                effective_bg_colour
            )
        if hasattr(self, "_font_entry"):
            self._font_entry.set_effective_font(effective_font)

    def _update_font_demo_colors(self):
        if len(self.items) != 1:
            return
        item = self.items[0]
        self._font_entry.set_color(
            resolve_color(
                item.effective_fg_color() or item.effective_fg_color_default()
            )
        )
        self._font_entry.set_bg_color(
            resolve_color(
                item.effective_bg_color() or item.effective_bg_color_default()
            )
        )

    def add_icon_entry(self):
        current_icon_id = (
            self.items[0].icon_id() if len(self.items) == 1 else ""
        )

        self._icon_entry = entry.IconEntry(
            self, current_icon_id, exclude="status"
        )
        self._icon_sync = attributesync.AttributeSync(
            "icon_id",
            self._icon_entry,
            current_icon_id,
            self.items,
            command.EditIconCommand,
            entry.EVT_ICONENTRY,
            self.items[0].appearance_changed_event_type(),
        )
        self.add_entry(
            _("Icon"),
            self._icon_entry,
            flags=[None, wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_LEFT],
        )

    def entries(self):
        return {"firstEntry": self._icon_entry}

    def close(self):
        super().close()


class DatesPage(ScrolledPage):
    page_name = "dates"
    page_title = _("Dates")
    page_icon = "nuvola_apps_date"
    columns = 3  # label, datetime row, rest

    def __init__(self, the_task, parent, items_are_new, *args, **kwargs):
        self.__items_are_new = items_are_new
        super().__init__(the_task, parent, *args, **kwargs)

    def close(self):
        if len(self.items) == 1 and hasattr(self, "_status_label"):
            self.remove_observer(self._on_status_changed)
        if len(self.items) == 1:
            patterns.Publisher().remove_observer(
                self._on_domain_planned_duration_mode_changed
            )
            patterns.Publisher().remove_observer(
                self.__on_task_duration_domain_changed
            )
        super().close()

    def __on_planned_start_changed(self, value, edited):
        """AttributeSync callback for planned start date changes."""
        self.__task_field_changed("start", edited)

    def __on_due_date_changed(self, value, edited):
        """AttributeSync callback for due date changes."""
        self.__task_field_changed("due", edited)

    def __task_field_changed(self, source_field, edited):
        """The user's edit runs the logic flow; a change from elsewhere
        (undo, another window) only shows, the fields' states
        following (docs/DURATION_CALCULATIONS.md, 0.5)."""
        if not hasattr(self, "_current_planned_duration_mode"):
            return
        if edited:
            self.__sync_task_state(source_field=source_field)
        else:
            self.__update_field_states()

    def _on_domain_planned_duration_mode_changed(self, event):
        """Layer 2: Domain planned_duration_mode changed externally."""
        mode = self.items[0].planned_duration_mode()
        if mode == getattr(self, "_current_planned_duration_mode", None):
            return  # This editor's own change: its logic flow runs
        self._current_planned_duration_mode = mode
        self.__update_duration_mode_dropdown()
        self.__update_field_states()

    def __on_planned_duration_sync_callback(self, value, edited):
        """AttributeSync callback: duration committed or changed
        externally."""
        self.__task_field_changed("duration", edited)

    def __on_task_duration_domain_changed(self, event):
        """Domain duration changed: match the preset dropdown."""
        self.__update_preset_selection()

    def add_entries(self):
        self.add_status_entry()
        self.add_line()
        self.add_date_entries()
        self.add_line()
        self.add_reminder_entry()
        self.add_line()
        self.add_recurrence_entry()

    def add_status_entry(self):
        """Add a read-only status display showing icon, color, and
        status text."""
        if len(self.items) != 1:
            return  # Only show for single task editing

        # Read-only display, skipped in tab order
        self._status_panel = _DisplayPanel(self)
        sizer = wx.BoxSizer(wx.HORIZONTAL)

        self._status_icon = wx.StaticBitmap(self._status_panel)
        sizer.Add(self._status_icon, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)

        self._status_label = wx.StaticText(self._status_panel, label="")
        sizer.Add(self._status_label, 0, wx.ALIGN_CENTER_VERTICAL)

        self._status_panel.SetSizer(sizer)

        # Source explanation (gray text)
        self._status_source = wx.StaticText(self, label="")
        self._status_source.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )

        # 3 controls: label + panel + source
        self.add_entry(
            _("Status"),
            self._status_panel,
            self._status_source,
            flags=[
                None,
                wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_LEFT,
                wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_LEFT,
            ],
        )

        # Initial display
        self._update_status_display()

        # Subscribe to the status change event, fired by
        # compute_stored_status() when the status changes
        self.register_observer(
            self._on_status_changed,
            event_type=self.items[0].status_changed_event_type(),
            event_source=self.items[0],
        )

    def _on_status_changed(self, event):
        self._update_status_display()

    def _update_status_display(self):
        if not hasattr(self, "_status_label"):
            return
        the_task = self.items[0]
        # Use centralized computed_status(explain=True) for status and
        # source
        task_status, status_source = the_task.computed_status(explain=True)

        # Update icon: the status's, as the rows show it; none if set so
        icon_id = task_status.icon_id()
        bitmap = (
            icon_catalog.get_bitmap(icon_id, LIST_ICON_SIZE)
            if icon_id
            else wx.NullBitmap
        )
        if bitmap.IsOk() or not icon_id:
            self._status_icon.SetBitmap(bitmap)

        # Update text and foreground color only (no background painting)
        status_text = (
            task_status.plural_label.replace(" tasks", "")
            .replace("tasks", "")
            .strip()
        )
        self._status_label.SetLabel(status_text)
        self._status_label.SetForegroundColour(the_task.status_fg_color())

        # Update source explanation
        if hasattr(self, "_status_source"):
            self._status_source.SetLabel(status_source or _("Initializing..."))
            self._status_source.InvalidateBestSize()

        # Relayout panel and parent to accommodate new text sizes
        self._status_label.InvalidateBestSize()
        self._status_panel.Layout()
        self._status_panel.Fit()
        self.Layout()

    def add_date_entries(self):
        # Create panel for planned date section with table layout
        self._add_planned_date_section()
        self.add_line()
        self._add_actual_start_date_entry()
        self._add_completion_date_entry()

        # Now that all date entries exist, set initial enabled state
        if hasattr(self, "_current_planned_duration_mode"):
            self.__sync_task_state()

    def _add_planned_date_section(self):
        """Add the planned date section using the main grid (5 columns:
        label, checkbox, date, time, rest)."""
        # Row 1: Planned start date
        planned_start_date_time = (
            self.items[0].planned_start_date_time()
            if len(self.items) == 1
            else date.DateTime()
        )

        # value=None means no date set, value=datetime means date exists
        value = (
            planned_start_date_time
            if planned_start_date_time != date.DateTime()
            else None
        )

        self._planned_start_date_time_combo = widgets.DateTimeComboCtrl(
            self,
            value=value,
            suggested_value=task.Task.suggested_planned_start_date_time(),
            hour_choices=get_suggested_hour_choices,
            minute_choices=get_suggested_minute_choices,
        )
        # Use AttributeSync for automatic external update handling
        # Sync on EVT_VALUE_CHANGED - fires on checkbox toggle AND
        # date/time edits
        self._planned_start_date_time_sync = attributesync.AttributeSync(
            "planned_start_date_time",
            self._planned_start_date_time_combo,
            planned_start_date_time,
            self.items,
            command.EditPlannedStartDateTimeCommand,
            widgets.EVT_VALUE_CHANGED,
            self.items[0].planned_start_date_time_changed_event_type(),
            callback=self.__on_planned_start_changed,
        )
        # Rebuild dropdown when focus leaves this field
        self._planned_start_date_time_combo.Bind(
            wx.EVT_KILL_FOCUS, self.__on_duration_field_kill_focus
        )

        # Add planned start row: label | datetime row | (empty)
        self.add_entry(
            _("Planned start date"),
            self._planned_start_date_time_combo.create_row_panel(self),
            wx.StaticText(self, label=""),
        )

        # Get due date value early so we can determine the initial mode
        due_date_time = (
            self.items[0].due_date_time()
            if len(self.items) == 1
            else date.DateTime()
        )

        # Row 2: Planned duration
        planned_duration = (
            self.items[0].planned_duration()
            if len(self.items) == 1
            else date.TimeDelta()
        )

        total_seconds = int(planned_duration.total_seconds())
        days = total_seconds // 86400
        hours = (total_seconds % 86400) // 3600
        minutes = (total_seconds % 3600) // 60

        self._planned_duration_ctrl = widgets.MaskedDurationCtrl(
            self, days=days, hours=hours, minutes=minutes
        )
        # Rebuild dropdown when focus leaves this field
        self._planned_duration_ctrl.Bind(
            wx.EVT_KILL_FOCUS, self.__on_duration_field_kill_focus
        )

        # Layer 2: AttributeSync for duration (user edits -> command,
        # domain changes -> widget update). Callback triggers sync
        # cascade.
        self._planned_duration_sync = attributesync.AttributeSync(
            "planned_duration",
            self._planned_duration_ctrl,
            planned_duration,
            self.items,
            command.EditPlannedDurationCommand,
            widgets.EVT_VALUE_CHANGED,
            self.items[0].planned_duration_changed_event_type(),
            callback=self.__on_planned_duration_sync_callback,
        )

        # Subscribe to domain changes BEFORE __sync_task_state()
        # so that changes during init sync trigger UI updates.
        if len(self.items) == 1:
            patterns.Publisher().register_observer(
                self._on_domain_planned_duration_mode_changed,
                self.items[0].planned_duration_mode_changed_event_type(),
                event_source=self.items[0],
            )
            patterns.Publisher().register_observer(
                self.__on_task_duration_domain_changed,
                self.items[0].planned_duration_changed_event_type(),
                event_source=self.items[0],
            )

        # Presets dropdown
        self._duration_presets_choice = wx.Choice(self)
        self.__populate_duration_presets()
        self._duration_presets_choice.Bind(
            wx.EVT_CHOICE, self.__on_duration_preset_selected
        )
        # Rebuild mode dropdown when focus leaves preset dropdown
        self._duration_presets_choice.Bind(
            wx.EVT_KILL_FOCUS, self.__on_duration_field_kill_focus
        )

        self.register_observer(
            self.__on_presets_config_changed,
            event_type="feature.task_duration_presets",
        )

        # Mode dropdown: Automatic, Implicit, Adjust Due Date, Adjust
        # Start Date
        self._duration_mode_choices = [
            ("automatic", _("Automatic")),
            ("implicit", _("Implicit")),
            ("adjdue", _("Adjust Due Date")),
            ("adjstart", _("Adjust Start Date")),
        ]
        self._automatic_mode_disabled = False  # Track if Automatic is disabled
        self._duration_mode_choice = wx.Choice(self)
        for key, label in self._duration_mode_choices:
            self._duration_mode_choice.Append(label, key)
        self._duration_mode_choice.Bind(
            wx.EVT_CHOICE, self.__on_duration_mode_changed
        )

        # Get stored mode from task, default to "automatic"
        stored_mode = (
            self.items[0].planned_duration_mode()
            if len(self.items) == 1
            else "automatic"
        )
        # Convert old modes if needed (backward compatibility)
        if stored_mode not in ["automatic", "implicit", "adjdue", "adjstart"]:
            stored_mode = "automatic"
        self._current_planned_duration_mode = stored_mode

        # Set dropdown selection
        mode_index = 0
        for idx, (key, label) in enumerate(self._duration_mode_choices):
            if key == stored_mode:
                mode_index = idx
                break
        self._duration_mode_choice.SetSelection(mode_index)

        # Create panel for presets + mode in last column
        duration_rest_panel = wx.Panel(self)
        duration_rest_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self._duration_presets_choice.Reparent(duration_rest_panel)
        self._duration_mode_choice.Reparent(duration_rest_panel)
        duration_rest_sizer.Add(
            self._duration_presets_choice,
            0,
            wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            5,
        )
        duration_rest_sizer.Add(
            self._duration_mode_choice, 0, wx.ALIGN_CENTER_VERTICAL
        )
        duration_rest_panel.SetSizer(duration_rest_sizer)

        # Add duration row: label | duration | presets+mode
        # (left-aligned)
        self.add_entry(
            _("Planned duration"),
            self._planned_duration_ctrl,
            duration_rest_panel,
            flags=[
                None,
                wx.ALL | wx.ALIGN_RIGHT | wx.ALIGN_CENTER_VERTICAL,
                wx.ALIGN_LEFT | wx.ALIGN_CENTER_VERTICAL | wx.ALL,
            ],
        )

        # Row 3: Due date (value already retrieved above)

        # value=None means no date set, value=datetime means date exists
        value = due_date_time if due_date_time != date.DateTime() else None

        self._due_date_time_combo = widgets.DateTimeComboCtrl(
            self,
            value=value,
            suggested_value=task.Task.suggested_due_date_time(),
            hour_choices=get_suggested_hour_choices,
            minute_choices=get_suggested_minute_choices,
        )
        # Use AttributeSync for automatic external update handling
        # Sync on EVT_VALUE_CHANGED - fires on checkbox toggle AND
        # date/time edits
        self._due_date_time_sync = attributesync.AttributeSync(
            "due_date_time",
            self._due_date_time_combo,
            due_date_time,
            self.items,
            command.EditDueDateTimeCommand,
            widgets.EVT_VALUE_CHANGED,
            self.items[0].due_date_time_changed_event_type(),
            callback=self.__on_due_date_changed,
        )
        # Rebuild dropdown when focus leaves this field
        self._due_date_time_combo.Bind(
            wx.EVT_KILL_FOCUS, self.__on_duration_field_kill_focus
        )

        # Add due date row: label | datetime row | (empty)
        self.add_entry(
            _("Due date"),
            self._due_date_time_combo.create_row_panel(self),
            wx.StaticText(self, label=""),
        )

        # Update dropdown based on initial checkbox states, then apply
        # mode state
        self.__update_duration_mode_dropdown()
        self.__sync_task_state()
        self.__update_preset_selection()

    def _add_actual_start_date_entry(self):
        """Add actual start date entry using DateTimeComboCtrl."""
        actual_start_date_time = (
            self.items[0].actual_start_date_time()
            if len(self.items) == 1
            else date.DateTime()
        )

        # value=None means no date set, value=datetime means date exists
        value = (
            actual_start_date_time
            if actual_start_date_time != date.DateTime()
            else None
        )

        self._actual_start_date_time_combo = widgets.DateTimeComboCtrl(
            self,
            value=value,
            suggested_value=task.Task.suggested_actual_start_date_time(),
            hour_choices=get_suggested_hour_choices,
            minute_choices=get_suggested_minute_choices,
        )
        # Use AttributeSync for automatic external update handling
        # Sync on EVT_VALUE_CHANGED - fires on checkbox toggle AND
        # date/time edits
        self._actual_start_date_time_sync = attributesync.AttributeSync(
            "actual_start_date_time",
            self._actual_start_date_time_combo,
            actual_start_date_time,
            self.items,
            command.EditActualStartDateTimeCommand,
            widgets.EVT_VALUE_CHANGED,
            self.items[0].actual_start_date_time_changed_event_type(),
        )

        self.add_entry(
            _("Actual start date"),
            self._actual_start_date_time_combo.create_row_panel(self),
            wx.StaticText(self, label=""),
        )

    def _add_completion_date_entry(self):
        """Add completion date entry using DateTimeComboCtrl with
        AttributeSync."""
        completion_date_time = (
            self.items[0].completion_date_time()
            if len(self.items) == 1
            else date.DateTime()
        )

        # value=None means no date set, value=datetime means date exists
        value = (
            completion_date_time
            if completion_date_time != date.DateTime()
            else None
        )

        self._completion_date_time_combo = widgets.DateTimeComboCtrl(
            self,
            value=value,
            suggested_value=task.Task.suggested_completion_date_time(),
            hour_choices=get_suggested_hour_choices,
            minute_choices=get_suggested_minute_choices,
        )

        # Use AttributeSync for automatic external update handling
        # Sync on EVT_VALUE_CHANGED - fires on checkbox toggle AND
        # date/time edits
        self._completion_date_time_sync = attributesync.AttributeSync(
            "completion_date_time",
            self._completion_date_time_combo,
            completion_date_time,
            self.items,
            command.EditCompletionDateTimeCommand,
            widgets.EVT_VALUE_CHANGED,
            self.items[0].completion_date_time_changed_event_type(),
        )

        self.add_entry(
            _("Completion date"),
            self._completion_date_time_combo.create_row_panel(self),
            wx.StaticText(self, label=""),
        )

    def __populate_duration_presets(self):
        """Populate the duration presets dropdown from settings."""
        self._duration_presets_choice.Clear()
        self._duration_presets_choice.Append(
            _("Presets..."), None
        )  # Placeholder

        presets_str = settings.feature.task_duration_presets
        if presets_str:
            presets = []
            for minutes_str in presets_str.split(","):
                try:
                    val = int(minutes_str.strip())
                    if val > 0:  # Only add non-zero presets
                        presets.append(val)
                except ValueError:
                    pass

            for total_minutes in sorted(presets):
                label = self.__format_duration_preset(total_minutes)
                self._duration_presets_choice.Append(label, total_minutes)

        self._duration_presets_choice.Append(
            _("Reset to zero"), 0
        )  # Reset option (last)

        self._duration_presets_choice.SetSelection(0)

    def __update_preset_selection(self):
        """Update preset dropdown to match current duration value."""
        if not hasattr(self, "_planned_duration_ctrl"):
            return

        # Get current duration in total minutes
        duration = self._planned_duration_ctrl.get_duration()
        current_minutes = int(duration.total_seconds() // 60)

        # Search for matching preset (start at 1 to skip placeholder,
        # stop before last "Reset to zero")
        for i in range(1, self._duration_presets_choice.GetCount() - 1):
            preset_minutes = self._duration_presets_choice.GetClientData(i)
            if preset_minutes == current_minutes:
                self._duration_presets_choice.SetSelection(i)
                return

        # No match - reset to placeholder
        self._duration_presets_choice.SetSelection(0)

    def __format_duration_preset(self, total_minutes):
        """Format minutes as a readable duration string."""
        days = total_minutes // (24 * 60)
        hours = (total_minutes % (24 * 60)) // 60
        minutes = total_minutes % 60

        parts = []
        if days > 0:
            if days == 1:
                parts.append(_("1 day"))
            elif days == 7:
                parts.append(_("1 week"))
            elif days % 7 == 0:
                weeks = days // 7
                parts.append(_("%d weeks") % weeks)
            else:
                parts.append(_("%d days") % days)
        if hours > 0:
            if hours == 1:
                parts.append(_("1 hour"))
            else:
                parts.append(_("%d hours") % hours)
        if minutes > 0:
            if minutes == 1:
                parts.append(_("1 minute"))
            else:
                parts.append(_("%d minutes") % minutes)

        if not parts:
            return _("0 minutes")
        elif len(parts) == 1:
            return parts[0]
        elif len(parts) == 2:
            return _("%s and %s") % (parts[0], parts[1])
        else:
            return _("%s, %s and %s") % (parts[0], parts[1], parts[2])

    def __on_presets_config_changed(self, event=None):
        """Called when duration presets change in preferences."""
        self.__populate_duration_presets()

    def __on_duration_preset_selected(self, event):
        """Handle preset selection from dropdown.

        Presets route through duration change - fire command only,
        then the change event handles widget update, preset alignment,
        and sync. Same pattern as effort presets."""
        selection = self._duration_presets_choice.GetSelection()
        if selection == 0:  # Placeholder selected
            return

        total_minutes = self._duration_presets_choice.GetClientData(selection)
        if total_minutes is None:
            return

        new_duration = date.TimeDelta(minutes=total_minutes)

        # set_duration -> EVT_VALUE_CHANGED -> AttributeSync -> command
        # -> change event -> preset update
        self._planned_duration_ctrl.set_duration(new_duration)

    def __on_duration_field_kill_focus(self, event):
        """Rebuild mode dropdown on focus loss."""
        self.__update_duration_mode_dropdown()
        event.Skip()

    # --- Existence checks: read from widgets (domain-synced by Layer 2)
    # ---

    def __sync_task_state(self, source_field=None, depth=0):
        """Sync duration state based on Logic Flow.

        See docs/DURATION_CALCULATIONS.md "Logic Flow" section.

        Args:
            source_field: Which field triggered this sync (section 0.1):
                       - 'start': User explicitly changed Start-Date
                         (0.1.1)
                       - 'due': User explicitly changed Due-Date (0.1.2)
                       - 'duration': User explicitly changed Duration
                         (0.1.3)
                       - None: Init or recursive loop call
            depth: Recursion depth (section 0.3). Starts at 0.
        """
        # 0.4 Sync-mode guard - flag on domain SSOT, shared across
        # windows
        task = self.items[0]
        if getattr(task, "_duration_sync_in_progress", False):
            return

        # 0.3 Recursive safety
        # 0.3.4 Depth > 1 should never occur, log error, exit
        if depth > 1:
            log_step(
                "ERROR: __sync_task_state depth > 1 (%d), exiting" % depth,
                prefix="SYNC",
            )
            return
        # 0.3.3 depth == 1 should never receive a user action, log
        # error, continue
        if depth == 1 and source_field is not None:
            log_step(
                "ERROR: __sync_task_state depth==1 received "
                "source_field=%s, expected None" % source_field,
                prefix="SYNC",
            )

        # Read current widget state once - no step in a single pass
        # depends on values changed by a prior step in the same pass.
        mode = self._current_planned_duration_mode
        start = self._planned_start_date_time_combo.GetDateTime()
        due = self._due_date_time_combo.GetDateTime()
        duration = self._planned_duration_ctrl.get_duration()

        if mode == "automatic":
            # 1.1 Note: Mode changes away never come back here
            # 1.2 If Start-Date exists, Then set Adj-Due mode, Loop
            if start is not None:
                self.__set_duration_mode("adjdue")
                return self.__sync_task_state(None, depth=depth + 1)  # 0.3.2
            # 1.3 If Due-Date exists, Then set Adj-Start mode, Loop
            if due is not None:
                self.__set_duration_mode("adjstart")
                return self.__sync_task_state(None, depth=depth + 1)  # 0.3.2

        elif mode == "adjdue":
            # 2.1 Note: Mode changes away never come back here
            # 2.2 Activate Start-Date, If not Unset-Action [Ref2, 0.1.1]
            if source_field != "start" and start is None:
                self._planned_start_date_time_combo.activate_value()
            # 2.3 Activate Due-Date (Read-Only) [Ref2]
            #     On first entry (source_field=None), adj if due doesn't
            #     exist yet.
            if due is None and start is not None and duration is not None:
                self._due_date_time_combo.activate_value(start + duration)
            # 2.4 Disable Automatic mode option in dropdown [Ref1]
            #     (handled by __update_duration_mode_dropdown on focus
            #     loss)
            # 2.5 If Duration changed, Then adj Due-Date
            if (
                source_field == "duration"
                and start is not None
                and duration is not None
            ):
                self._due_date_time_combo.activate_value(start + duration)
            # 2.6 If Start-Date Unset-Action, Then
            if source_field == "start" and start is None:
                # 2.6.1 Set Sync-Mode [0.4]
                task._duration_sync_in_progress = True
                try:
                    # 2.6.2 Deactivate Due-Date
                    self._due_date_time_combo.deactivate_value()
                    # 2.6.3 Reactivate Automatic mode option in dropdown
                    #        (handled by __update_duration_mode_dropdown
                    #        on focus loss)
                    # 2.6.4 Set Automatic mode
                    self.__set_duration_mode("automatic")
                finally:
                    # 2.6.5 Unset Sync-Mode
                    task._duration_sync_in_progress = False
                # 2.6.6 Loop
                return self.__sync_task_state(None, depth=depth + 1)  # 0.3.2
            # 2.7 If Start-Date changed, Then adj Due-Date
            if (
                source_field == "start"
                and start is not None
                and duration is not None
            ):
                self._due_date_time_combo.activate_value(start + duration)

        elif mode == "adjstart":
            # 3.1 Note: Mode changes away never come back here
            # 3.2 Activate Due-Date, If not Unset-Action [Ref2, 0.1.2]
            if source_field != "due" and due is None:
                self._due_date_time_combo.activate_value()
            # 3.3 Activate Start-Date (Read-Only) [Ref2]
            #     On first entry (source_field=None), adj if start
            #     doesn't exist.
            if start is None and due is not None and duration is not None:
                self._planned_start_date_time_combo.activate_value(
                    due - duration
                )
            # 3.4 Disable Automatic mode option in dropdown [Ref1]
            #     (handled by __update_duration_mode_dropdown on focus
            #     loss)
            # 3.5 If Duration changed, Then adj Start-Date
            if (
                source_field == "duration"
                and due is not None
                and duration is not None
            ):
                self._planned_start_date_time_combo.activate_value(
                    due - duration
                )
            # 3.6 If Due-Date Unset-Action, Then
            if source_field == "due" and due is None:
                # 3.6.1 Set Sync-Mode [0.4]
                task._duration_sync_in_progress = True
                try:
                    # 3.6.2 Deactivate Start-Date
                    self._planned_start_date_time_combo.deactivate_value()
                    # 3.6.3 Reactivate Automatic mode option in dropdown
                    #        (handled by __update_duration_mode_dropdown
                    #        on focus loss)
                    # 3.6.4 Set Automatic mode
                    self.__set_duration_mode("automatic")
                finally:
                    # 3.6.5 Unset Sync-Mode
                    task._duration_sync_in_progress = False
                # 3.6.6 Loop
                return self.__sync_task_state(None, depth=depth + 1)  # 0.3.2
            # 3.7 If Due-Date changed, Then adj Start-Date
            if (
                source_field == "due"
                and due is not None
                and duration is not None
            ):
                self._planned_start_date_time_combo.activate_value(
                    due - duration
                )

        elif mode == "implicit":
            # 4.1 Note: Mode changes away never come back here
            # 4.2 Disable Automatic mode option in dropdown [Ref1]
            #     (handled by __update_duration_mode_dropdown on focus
            #     loss)
            # 4.3 If Start-Date exists
            if start is not None:
                # 4.3.1 If Due-Date exists
                if due is not None:
                    # 4.3.1.1 Enable Duration (Read-Only)
                    # 4.3.1.2 Adj Duration (duration = due - start)
                    new_duration = (
                        due - start
                    )  # 4.3.1.3 Negative Durations permitted
                    self._planned_duration_ctrl.set_duration(
                        date.TimeDelta(
                            days=new_duration.days,
                            seconds=new_duration.seconds,
                        )
                    )
                # 4.3.2 If Due-Date Unset-Action, Then disable Duration
                #        -- handled by __update_field_states
            # 4.4 If Start-Date Unset-Action, Then disable Duration
            #     -- handled by __update_field_states

        # 5. Update Field States (See: UI Field States section)
        self.__update_field_states()

    def __update_field_states(self):
        """Set field states per UI Field States table in
        DURATION_CALCULATIONS.md."""
        mode = self._current_planned_duration_mode
        start = self._planned_start_date_time_combo.GetDateTime()
        due = self._due_date_time_combo.GetDateTime()

        if mode == "automatic":
            # Automatic | Editable | Editable | Editable
            self._planned_start_date_time_combo.SetEditable()
            self._planned_duration_ctrl.Enable(True)
            self._planned_duration_ctrl.SetReadOnly(False)
            self._due_date_time_combo.SetEditable()

        elif mode == "adjdue":
            # Adjust Due | Editable | Editable | Read-only
            if start is None:
                log_step(
                    "WARNING: adjdue mode but Start-Date does not exist",
                    prefix="DURATION",
                )
            if due is None:
                log_step(
                    "WARNING: adjdue mode but Due-Date does not exist",
                    prefix="DURATION",
                )
            self._planned_start_date_time_combo.SetEditable()
            self._planned_duration_ctrl.Enable(True)
            self._planned_duration_ctrl.SetReadOnly(False)
            self._due_date_time_combo.SetReadOnly()

        elif mode == "adjstart":
            # Adjust Start | Read-only | Editable | Editable
            if start is None:
                log_step(
                    "WARNING: adjstart mode but Start-Date does not exist",
                    prefix="DURATION",
                )
            if due is None:
                log_step(
                    "WARNING: adjstart mode but Due-Date does not exist",
                    prefix="DURATION",
                )
            self._planned_start_date_time_combo.SetReadOnly()
            self._planned_duration_ctrl.Enable(True)
            self._planned_duration_ctrl.SetReadOnly(False)
            self._due_date_time_combo.SetEditable()

        elif mode == "implicit":
            # Start and Due always Editable
            self._planned_start_date_time_combo.SetEditable()
            self._due_date_time_combo.SetEditable()
            if start is not None and due is not None:
                # Both dates exist: Duration Read-only
                self._planned_duration_ctrl.Enable(True)
                self._planned_duration_ctrl.SetReadOnly(True)
            else:
                # One or both dates missing: Duration Disabled
                self._planned_duration_ctrl.Enable(False)

        # Presets enabled in all modes except Implicit (per UI Field
        # States table)
        self._duration_presets_choice.Enable(mode != "implicit")

    def __set_duration_mode(self, new_mode):
        """Set the duration mode and update dropdown."""
        if new_mode == self._current_planned_duration_mode:
            return
        self._current_planned_duration_mode = new_mode
        # Update dropdown to reflect available choices and selection
        self.__update_duration_mode_dropdown()
        # Save mode change
        cmd = command.EditPlannedDurationModeCommand(
            items=self.items, new_value=new_mode
        )
        cmd.do()

    def __strikethrough(self, text):
        """Apply Unicode strikethrough effect using combining character
        U+0336."""
        return "".join(char + "\u0336" for char in text)

    def __update_duration_mode_dropdown(self):
        """Update the duration mode dropdown based on current mode.

        See docs/DURATION_CALCULATIONS.md "Calculation Mode Dropdown
        Build Logic".
        Rule: If current mode is Automatic, enable Automatic option;
        otherwise disable it."""
        self._automatic_mode_disabled = (
            self._current_planned_duration_mode != "automatic"
        )

        # Rebuild dropdown with updated labels
        self._duration_mode_choice.Clear()
        for key, label in self._duration_mode_choices:
            if key == "automatic" and self._automatic_mode_disabled:
                # Show as disabled with strikethrough
                label = self.__strikethrough(_("Automatic"))
            self._duration_mode_choice.Append(label, key)

        # Set selection to current mode
        for idx, (key, label) in enumerate(self._duration_mode_choices):
            if key == self._current_planned_duration_mode:
                self._duration_mode_choice.SetSelection(idx)
                return

        self._duration_mode_choice.SetSelection(0)

    def __on_duration_mode_changed(self, event):
        """Handle manual mode dropdown change."""
        selection = self._duration_mode_choice.GetSelection()
        new_mode = self._duration_mode_choice.GetClientData(selection)

        # Prevent selecting disabled Automatic mode (both dates checked)
        if new_mode == "automatic" and getattr(
            self, "_automatic_mode_disabled", False
        ):
            self.__update_duration_mode_dropdown()  # Revert visual
            return

        # Set the mode (if different) - __sync_task_state will handle
        # any forcing
        if new_mode != self._current_planned_duration_mode:
            self._current_planned_duration_mode = new_mode
            cmd = command.EditPlannedDurationModeCommand(
                items=self.items, new_value=new_mode
            )
            cmd.do()

        # Sync state - handles mode forcing per Decision Tree and field
        # states
        self.__sync_task_state()

        # Always update dropdown to show actual mode (may differ from
        # selection)
        self.__update_duration_mode_dropdown()

    def add_reminder_entry(self):
        """Add reminder entry using DateTimeComboCtrl."""
        reminder_date_time = (
            self.items[0].reminder()
            if len(self.items) == 1
            else date.DateTime()
        )

        # value=None means no date set, value=datetime means date exists
        value = (
            reminder_date_time
            if reminder_date_time != date.DateTime()
            else None
        )

        self._reminder_date_time_combo = widgets.DateTimeComboCtrl(
            self,
            value=value,
            suggested_value=task.Task.suggested_reminder_date_time(),
            hour_choices=get_suggested_hour_choices,
            minute_choices=get_suggested_minute_choices,
        )
        # Use AttributeSync for automatic external update handling
        # Sync on EVT_VALUE_CHANGED - fires on checkbox toggle AND
        # date/time edits
        self._reminder_date_time_sync = attributesync.AttributeSync(
            "reminder",
            self._reminder_date_time_combo,
            reminder_date_time,
            self.items,
            command.EditReminderDateTimeCommand,
            widgets.EVT_VALUE_CHANGED,
            self.items[0].reminder_changed_event_type(),
        )

        self.add_entry(
            _("Reminder"),
            self._reminder_date_time_combo.create_row_panel(self),
            wx.StaticText(self, label=""),
        )

    def add_recurrence_entry(self):
        current_recurrence = (
            self.items[0].recurrence()
            if len(self.items) == 1
            else date.Recurrence()
        )
        self._recurrence_entry = entry.RecurrenceEntry(
            self, current_recurrence
        )
        self._recurrence_sync = attributesync.AttributeSync(
            "recurrence",
            self._recurrence_entry,
            current_recurrence,
            self.items,
            command.EditRecurrenceCommand,
            entry.EVT_RECURRENCEENTRY,
            self.items[0].recurrence_changed_event_type(),
        )
        # Place each recurrence sub-panel as its own grid row.
        # "Recurrence" label on the first row; empty label on the rest.
        recurrence_flags = [
            None,
            wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_LEFT | wx.EXPAND,
        ]
        panels = self._recurrence_entry.get_sub_panels()
        for i, panel in enumerate(panels):
            panel.Reparent(self)
            self.add_entry(
                _("Recurrence") if i == 0 else "",
                panel,
                flags=recurrence_flags,
            )

    def entries(self):
        # For DateTimeComboCtrl controls, return the date control as the
        # focusable widget
        return {
            "firstEntry": self._planned_start_date_time_combo.get_date_ctrl(),
            "plannedStartDateTime": (
                self._planned_start_date_time_combo.get_date_ctrl()
            ),
            "dueDateTime": self._due_date_time_combo.get_date_ctrl(),
            "actualStartDateTime": (
                self._actual_start_date_time_combo.get_date_ctrl()
            ),
            "completionDateTime": (
                self._completion_date_time_combo.get_date_ctrl()
            ),
            "timeLeft": self._due_date_time_combo.get_date_ctrl(),
            "reminder": self._reminder_date_time_combo.get_date_ctrl(),
            "recurrence": self._recurrence_entry,
        }


class ProgressPage(Page):
    page_name = "progress"
    page_title = _("Progress")
    page_icon = "nuvola_actions_go-last"

    def add_entries(self):
        self.add_progress_entry()
        self.add_behavior_entry()

    def add_progress_entry(self):
        current_percentage_complete = (
            self.items[0].percentage_complete()
            if len(self.items) == 1
            else self.average_percentage_complete(self.items)
        )
        self._percentage_complete_entry = entry.PercentageEntry(
            self, current_percentage_complete
        )
        self._percentage_complete_sync = attributesync.AttributeSync(
            "percentage_complete",
            self._percentage_complete_entry,
            current_percentage_complete,
            self.items,
            command.EditPercentageCompleteCommand,
            entry.EVT_PERCENTAGEENTRY,
            self.items[0].percentage_complete_changed_event_type(),
        )
        self.add_entry(
            _("Percentage complete"),
            self._percentage_complete_entry,
            flags=[None, wx.EXPAND],
        )

    @staticmethod
    def average_percentage_complete(items):
        return (
            sum([item.percentage_complete() for item in items])
            // float(len(items))
            if items
            else 0
        )

    def add_behavior_entry(self):
        choices = [
            (None, _("Use application-wide setting")),
            (False, _("No")),
            (True, _("Yes")),
        ]
        current_choice = (
            self.items[0].should_mark_completed_when_all_children_completed()
            if len(self.items) == 1
            else None
        )
        self._should_mark_completed_entry = entry.ChoiceEntry(
            self, choices, current_choice
        )
        self._should_mark_completed_sync = attributesync.AttributeSync(
            "should_mark_completed_when_all_children_completed",
            self._should_mark_completed_entry,
            current_choice,
            self.items,
            command.EditShouldMarkCompletedCommand,
            entry.EVT_CHOICEENTRY,
            task.Task.should_mark_completed_when_all_children_completed_changed_event_type(),
        )
        self.add_entry(
            _("Mark task completed when all children are completed?"),
            self._should_mark_completed_entry,
            flags=[None, wx.EXPAND],
        )

    def entries(self):
        return {
            "firstEntry": self._percentage_complete_entry,
            "percentageComplete": self._percentage_complete_entry,
        }


class BudgetPage(ScrolledPage):
    page_name = "budget"
    page_title = _("Budget")
    page_icon = "nuvola_apps_accessories-calculator"

    def navigate_book(self, forward):
        self.GetParent().navigate_book(forward)

    def add_entries(self):
        self.add_budget_entries()
        self.add_line()
        self.add_revenue_entries()
        self.observe_tracking()

    def add_budget_entries(self):
        self.add_budget_entry()
        if len(self.items) == 1:
            self.add_time_spent_entry()
            self.add_budget_left_entry()

    def add_budget_entry(self):
        current_budget = (
            self.items[0].budget()
            if len(self.items) == 1
            else date.TimeDelta()
        )
        self._budget_entry = widgets.MaskedDurationCtrl(
            self, show_seconds=True
        )
        self._budget_entry.set_duration(current_budget)
        self._budget_sync = attributesync.AttributeSync(
            "budget",
            self._budget_entry,
            current_budget,
            self.items,
            command.EditBudgetCommand,
            widgets.EVT_VALUE_CHANGED,
            self.items[0].budget_changed_event_type(),
        )
        self.add_entry(_("Budget"), self._budget_entry, flags=[None, wx.ALL])

    def add_time_spent_entry(self):
        assert len(self.items) == 1
        self._time_spent_entry = widgets.MaskedDurationCtrl(
            self, show_seconds=True
        )
        self._time_spent_entry.set_duration(self.items[0].time_spent())
        self._time_spent_entry.SetReadOnly(True)
        self.add_entry(
            _("Time spent"),
            self._time_spent_entry,
            flags=[None, wx.ALL],
        )
        self.register_observer(
            self.on_time_spent_changed,
            event_type=self.items[0].time_spent_changed_event_type(),
            event_source=self.items[0],
        )

    def on_time_spent_changed(self, event=None):
        self._time_spent_entry.set_duration(self.items[0].time_spent())

    def add_budget_left_entry(self):
        assert len(self.items) == 1
        self._budget_left_entry = widgets.MaskedDurationCtrl(
            self, show_seconds=True
        )
        self._budget_left_entry.set_duration(self.items[0].budget_left())
        self._budget_left_entry.SetReadOnly(True)
        self.add_entry(
            _("Budget left"),
            self._budget_left_entry,
            flags=[None, wx.ALL],
        )
        self.register_observer(
            self.on_budget_left_changed,
            event_type=self.items[0].budget_left_changed_event_type(),
            event_source=self.items[0],
        )

    def on_budget_left_changed(self, event=None):
        self._budget_left_entry.set_duration(self.items[0].budget_left())

    def add_revenue_entries(self):
        self.add_hourly_fee_entry()
        self.add_fixed_fee_entry()
        if len(self.items) == 1:
            self.add_revenue_entry()

    def add_hourly_fee_entry(self):
        current_hourly_fee = (
            self.items[0].hourly_fee() if len(self.items) == 1 else 0
        )
        self._hourly_fee_entry = entry.AmountEntry(self, current_hourly_fee)
        self._hourly_fee_sync = attributesync.AttributeSync(
            "hourly_fee",
            self._hourly_fee_entry,
            current_hourly_fee,
            self.items,
            command.EditHourlyFeeCommand,
            widgets.EVT_VALUE_CHANGED,
            self.items[0].hourly_fee_changed_event_type(),
        )
        self.add_entry(
            _("Hourly fee"),
            self._hourly_fee_entry,
            flags=[None, wx.ALL],
        )

    def add_fixed_fee_entry(self):
        current_fixed_fee = (
            self.items[0].fixed_fee() if len(self.items) == 1 else 0
        )
        self._fixed_fee_entry = entry.AmountEntry(self, current_fixed_fee)
        self._fixed_fee_sync = attributesync.AttributeSync(
            "fixed_fee",
            self._fixed_fee_entry,
            current_fixed_fee,
            self.items,
            command.EditFixedFeeCommand,
            widgets.EVT_VALUE_CHANGED,
            self.items[0].fixed_fee_changed_event_type(),
        )
        self.add_entry(
            _("Fixed fee"), self._fixed_fee_entry, flags=[None, wx.ALL]
        )

    def add_revenue_entry(self):
        assert len(self.items) == 1
        revenue = self.items[0].revenue()
        self._revenue_entry = entry.AmountEntry(self, revenue, readonly=True)
        self.add_entry(_("Revenue"), self._revenue_entry, flags=[None, wx.ALL])
        self.register_observer(
            self.on_revenue_changed,
            event_type=self.items[0].revenue_changed_event_type(),
            event_source=self.items[0],
        )

    def on_revenue_changed(self, event=None):
        revenue = self.items[0].revenue()
        if revenue != self._revenue_entry.GetValue():
            self._revenue_entry.SetValue(revenue)

    def observe_tracking(self):
        if len(self.items) != 1:
            return
        item = self.items[0]
        self.register_observer(
            self.on_tracking_changed,
            event_type=item.tracking_changed_event_type(),
            event_source=item,
        )
        self.on_tracking_changed()

    def on_tracking_changed(self, event=None):
        # Tracked by any of its efforts: several can run at once
        if self.items[0].is_being_tracked():
            self._start_clock()
        else:
            self._stop_clock()

    def _start_clock(self):
        if not getattr(self, "_clock_running", False):
            self.register_observer(
                self._on_timer_second, event_type="timer.second"
            )
            self._clock_running = True

    def _stop_clock(self):
        if getattr(self, "_clock_running", False):
            self.remove_observer(
                self._on_timer_second, event_type="timer.second"
            )
            self._clock_running = False

    def _on_timer_second(self, event):
        """Handle second tick from global timer."""
        self.on_every_second()

    def on_every_second(self):
        self.on_time_spent_changed()
        self.on_budget_left_changed()
        self.on_revenue_changed()

    def close(self):
        self._stop_clock()
        super().close()

    def entries(self):
        result = {
            "firstEntry": self._budget_entry,
            "budget": self._budget_entry,
            "hourlyFee": self._hourly_fee_entry,
            "fixedFee": self._fixed_fee_entry,
        }
        if len(self.items) == 1:
            result["budgetLeft"] = self._budget_left_entry
            result["revenue"] = self._revenue_entry
        return result


class PageWithViewer(Page):
    columns = 1

    def __init__(
        self, items, parent, task_file, settings_section, *args, **kwargs
    ):
        self.__task_file = task_file
        self.__settings_section = settings_section
        super().__init__(items, parent, *args, **kwargs)

    def add_entries(self):
        self.viewer = self.create_viewer(
            self.__task_file, self.__settings_section
        )
        self.add_entry(self.viewer, growable=True, flags=[wx.EXPAND])

    def create_viewer(self, task_file, settings_section):
        raise NotImplementedError

    def close(self):
        # Clean up the viewer immediately now that the SearchCtrl timer
        # cleanup is properly implemented (see
        # PYTHON3_MIGRATION_NOTES.md)
        if hasattr(self, "viewer"):
            self.viewer.detach()
            del self.viewer
        super().close()


class LocalEffortViewer(viewer.EffortViewer):
    """The editor shows all the efforts of the task and its subtasks,
    as it shows all its notes and attachments: the category filter is
    the main window's (docs/EFFORTS.md, Filters)."""

    def is_filterable(self):
        return False


class EffortPage(PageWithViewer):
    page_name = "effort"
    page_title = _("Effort")
    page_icon = "nuvola_apps_clock"

    def create_viewer(self, task_file, settings_section):
        return LocalEffortViewer(
            self,
            task_file,
            settings_section=settings_section,
            use_separate_settings_section=False,
            tasks_to_show_effort_for=task.TaskList(self.items),
        )

    def entries(self):
        if hasattr(self, "viewer"):
            return {"firstEntry": self.viewer, "timeSpent": self.viewer}
        return dict()


class LocalCategoryViewer(viewer.BaseCategoryViewer):
    def __init__(self, items, *args, **kwargs):
        self.__items = items
        super().__init__(*args, **kwargs)
        for item in self.domain_objects_to_view():
            item.expand(context=self.settings_section(), notify=False)

    def get_is_item_checked(self, category):
        items_with_category = sum(
            1 for item in self.__items if category in item.categories()
        )
        if items_with_category == 0:
            return False  # No items have category
        elif items_with_category == len(self.__items):
            return True  # All items have category
        else:
            return None  # Mixed state

    def on_check(self, event, final):
        """Here we keep track of the items checked by the user so that
        these items remain checked when refreshing the viewer."""
        if final:
            category = self.widget.GetItemPyData(event.GetItem())
            command.ToggleCategoryCommand(
                None, self.__items, category=category
            ).do()

    def check_all_categories(self):
        """Assign all categories to the items being edited."""
        self.__link_all_categories(link=True)

    def uncheck_all_categories(self):
        """Remove all categories from the items being edited."""
        self.__link_all_categories(link=False)

    def __link_all_categories(self, link):
        # Both sides, undoable, as a single check does: the file stores
        # the category's side
        command.LinkCategoriesCommand(
            None,
            self.__items,
            categories=list(self.presentation()),
            link=link,
        ).do()
        self.widget.refresh_all_check_states()

    def create_action_toolbar_ui_commands(self):
        """UI commands for check/uncheck all in the edit task categories
        tab."""
        return (
            uicommand.CategoryCheckAll(viewer=self),
            uicommand.CategoryUncheckAll(viewer=self),
        )

    def create_category_popup_menu(self):
        return super().create_category_popup_menu(True)


class CategoriesPage(PageWithViewer):
    page_name = "categories"
    page_title = _("Categories")
    page_icon = "nuvola_places_folder-downloads"

    def __init__(self, *args, **kwargs):
        self.__realized = False
        super().__init__(*args, **kwargs)

    def add_entries(self):
        pass

    def selected(self):
        if not self.__realized:
            self.__realized = True
            super().add_entries()
            self.fit()

    def create_viewer(self, task_file, settings_section):
        for item in self.items:
            for event_type in (
                item.category_added_event_type(),
                item.category_removed_event_type(),
            ):
                self.register_observer(
                    self.on_category_changed,
                    event_type=event_type,
                    event_source=item,
                )
        return LocalCategoryViewer(
            self.items,
            self,
            task_file,
            settings_section=settings_section,
            use_separate_settings_section=False,
        )

    def on_category_changed(self, event):
        self.viewer.refresh_items(*event.values())

    def entries(self):
        # Always include "categories" key so set_focus() can find
        # this page before it's realized. The actual viewer is used
        # if available.
        if self.__realized and hasattr(self, "viewer"):
            return {"firstEntry": self.viewer, "categories": self.viewer}
        return {"firstEntry": self, "categories": self}


class LocalAttachmentViewer(viewer.AttachmentViewer):
    def __init__(self, *args, **kwargs):
        self.attachment_owner = kwargs.pop("owner")
        attachments = attachment.AttachmentList(
            self.attachment_owner.attachments()
        )
        super().__init__(attachments_to_show=attachments, *args, **kwargs)

    def new_item_command(self, *args, **kwargs):
        return command.AddAttachmentCommand(
            None, [self.attachment_owner], *args, **kwargs
        )

    def delete_item_command(self):
        return command.RemoveAttachmentCommand(
            None, [self.attachment_owner], attachments=self.curselection()
        )

    def cut_item_command(self):
        return command.CutAttachmentCommand(
            None, [self.attachment_owner], attachments=self.curselection()
        )

    def paste_item_command(self):
        """Paste attachments from clipboard to this task's
        attachments."""
        from taskcoachlib.command.clipboard import Clipboard

        return command.AddAttachmentCommand(
            None,
            [self.attachment_owner],
            attachments=Clipboard().items_to_paste(),
        )


class AttachmentsPage(PageWithViewer):
    page_name = "attachments"
    page_title = _("Attachments")
    page_icon = "nuvola_status_mail-attachment"

    def create_viewer(self, task_file, settings_section):
        assert len(self.items) == 1
        item = self.items[0]
        self.register_observer(
            self.on_attachments_changed,
            event_type=item.attachments_changed_event_type(),
            event_source=item,
        )
        return LocalAttachmentViewer(
            self,
            task_file,
            settings_section=settings_section,
            use_separate_settings_section=False,
            owner=item,
        )

    def on_attachments_changed(self, event):
        self.viewer.domain_objects_to_view().clear()
        self.viewer.domain_objects_to_view().extend(
            self.items[0].attachments()
        )

    def entries(self):
        if hasattr(self, "viewer"):
            return {"firstEntry": self.viewer, "attachments": self.viewer}
        return dict()


class LocalNoteViewer(viewer.BaseNoteViewer):
    def __init__(self, *args, **kwargs):
        self.__note_owner = kwargs.pop("owner")
        notes = note.NoteContainer(self.__note_owner.notes())
        super().__init__(notes_to_show=notes, *args, **kwargs)

    def new_item_command(self, *args, **kwargs):
        return command.AddNoteCommand(None, [self.__note_owner])

    def new_sub_item_command(self):
        return command.AddSubNoteCommand(
            None, self.curselection(), owner=self.__note_owner
        )

    def delete_item_command(self):
        return command.RemoveNoteCommand(
            None, [self.__note_owner], notes=self.curselection()
        )

    def _expand_note_and_children(self, a_note):
        """Recursively expand a note and all its children in this
        viewer."""
        context = self.settings_section()
        a_note.expand(True, context=context, notify=False)
        for child in a_note.children():
            self._expand_note_and_children(child)

    def paste_item_command(self):
        """Paste notes from clipboard to this task's notes as top-level
        notes, even if they come from a nested location (the command
        sets their parent, undoably)."""
        from taskcoachlib.command.clipboard import Clipboard

        pasted = Clipboard().items_to_paste()
        # Expand all pasted notes so children are visible
        for n in pasted:
            self._expand_note_and_children(n)
        # One owner per note: the command pairs them
        owners = [self.__note_owner] * len(pasted)
        return command.AddNoteCommand(None, owners, notes=pasted)

    def paste_as_sub_item_command(self):
        """Paste notes as subnotes of the selected note.

        Uses AddSubNoteCommand which properly adds notes as children
        only, not to the owner's notes list (which would cause
        duplicates)."""
        selected = self.curselection()
        if not selected:
            return None
        parent_note = selected[0]
        from taskcoachlib.command.clipboard import Clipboard

        pasted = Clipboard().items_to_paste()
        # The command sets their parent; expand all pasted notes so
        # children are visible
        for n in pasted:
            self._expand_note_and_children(n)
        # Also expand the parent note so the pasted subnotes are visible
        parent_note.expand(True, context=self.settings_section(), notify=False)
        # One parent per note: AddSubNoteCommand pairs them
        parents = [parent_note] * len(pasted)
        return command.AddSubNoteCommand(
            None, parents, owner=self.__note_owner, notes=pasted
        )


class NotesPage(PageWithViewer):
    page_name = "notes"
    page_title = _("Notes")
    page_icon = "nuvola_apps_knotes"

    def create_viewer(self, task_file, settings_section):
        assert len(self.items) == 1
        item = self.items[0]
        self.register_observer(
            self.on_notes_changed,
            event_type=item.notes_changed_event_type(),
            event_source=item,
        )
        return LocalNoteViewer(
            self,
            task_file,
            settings_section=settings_section,
            use_separate_settings_section=False,
            owner=item,
        )

    def on_notes_changed(self, event):
        self.viewer.domain_objects_to_view().clear()
        self.viewer.domain_objects_to_view().extend(self.items[0].notes())

    def entries(self):
        if hasattr(self, "viewer"):
            return {"firstEntry": self.viewer, "notes": self.viewer}
        return dict()


class LocalPrerequisiteViewer(viewer.CheckableTaskViewer):
    def __init__(self, items, *args, **kwargs):
        self.__items = items
        super().__init__(*args, **kwargs)

    def get_is_item_checked(self, item):
        return item in self.__items[0].prerequisites()

    def get_is_item_checkable(self, item):
        return item not in self.__items

    def on_check(self, event, final):
        item = self.widget.GetItemPyData(event.GetItem())
        is_checked = event.GetItem().IsChecked()
        if is_checked != self.get_is_item_checked(item):
            checked, unchecked = ([item], []) if is_checked else ([], [item])
            command.TogglePrerequisiteCommand(
                None,
                self.__items,
                checked_prerequisites=checked,
                unchecked_prerequisites=unchecked,
            ).do()


class PrerequisitesPage(PageWithViewer):
    page_name = "prerequisites"
    page_title = _("Prerequisites")
    page_icon = "nuvola_apps_ksysv"

    def __init__(self, *args, **kwargs):
        self.__realized = False
        super().__init__(*args, **kwargs)

    def add_entries(self):
        pass

    def selected(self):
        if not self.__realized:
            self.__realized = True
            super().add_entries()
            self.fit()

    def create_viewer(self, task_file, settings_section):
        assert len(self.items) == 1
        patterns.Publisher().register_observer(
            self.on_prerequisites_changed,
            self.items[0].prerequisites_changed_event_type(),
            event_source=self.items[0],
        )
        return LocalPrerequisiteViewer(
            self.items,
            self,
            task_file,
            settings_section=settings_section,
            use_separate_settings_section=False,
        )

    def on_prerequisites_changed(self, event):
        self.viewer.refresh_items(*self.items[0].prerequisites())

    def close(self):
        patterns.Publisher().remove_observer(self.on_prerequisites_changed)
        super().close()

    def entries(self):
        if self.__realized and hasattr(self, "viewer"):
            return {
                "firstEntry": self.viewer,
                "prerequisites": self.viewer,
                "dependencies": self.viewer,
            }
        return dict()


class PathPage(ScrolledPage):
    """Page that displays the hierarchical path (nesting) of the current
    object.

    The path is built only when the tab is selected (lazy loading).
    It subscribes to ALL modification events to catch any change that
    might affect the path, and rebuilds when the tab is visible.
    """

    page_name = "path"
    page_title = _("Path")
    page_icon = "taskcoach_actions_arrow_down_right"
    columns = 1

    def __init__(self, items, parent, task_file, *args, **kwargs):
        self._task_file = task_file
        self._path_panel = None
        self._path_sizer = None
        self._subscribed = False
        self._realized = False
        self._icon_widgets = (
            {}
        )  # Dict of object -> StaticBitmap for icon updates
        self._icon_subscribed = False
        super().__init__(items, parent, *args, **kwargs)

    def add_entries(self):
        """Create the container panel (content built lazily in
        selected())."""
        self._path_panel = wx.Panel(self)
        self._path_sizer = wx.BoxSizer(wx.VERTICAL)
        self._path_panel.SetSizer(self._path_sizer)
        self.add_entry(self._path_panel, growable=True, flags=[wx.EXPAND])

    def selected(self):
        """Called when this tab is selected. Build/rebuild the path
        display."""
        if not self._realized:
            self._realized = True
            self._subscribe_to_changes()
        self._rebuild_path_display()

    def _subscribe_to_changes(self):
        """Subscribe to all modification events that could affect the
        path."""
        if self._subscribed:
            return
        self._subscribed = True

        # Subscribe to effective icon changes for individual icon
        # updates
        self._ensure_icon_subscription()

        from taskcoachlib.domain import (
            task,
            category,
            note,
            attachment,
            effort,
        )

        all_event_types = (
            task.Task.modification_event_types()
            + category.Category.modification_event_types()
            + note.Note.modification_event_types()
            + effort.Effort.modification_event_types()
            + attachment.FileAttachment.modification_event_types()
            + attachment.URIAttachment.modification_event_types()
            + attachment.MailAttachment.modification_event_types()
        )

        for event_type in all_event_types:
            patterns.Publisher().register_observer(
                self._on_any_change,
                event_type=event_type,
            )

    def _on_any_change(self, event=None, **kwargs):
        """Called when any domain object changes. Rebuild if visible."""
        if (
            self._realized
            and self._path_panel
            and self._path_panel.IsShownOnScreen()
        ):
            patterns.later.soon(self, self._rebuild_path_display)

    def _rebuild_path_display(self):
        """Rebuild the path display with all sections."""
        if not self._path_panel or not self._path_sizer:
            return

        # Unsubscribe existing icon handlers before clearing
        self._unsubscribe_icon_updates()

        # Clear existing content
        self._path_sizer.Clear(True)

        # Only show sections for single item
        if len(self.items) != 1:
            label = wx.StaticText(
                self._path_panel,
                label=_("Path is only shown for single items"),
            )
            self._path_sizer.Add(label, 0, wx.EXPAND)
            self._path_panel.Layout()
            return

        item = self.items[0]

        # Section: Path
        self._build_path_section(item)

        # Section: Categories (Tasks and Notes only)
        from taskcoachlib.domain import task as task_module, note

        if isinstance(item, (task_module.Task, note.Note)):
            self._build_categories_section(item)

        # Section: Prerequisites (Tasks only)
        if isinstance(item, task_module.Task):
            self._build_prerequisites_section(item)

        # Section: Dependants (Tasks only)
        if isinstance(item, task_module.Task):
            self._build_dependants_section(item)

        self._path_panel.Layout()
        self.Layout()
        self.SetupScrolling(scroll_x=True, scroll_y=True)

    # -- Section builders ----------------------------------------------

    def _build_path_section(self, item):
        """Build the Path section: header + hierarchical path
        display."""
        self._add_section_header(_("Path"))
        path_objects = self._build_path_objects(item)

        if not path_objects:
            label = wx.StaticText(
                self._path_panel, label=_("This item has no parent objects")
            )
            self._path_sizer.Add(label, 0, wx.EXPAND | wx.LEFT, 5)
            return

        for index, obj in enumerate(path_objects):
            obj_type, icon_id = self._get_type_info(obj)
            subject = obj.subject()

            item_panel = wx.Panel(self._path_panel)
            item_sizer = wx.BoxSizer(wx.HORIZONTAL)

            # Add indentation based on depth
            if index > 0:
                indent = wx.Panel(item_panel, size=(index * 20, 1))
                item_sizer.Add(indent, 0)
                arrow_bitmap = icon_catalog.get_bitmap(
                    "taskcoach_actions_arrow_down_right", LIST_ICON_SIZE
                )
                if arrow_bitmap.IsOk():
                    arrow = wx.StaticBitmap(item_panel, bitmap=arrow_bitmap)
                    item_sizer.Add(
                        arrow, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5
                    )

            # Add type icon if available
            if icon_id:
                bitmap = icon_catalog.get_bitmap(icon_id, LIST_ICON_SIZE)
                if bitmap.IsOk():
                    icon = wx.StaticBitmap(item_panel, bitmap=bitmap)
                    item_sizer.Add(
                        icon, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5
                    )
                    self._subscribe_icon_to_object(obj, icon)

            label_text = "[%s] %s" % (obj_type, subject)
            label = wx.StaticText(item_panel, label=label_text)

            # Make current item bold
            if index == len(path_objects) - 1:
                font = label.GetFont()
                font.SetWeight(wx.FONTWEIGHT_BOLD)
                label.SetFont(font)

            item_sizer.Add(label, 1, wx.ALIGN_CENTER_VERTICAL)
            item_panel.SetSizer(item_sizer)
            self._path_sizer.Add(item_panel, 0, wx.EXPAND | wx.ALL, 2)

    def _build_categories_section(self, item):
        """Build the Categories section: separator, header, category
        list."""
        self._add_section_separator()
        self._add_section_header(_("Categories"))
        categories = sorted(item.categories(), key=lambda c: c.subject())
        if not categories:
            self._add_none_label()
            return
        for cat in categories:
            # Build breadcrumb path: "Parent > Child > Grandchild"
            ancestors = cat.ancestors()
            if ancestors:
                display = " > ".join(a.subject() for a in ancestors)
                display += " > " + cat.subject()
            else:
                display = cat.subject()
            self._add_item_row(cat, display_text=display)

    def _build_prerequisites_section(self, item):
        """Build the Prerequisites section: separator, header, task
        list."""
        self._add_section_separator()
        self._add_section_header(_("Prerequisites"))
        prerequisites = sorted(item.prerequisites(), key=lambda t: t.subject())
        if not prerequisites:
            self._add_none_label()
            return
        for prereq in prerequisites:
            self._add_item_row(prereq)

    def _build_dependants_section(self, item):
        """Build the Dependants section: separator, header, task
        list."""
        self._add_section_separator()
        self._add_section_header(_("Dependants"))
        dependants = sorted(item.dependencies(), key=lambda t: t.subject())
        if not dependants:
            self._add_none_label()
            return
        for dep in dependants:
            self._add_item_row(dep)

    # -- Shared helpers ------------------------------------------------

    def _add_section_separator(self):
        """Add a horizontal line separator to the path panel."""
        line = wx.StaticLine(self._path_panel)
        self._path_sizer.Add(line, 0, wx.EXPAND | wx.TOP | wx.BOTTOM, 8)

    def _add_section_header(self, title):
        """Add a bold section header to the path panel."""
        header = wx.StaticText(self._path_panel, label=title)
        font = header.GetFont()
        font.SetWeight(wx.FONTWEIGHT_BOLD)
        header.SetFont(font)
        self._path_sizer.Add(header, 0, wx.EXPAND | wx.BOTTOM, 4)

    def _add_none_label(self):
        """Add a '(none)' label for empty sections."""
        label = wx.StaticText(self._path_panel, label=_("(none)"))
        self._path_sizer.Add(label, 0, wx.LEFT, 20)

    def _add_item_row(self, obj, display_text=None):
        """Add an item row with icon and label to the path panel."""
        obj_type, icon_id = self._get_type_info(obj)
        item_panel = wx.Panel(self._path_panel)
        item_sizer = wx.BoxSizer(wx.HORIZONTAL)

        # Add type icon if available
        if icon_id:
            bitmap = icon_catalog.get_bitmap(icon_id, LIST_ICON_SIZE)
            if bitmap.IsOk():
                icon = wx.StaticBitmap(item_panel, bitmap=bitmap)
                item_sizer.Add(icon, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)
                self._subscribe_icon_to_object(obj, icon)

        label_text = display_text or ("[%s] %s" % (obj_type, obj.subject()))
        label = wx.StaticText(item_panel, label=label_text)
        item_sizer.Add(label, 1, wx.ALIGN_CENTER_VERTICAL)

        item_panel.SetSizer(item_sizer)
        self._path_sizer.Add(item_panel, 0, wx.EXPAND | wx.ALL, 2)

    def _subscribe_icon_to_object(self, obj, bitmap):
        """Register a StaticBitmap for updates when object's effective
        icon changes."""
        if not hasattr(obj, "effective_icon_changed_event_type"):
            return
        self._icon_widgets[id(obj)] = (obj, bitmap)

    def _ensure_icon_subscription(self):
        """Subscribe to effective icon changes (once per rebuild)."""
        if self._icon_subscribed:
            return
        self._icon_subscribed = True
        self.register_observer(
            self._on_effective_icon_changed, event_type="effective.icon"
        )

    def _on_effective_icon_changed(self, event):
        """Handle effective icon changes - update only the matching icon
        widget."""
        for source in event.sources():
            obj_id = id(source)
            if obj_id in self._icon_widgets:
                obj, bitmap = self._icon_widgets[obj_id]
                _, icon_id = self._get_type_info(obj)
                if icon_id:
                    new_bitmap = icon_catalog.get_bitmap(
                        icon_id, LIST_ICON_SIZE
                    )
                    if new_bitmap.IsOk():
                        bitmap.SetBitmap(new_bitmap)
                        bitmap.Refresh()

    def _unsubscribe_icon_updates(self):
        """Clear icon widget tracking (subscription cleaned up on page
        close)."""
        self._icon_widgets = {}

    def _build_path_objects(self, item):
        """Build the path from root to current item.

        Returns a list of actual objects for display.
        """
        path = []

        # Find owner for notes and attachments
        owner = self._find_owner(item)
        if owner:
            owner_path = self._build_path_objects(owner)
            path.extend(owner_path)

        # Add ancestors for composite objects
        if hasattr(item, "ancestors"):
            path.extend(item.ancestors())

        # Add current item
        path.append(item)
        return path

    def close(self):
        """Clean up observers when the page is closed."""
        # Unsubscribe icon-specific handlers
        self._unsubscribe_icon_updates()

        if self._subscribed:
            patterns.Publisher().remove_observer(self._on_any_change)
        super().close()

    def _get_type_info(self, obj):
        """Get the type name and effective icon for an object."""
        from taskcoachlib.domain import task as task_module
        from taskcoachlib.domain import category, note, attachment, effort

        if isinstance(obj, task_module.Task):
            return (_("Task"), obj.effective_icon())
        elif isinstance(obj, category.Category):
            return (_("Category"), obj.effective_icon())
        elif isinstance(obj, note.Note):
            return (_("Note"), obj.effective_icon())
        elif isinstance(obj, attachment.Attachment):
            return (_("Attachment"), obj.effective_icon())
        elif isinstance(obj, effort.Effort):
            return (_("Effort"), "nuvola_apps_clock")
        else:
            return (_("Item"), None)

    def _find_owner(self, item):
        """Find the immediate owner of a note or attachment.

        Notes can be owned by: tasks, categories, attachments, or other
        notes (parent)
        Attachments can be owned by: tasks, categories, or notes
        Efforts are owned by their task

        For notes with a parent note, returns None (ancestors() handles
        the hierarchy). For root-level notes, finds the
        task/category/attachment that owns it."""
        from taskcoachlib.domain import note, attachment, effort

        # Efforts have a task() method that returns their owner
        if isinstance(item, effort.Effort):
            return item.task()

        if not isinstance(item, (note.Note, attachment.Attachment)):
            return None

        # For notes with a parent note, the parent relationship is
        # handled by ancestors()
        # But we still need to find the owner of the ROOT note in the
        # hierarchy
        if isinstance(item, note.Note) and item.parent():
            # Get the root note (the one without a parent)
            root_note = item
            while root_note.parent():
                root_note = root_note.parent()
            # Find owner of root note
            return self._find_note_owner(root_note)

        # For root-level notes
        if isinstance(item, note.Note):
            return self._find_note_owner(item)

        # For attachments
        return self._find_attachment_owner(item)

    def _find_note_owner(self, target_note):
        """Find the owner of a root-level note (task, category, or
        attachment)."""
        # Check tasks
        for t in self._task_file.tasks():
            if target_note in t.notes(recursive=False):
                return t

        # Check categories
        for c in self._task_file.categories():
            if target_note in c.notes(recursive=False):
                return c

        # Check all attachments (they can own notes too)
        # This requires searching through all attachments in the system
        owner = self._find_note_owner_in_attachments(target_note)
        if owner:
            return owner

        return None

    def _find_note_owner_in_attachments(self, target_note):
        """Search for a note's owner among all attachments in the
        system."""
        # We need to search ALL attachments, including deeply nested
        # ones
        # Attachments can be owned by tasks, categories, notes, and
        # notes owned by attachments...

        visited = set()
        attachments_to_check = []

        # Collect all "root" attachments from tasks and categories
        for t in self._task_file.tasks():
            attachments_to_check.extend(t.attachments())
        for c in self._task_file.categories():
            attachments_to_check.extend(c.attachments())

        # Also from global notes and their children
        for n in self._task_file.notes():
            attachments_to_check.extend(n.attachments())
            for child in n.children(recursive=True):
                attachments_to_check.extend(child.attachments())

        # From task notes
        for t in self._task_file.tasks():
            for n in t.notes(recursive=True):
                attachments_to_check.extend(n.attachments())

        # From category notes
        for c in self._task_file.categories():
            for n in c.notes(recursive=True):
                attachments_to_check.extend(n.attachments())

        # Now search through all attachments, including their nested
        # notes' attachments
        while attachments_to_check:
            att = attachments_to_check.pop()
            att_id = att.id()
            if att_id in visited:
                continue
            visited.add(att_id)

            # Check if this attachment owns our target note
            if hasattr(att, "notes"):
                if target_note in att.notes(recursive=False):
                    return att
                # Add attachments from this attachment's notes to search
                for n in att.notes(recursive=True):
                    attachments_to_check.extend(n.attachments())

        return None

    def _find_attachment_owner(self, target_attachment):
        """Find the owner of an attachment (task, category, or note)."""
        # Check tasks
        for t in self._task_file.tasks():
            if target_attachment in t.attachments():
                return t

        # Check categories
        for c in self._task_file.categories():
            if target_attachment in c.attachments():
                return c

        # Check all notes (including deeply nested ones)
        owner = self._find_attachment_owner_in_notes(target_attachment)
        if owner:
            return owner

        return None

    def _find_attachment_owner_in_notes(self, target_attachment):
        """Search for an attachment's owner among all notes in the
        system."""
        visited = set()
        notes_to_check = []

        # Collect all "root" notes from tasks and categories
        for t in self._task_file.tasks():
            notes_to_check.extend(t.notes(recursive=True))
        for c in self._task_file.categories():
            notes_to_check.extend(c.notes(recursive=True))

        # Global notes
        for n in self._task_file.notes():
            notes_to_check.append(n)
            notes_to_check.extend(n.children(recursive=True))

        # Now we also need to check notes owned by attachments
        # First, collect all attachments from tasks, categories, and
        # notes
        attachments_checked = set()
        attachments_to_check = []
        for t in self._task_file.tasks():
            attachments_to_check.extend(t.attachments())
        for c in self._task_file.categories():
            attachments_to_check.extend(c.attachments())
        # Also from global notes
        for n in self._task_file.notes():
            attachments_to_check.extend(n.attachments())
            for child in n.children(recursive=True):
                attachments_to_check.extend(child.attachments())

        # Search notes, and also add notes from attachments
        while notes_to_check or attachments_to_check:
            # Process notes
            while notes_to_check:
                n = notes_to_check.pop()
                note_id = n.id()
                if note_id in visited:
                    continue
                visited.add(note_id)

                # Check if this note owns our target attachment
                if target_attachment in n.attachments():
                    return n

                # Add this note's attachments to check for more notes
                for att in n.attachments():
                    if att.id() not in attachments_checked:
                        attachments_to_check.append(att)

            # Process attachments to find more notes
            while attachments_to_check:
                att = attachments_to_check.pop()
                att_id = att.id()
                if att_id in attachments_checked:
                    continue
                attachments_checked.add(att_id)

                # Add notes from this attachment
                if hasattr(att, "notes"):
                    for n in att.notes(recursive=True):
                        if n.id() not in visited:
                            notes_to_check.append(n)

        return None

    def entries(self):
        return {"firstEntry": self, "path": self}


class EditBook(widgets.Notebook):
    all_page_names = ["subclass responsibility"]
    domain_object = "subclass responsibility"

    def __init__(self, parent, items, task_file, items_are_new):
        self.items = items
        super().__init__(parent)
        self.add_pages(task_file, items_are_new)
        self.__load_perspective(items_are_new)

    def navigate_book(self, forward):
        cur_sel = self.GetSelection()
        cur_sel = cur_sel + 1 if forward else cur_sel - 1
        if cur_sel >= 0 and cur_sel < self.GetPageCount():
            self.SetSelection(cur_sel)

    def add_pages(self, task_file, items_are_new):
        page_names = self.options.pages
        for page_name in page_names:
            page = self.create_page(page_name, task_file, items_are_new)
            self.AddPage(page, page.page_title, page.page_icon)

    def on_page_changed(self, event):
        self.GetPage(event.Selection).selected()
        event.Skip()
        if operating_system.is_mac():
            # The dialog loses focus sometimes...
            wx.GetTopLevelParent(self).Raise()

    def get_page(self, page_name):
        index = self.get_page_index(page_name)
        if index is not None:
            return self[index]
        return None

    def get_page_index(self, page_name):
        for index in range(self.GetPageCount()):
            if page_name == self[index].page_name:
                return index
        return None

    def __pages_to_create(self):
        return [
            page_name
            for page_name in self.all_page_names
            if self.__should_create_page(page_name)
        ]

    def __should_create_page(self, page_name):
        return (
            self.__page_supports_mass_editing(page_name)
            if len(self.items) > 1
            else True
        )

    @staticmethod
    def __page_supports_mass_editing(page_name):
        """Return whether the_module page supports editing multiple
        items at once."""
        return page_name in (
            "subject",
            "dates",
            "progress",
            "budget",
            "appearance",
            "categories",
        )

    def create_page(self, page_name, task_file, items_are_new):
        if page_name == "subject":
            return self.create_subject_page()
        elif page_name == "dates":
            return DatesPage(self.items, self, items_are_new)
        elif page_name == "prerequisites":
            return PrerequisitesPage(
                self.items,
                self,
                task_file,
                settings_section="prerequisiteviewerin%seditor"
                % self.domain_object,
            )
        elif page_name == "progress":
            return ProgressPage(self.items, self)
        elif page_name == "categories":
            return CategoriesPage(
                self.items,
                self,
                task_file,
                settings_section="categoryviewerin%seditor"
                % self.domain_object,
            )
        elif page_name == "budget":
            return BudgetPage(self.items, self)
        elif page_name == "effort":
            return EffortPage(
                self.items,
                self,
                task_file,
                settings_section="effortviewerin%seditor" % self.domain_object,
            )
        elif page_name == "notes":
            return NotesPage(
                self.items,
                self,
                task_file,
                settings_section="noteviewerin%seditor" % self.domain_object,
            )
        elif page_name == "attachments":
            return AttachmentsPage(
                self.items,
                self,
                task_file,
                settings_section="attachmentviewerin%seditor"
                % self.domain_object,
            )
        elif page_name == "appearance":
            return TaskAppearancePage(self.items, self)
        elif page_name == "path":
            return PathPage(self.items, self, task_file)

    def create_subject_page(self):
        return SubjectPage(self.items, self)

    def set_focus(self, column_name):
        """Select the correct page of the editor and correct control on
        a page based on the column that the user double clicked."""
        page = 0
        for page_index in range(self.GetPageCount()):
            if column_name in self[page_index].entries():
                page = page_index
                break
        self.SetSelection(page)
        self[page].set_focus_on_entry(column_name)

    def perspective(self):
        """Return the perspective for the notebook."""
        return self.options.perspective

    def __load_perspective(self, items_are_new=False):
        """Load the perspective (layout) for the current combination of
        visible pages from the settings."""
        perspective = self.perspective()
        if perspective:
            # The tabs as the user moved and split them (P93); disabled
            # in the 2.0 port as one of four causes of editors stuck at
            # large sizes, the others fixed (PYTHON3_MIGRATION_1.md)
            try:
                loaded = self.LoadPerspective(perspective)
            except Exception:
                loaded = False  # Perspective loading may fail
            if not loaded:
                # Saved before 2.0.3.1, when nothing read it, or
                # damaged: the default tabs, saved over it on close
                log_step(
                    "unreadable saved tabs, default used:",
                    perspective,
                    prefix="EDITOR",
                )
                self.options.perspective = perspective = ""
        if items_are_new:
            current_page = (
                self.get_page_index("subject") or 0
            )  # For new items, start at the subject page.
        else:
            # Although the active/current page is written in the
            # perspective string (a + before the number of the active
            # page), the current page is not set when restoring the
            # perspective. This does it by
            # hand:
            try:
                current_page = int(
                    perspective.split("@")[0].split("+")[1].split(",")[0]
                )
            except (IndexError, ValueError):
                current_page = 0
        self.SetSelection(current_page)
        self.GetPage(current_page).SetFocus()

        for idx in range(self.GetPageCount()):
            page = self.GetPage(idx)
            if page.IsShown():
                page.selected()

    def __save_perspective(self):
        """Save the current perspective of the editor in the settings.
        Multiple perspectives are supported, for each set of visible
        pages. This allows different perspectives for e.g. single item
        editors and multi-item editors."""
        page_names = [
            self[index].page_name for index in range(self.GetPageCount())
        ]
        options = self.options
        options.perspective = self.SavePerspective()
        options.pages = page_names

    def settings_section(self):
        """Create the settings section for this dialog if necessary and
        return it."""
        section = self.__settings_section_name()
        if not settings.has_section(section):
            self.__create_settings_section(section)
        return section

    def __settings_section_name(self):
        """Return the section name of this notebook. The name of the
        section depends on the visible pages so that different variants
        of the notebook store their settings in different sections."""
        page_names = self.__pages_to_create()
        sorted_page_names = "_".join(sorted(page_names))
        return "%sdialog_with_%s" % (self.domain_object, sorted_page_names)

    def __create_settings_section(self, section):
        """Create the section with the editor window defaults and the
        pages to show."""
        settings.add_section(section)
        settings.section(section).pages = self.__pages_to_create()

    @property
    def options(self):
        """This editor window's section of the settings, its options as
        attributes."""
        return settings.section(self.settings_section())

    def close_edit_book(self):
        """Close all pages in the edit book and save the current layout
        in the settings."""
        for page in self:
            page.close()
        self.__save_perspective()


class TaskEditBook(EditBook):
    all_page_names = [
        "subject",
        "dates",
        "prerequisites",
        "progress",
        "categories",
        "budget",
        "effort",
        "notes",
        "attachments",
        "appearance",
        "path",
    ]
    domain_object = "task"

    def create_subject_page(self):
        return TaskSubjectPage(self.items, self)


class CategoryEditBook(EditBook):
    all_page_names = ["subject", "notes", "attachments", "appearance", "path"]
    domain_object = "category"

    def create_subject_page(self):
        return CategorySubjectPage(self.items, self)


class NoteEditBook(EditBook):
    all_page_names = [
        "subject",
        "categories",
        "attachments",
        "appearance",
        "path",
    ]
    domain_object = "note"


class AttachmentEditBook(EditBook):
    all_page_names = ["subject", "notes", "appearance", "path"]
    domain_object = "attachment"

    def create_subject_page(self):
        return AttachmentSubjectPage(self.items, self)


class EffortEditBook(Page):
    domain_object = "effort"
    columns = 3  # Label, DateTime row, Button/Rest (matches DatesPage)

    def __init__(
        self, parent, efforts, task_file, items_are_new, *args, **kwargs
    ):
        self._effort_list = task_file.efforts()
        task_list = task_file.tasks()
        self._task_list = task.TaskList(task_list)
        self._task_list.extend(
            [
                effort.task()
                for effort in efforts
                if effort.task() not in task_list
            ]
        )
        self._task_file = task_file
        super().__init__(efforts, parent, *args, **kwargs)

    def get_page(self, page_name):
        return None  # An EffortEditBook is not really a notebook...

    def settings_section(self):
        """Return the settings section for the effort dialog."""
        # Since the effort dialog has no tabs, the settings section does
        # not depend on the visible tabs.
        return "effortdialog"

    def perspective(self):
        """Return the perspective for the effort dialog."""
        # Since the effort dialog has no tabs, the perspective is always
        # the same and the value does not matter.
        return "effort dialog perspective"

    def add_entries(self):
        self.__add_task_entry()
        self.__add_start_and_stop_entries()
        self.add_description_entry()

    def __add_task_entry(self):
        """Add an entry for changing the task that this effort record
        belongs to."""
        panel = wx.Panel(self)
        current_task = self.items[0].task()
        self._task_entry = entry.TaskEntry(
            panel,
            root_tasks=self._task_list.root_items(),
            selected_task=current_task,
        )
        self._task_sync = attributesync.AttributeSync(
            "task",
            self._task_entry,
            current_task,
            self.items,
            command.EditTaskCommand,
            entry.EVT_TASKENTRY,
            self.items[0].task_changed_event_type(),
        )
        edit_task_button = wx.Button(panel, label=_("Edit task"))
        edit_task_button.Bind(wx.EVT_BUTTON, self.on_edit_task)
        panel_sizer = wx.BoxSizer(wx.HORIZONTAL)
        panel_sizer.Add(
            self._task_entry,
            proportion=1,
            flag=wx.EXPAND,
        )
        panel_sizer.Add((3, -1))
        panel_sizer.Add(
            edit_task_button, proportion=0, flag=wx.ALIGN_CENTER_VERTICAL
        )
        panel.SetSizerAndFit(panel_sizer)
        self.add_entry(_("Task"), panel, flags=[None, wx.ALL | wx.EXPAND])

    def __add_start_and_stop_entries(self):
        # Using 3 columns: Label, DateTime row, Button/Rest (matches
        # DatesPage)

        # Entry mode tracking (dropdown created in Duration row)
        # Load from effort object, default to standard
        stored_mode = (
            self.items[0].entry_mode() if len(self.items) == 1 else "standard"
        )
        self._effort_entry_mode = {
            "standard": 0,
            "retroactive": 1,
            "implicit": 2,
        }.get(stored_mode, 0)

        # --- Start row: Label, DateTime row (checkbox hidden), Button
        # ---
        current_start_date_time = self.items[0].get_start()
        self._start_date_time_combo = widgets.DateTimeComboCtrl(
            self,
            value=current_start_date_time,
            show_seconds=True,
            hour_choices=get_suggested_hour_choices,
            minute_choices=get_suggested_minute_choices,
            second_choices=get_suggested_second_choices,
        )
        # Hide checkbox - start is always required
        self._start_date_time_combo.hide_check_box()

        self._start_date_time_sync = attributesync.AttributeSync(
            "get_start",
            self._start_date_time_combo,
            current_start_date_time,
            self.items,
            command.EditEffortStartDateTimeCommand,
            widgets.EVT_VALUE_CHANGED,
            self.items[0].start_changed_event_type(),
            callback=self.__on_effort_start_changed,
        )

        self._start_from_last_effort_button = (
            self.__create_start_from_last_effort_button()
        )

        self.add_entry(
            _("Start"),
            self._start_date_time_combo.create_row_panel(self),
            self._start_from_last_effort_button,
            flags=[
                wx.ALL | wx.ALIGN_LEFT | wx.ALIGN_CENTER_VERTICAL,
                wx.ALL | wx.ALIGN_RIGHT | wx.ALIGN_CENTER_VERTICAL,
                wx.ALL | wx.ALIGN_CENTER_VERTICAL,
            ],
        )

        # --- Time Spent row (display only) ---
        # Get stop time early - needed for timer decision and duration
        # calculation
        current_stop_date_time = self.items[0].get_stop()

        # Calculate initial time spent
        if current_stop_date_time is not None:
            time_spent_duration = (
                current_stop_date_time - current_start_date_time
            )
            time_spent_seconds = max(
                0, int(time_spent_duration.total_seconds())
            )
        else:
            # Tracking - calculate from start to now
            now = date.DateTime.now()
            if current_start_date_time and now > current_start_date_time:
                time_spent_duration = now - current_start_date_time
                time_spent_seconds = int(time_spent_duration.total_seconds())
            else:
                time_spent_seconds = 0

        ts_hours = time_spent_seconds // 3600
        ts_minutes = (time_spent_seconds % 3600) // 60
        ts_seconds = time_spent_seconds % 60

        self._time_spent_ctrl = widgets.MaskedDurationCtrl(
            self,
            days=0,
            hours=ts_hours,
            minutes=ts_minutes,
            seconds=ts_seconds,
            show_seconds=True,
        )
        # Initial state managed by __update_time_spent_display (called
        # from __apply_effort_entry_mode)

        self._time_spent_label = wx.StaticText(
            self, label=_("Calculated time spent until now")
        )
        self._time_spent_label.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )

        self._time_spent_clock_running = False

        self.add_entry(
            _("Time spent"),
            self._time_spent_ctrl,
            self._time_spent_label,
            flags=[
                wx.ALL | wx.ALIGN_LEFT | wx.ALIGN_CENTER_VERTICAL,
                wx.ALL | wx.ALIGN_RIGHT | wx.ALIGN_CENTER_VERTICAL,
                wx.ALL | wx.ALIGN_CENTER_VERTICAL,
            ],
        )

        # --- Duration row ---
        if current_stop_date_time is not None:
            duration = current_stop_date_time - current_start_date_time
            total_seconds = int(duration.total_seconds())
        else:
            total_seconds = 0

        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60

        self._effort_duration_ctrl = widgets.MaskedDurationCtrl(
            self,
            days=0,
            hours=hours,
            minutes=minutes,
            seconds=seconds,
            show_seconds=True,
        )
        # Standard mode: duration always active (start always exists)
        # Retroactive mode: duration inactive only if stop is inactive
        # Initial mode is Standard (0), so duration is always enabled at
        # init
        current_duration = (
            (current_stop_date_time - current_start_date_time)
            if current_stop_date_time is not None
            else date.TimeDelta()
        )
        self._effort_duration_sync = attributesync.AttributeSync(
            "stored_duration",
            self._effort_duration_ctrl,
            current_duration,
            self.items,
            command.EditEffortDurationCommand,
            widgets.EVT_VALUE_CHANGED,
            self.items[0].duration_changed_event_type(),
            callback=self.__on_effort_duration_changed,
        )

        self._effort_duration_presets_choice = wx.Choice(self)
        self.__populate_effort_duration_presets()
        self._effort_duration_presets_choice.Bind(
            wx.EVT_CHOICE, self.__on_effort_duration_preset_selected
        )

        self.register_observer(
            self.__on_effort_presets_config_changed,
            event_type="feature.effort_duration_presets",
        )
        if len(self.items) == 1:
            self.register_observer(
                self.__on_effort_duration_domain_changed,
                event_type=self.items[0].duration_changed_event_type(),
                event_source=self.items[0],
            )

        # Entry mode dropdown (Standard / Retroactive) - placed next to
        # presets
        self._effort_entry_mode_choice = wx.Choice(
            self, choices=[_("Standard"), _("Retroactive"), _("Implicit")]
        )
        self._effort_entry_mode_choice.SetSelection(self._effort_entry_mode)
        self._effort_entry_mode_choice.Bind(
            wx.EVT_CHOICE, self.__on_effort_entry_mode_changed
        )

        # Create panel with presets and entry mode dropdowns
        presets_and_mode_panel = wx.Panel(self)
        presets_and_mode_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self._effort_duration_presets_choice.Reparent(presets_and_mode_panel)
        self._effort_entry_mode_choice.Reparent(presets_and_mode_panel)
        presets_and_mode_sizer.Add(
            self._effort_duration_presets_choice,
            0,
            wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            5,
        )
        presets_and_mode_sizer.Add(
            self._effort_entry_mode_choice, 0, wx.ALIGN_CENTER_VERTICAL
        )
        presets_and_mode_panel.SetSizer(presets_and_mode_sizer)

        # Duration row: label, duration (right-aligned), presets+mode
        # (left-aligned)
        self.add_entry(
            _("Duration"),
            self._effort_duration_ctrl,
            presets_and_mode_panel,
            flags=[
                wx.ALL | wx.ALIGN_LEFT | wx.ALIGN_CENTER_VERTICAL,
                wx.ALL | wx.ALIGN_RIGHT | wx.ALIGN_CENTER_VERTICAL,
                wx.ALL | wx.ALIGN_CENTER_VERTICAL,
            ],
        )

        # --- Stop row: Label, DateTime row (with checkbox), Button ---
        self._stop_date_time_combo = widgets.DateTimeComboCtrl(
            self,
            value=current_stop_date_time,
            show_seconds=True,
            hour_choices=get_suggested_hour_choices,
            minute_choices=get_suggested_minute_choices,
            second_choices=get_suggested_second_choices,
        )

        self._stop_date_time_sync = attributesync.AttributeSync(
            "get_stop",
            self._stop_date_time_combo,
            current_stop_date_time,
            self.items,
            command.EditEffortStopDateTimeCommand,
            widgets.EVT_VALUE_CHANGED,
            self.items[0].stop_changed_event_type(),
            callback=self.__on_effort_stop_changed,
        )
        self._stop_now_button = self.__create_stop_now_button()

        self.add_entry(
            _("Stop"),
            self._stop_date_time_combo.create_row_panel(self),
            self._stop_now_button,
            flags=[
                wx.ALL | wx.ALIGN_LEFT | wx.ALIGN_CENTER_VERTICAL,
                wx.ALL | wx.ALIGN_RIGHT | wx.ALIGN_CENTER_VERTICAL,
                wx.ALL | wx.ALIGN_CENTER_VERTICAL,
            ],
        )

        # --- Warning message ---
        self._invalid_period_message = self.__create_invalid_period_message()
        self.add_entry(
            self._invalid_period_message,
            flags=[
                wx.ALL | wx.ALIGN_CENTER_VERTICAL | wx.ALIGN_LEFT | wx.EXPAND
            ],
        )

        # Apply initial entry mode state (after all controls are
        # created)
        self.__apply_effort_entry_mode()

        # Layer 2: Subscribe to domain entry_mode and duration changes
        if len(self.items) == 1:
            patterns.Publisher().register_observer(
                self._on_domain_entry_mode_changed,
                self.items[0].entry_mode_changed_event_type(),
                event_source=self.items[0],
            )

    def _on_domain_entry_mode_changed(self, event):
        """Layer 2: Domain entry_mode changed externally."""
        mode_index = {"standard": 0, "retroactive": 1, "implicit": 2}.get(
            self.items[0].entry_mode(), 0
        )
        if mode_index == self._effort_entry_mode:
            return  # This editor's own change: its logic flow runs
        self._effort_entry_mode = mode_index
        self._effort_entry_mode_choice.SetSelection(mode_index)
        self.__show_effort_change()

    def __on_effort_duration_changed(self, value, edited):
        """AttributeSync callback: effort duration committed or changed
        externally."""
        self.__effort_field_changed("duration", edited)

    def __on_effort_start_changed(self, value, edited):
        """Called when start datetime is committed."""
        self.__effort_field_changed("start", edited)

    def __on_effort_stop_changed(self, value, edited):
        """Called when stop datetime is committed."""
        self.__effort_field_changed("stop", edited)

    def __effort_field_changed(self, source_field, edited):
        """The user's edit runs the logic flow; a change from elsewhere
        only shows (docs/DURATION_CALCULATIONS.md, 0.5)."""
        if edited:
            self.__sync_effort_state(source_field=source_field)
        else:
            self.__show_effort_change()

    def __on_effort_entry_mode_changed(self, event):
        """Handle switching between Standard and Retroactive entry
        modes."""
        self._effort_entry_mode = self._effort_entry_mode_choice.GetSelection()
        new_mode = {0: "standard", 1: "retroactive", 2: "implicit"}.get(
            self._effort_entry_mode, "standard"
        )
        command.EditEffortEntryModeCommand(
            items=self.items, new_value=new_mode
        ).do()
        self.__apply_effort_entry_mode()

    def __apply_effort_entry_mode(self):
        """Apply the current entry mode to control states and
        recalculate values."""
        self.__sync_effort_state(source_field="mode")

    # --- Effort helpers (mirroring task pattern) ---

    def __set_effort_entry_mode(self, new_mode):
        """Set entry mode, update dropdown, write through command.
        Mirrors __set_duration_mode for tasks."""
        mode_index = {"standard": 0, "retroactive": 1, "implicit": 2}[new_mode]
        if mode_index == self._effort_entry_mode:
            return
        self._effort_entry_mode = mode_index
        self._effort_entry_mode_choice.SetSelection(mode_index)
        command.EditEffortEntryModeCommand(
            items=self.items, new_value=new_mode
        ).do()

    def __sync_effort_state(self, source_field=None, depth=0):
        """Central sync function implementing the Effort Logic Flow.

        The logic flow is triggered by ONE user-initiated change at a
        time. The flow processes (including explicit loops) until it
        stabilizes.

        See docs/DURATION_CALCULATIONS.md "Edit Effort Window" section.
        Implements: __sync_effort_state()
        Called on: Every change of Start-Date, Stop-Date, Duration, or
        Mode dropdown.

        Sync-mode guard [0.4] is set inline around multi-adjustment
        sequences (e.g. 1.8.1) to prevent re-entry from callbacks.
        Flag lives on the domain effort instance (SSOT), shared across
        windows.

        Args:
            source_field: Which field triggered this sync:
                         'start', 'stop', 'duration', 'mode', or None
                         (depth>0 loop). Only the user's edits call it
                         (doc 0.5).
            depth: Recursive depth counter (doc 0.3).
                   0 = initial call from handler (default).
                   1 = explicit Loop call (source_field=None, reads
                       widget state).
                   >1 = error, exit immediately.
        """
        # 0.4 Sync-mode guard - flag on domain SSOT, shared across
        # windows
        effort = self.items[0]
        if getattr(effort, "_effort_sync_in_progress", False):
            return

        # 0.3 Recursive safety
        if depth > 1:
            # 0.3.4 Depth > 1 should never occur, log error, exit
            log_step(
                "ERROR: __sync_effort_state depth > 1 (%d), exiting" % depth,
                prefix="EFFORT",
            )
            return
        if depth == 1 and source_field is not None:
            # 0.3.3 depth==1 should never receive a source_field, log
            # error, continue
            log_step(
                "ERROR: __sync_effort_state depth==1 received "
                "source_field=%s, expected None" % source_field,
                prefix="EFFORT",
            )

        # Read current widget state once - no step in a single pass
        # depends on values changed by a prior step in the same pass.
        start = self._start_date_time_combo.GetDateTime()
        stop = self._stop_date_time_combo.GetDateTime()
        duration = self._effort_duration_ctrl.get_time_delta()
        total_seconds = int(duration.total_seconds()) if duration else 0

        if self._effort_entry_mode == 0:  # 1. If Mode Standard
            # 1.2 Set Start-Date editable
            # 1.3 Set Duration editable
            self.__set_effort_editability(stop)
            # 1.4 Set Presets dropdown enabled [Ref1]

            # 1.5 If Duration Unset-Action, Then disable Stop-Date
            if source_field == "duration" and total_seconds == 0:
                self._stop_date_time_combo.deactivate_value()

            # 1.6 If Stop-Date Unset-Action, Then set Duration = 0
            elif source_field == "stop" and stop is None:
                self._effort_duration_ctrl.set_duration(date.TimeDelta())

            # 1.7 If Stop-Date Set-Action
            elif (
                source_field == "stop"
                and stop is not None
                and total_seconds == 0
            ):
                # 1.7.1 If Duration = 0, Then set Implicit mode, Loop
                self.__set_effort_entry_mode("implicit")
                return self.__sync_effort_state(None, depth=depth + 1)

            # 1.8 If Start-Date changed
            elif source_field == "start":
                # 1.8.1 If Duration > 0
                if total_seconds > 0:
                    # 1.8.1.1 Set Sync-Mode [0.4]
                    effort._effort_sync_in_progress = True
                    try:
                        # 1.8.1.2 Adj Stop-Date (start + duration)
                        if start is not None and duration is not None:
                            self._stop_date_time_combo.activate_value(
                                start + duration
                            )
                    finally:
                        # 1.8.1.3 Unset Sync-Mode
                        effort._effort_sync_in_progress = False
                # 1.8.2 If Duration = 0, Then do nothing

            # 1.9 If Duration changed and exists
            elif source_field == "duration":
                # 1.9.1 If Duration > 0
                if total_seconds > 0:
                    # 1.9.1.1 Enable Stop-Date
                    if stop is None:
                        self._stop_date_time_combo.activate_value()
                    # 1.9.1.2 Adj Stop-Date (stop = start + duration)
                    if start is not None and duration is not None:
                        self._stop_date_time_combo.activate_value(
                            start + duration
                        )
                # 1.9.2 If Duration = 0, Then disable Stop-Date
                # (already handled in 1.5 above)

            # 1.10 If Stop-Date changed and exists, Then adj Duration
            # (stop - start)
            elif source_field == "stop":
                if start is not None and stop is not None:
                    self._effort_duration_ctrl.set_duration(stop - start)

            # 1.11 If Duration = 0, Then Autoheal, Thus
            if total_seconds == 0:
                # 1.11.1 Not possible: Disable Stop-Date Conflicts
                # [Ref3]
                pass
            # 1.12 If Duration > 0, Then Autoheal, Thus
            elif total_seconds > 0:
                # 1.12.1 Enable Stop-Date [0.1, 0.2]
                if source_field != "stop" and stop is None:
                    self._stop_date_time_combo.activate_value()
                # 1.12.2 Adj Stop-Date [0.1, 0.2] (start + duration)
                if (
                    source_field != "stop"
                    and start is not None
                    and duration is not None
                ):
                    self._stop_date_time_combo.activate_value(start + duration)
            # 1.13 If Duration < 0, Then Negative Durations permitted

        elif self._effort_entry_mode == 1:  # 2. If Mode Retroactive
            # 2.2 Set Start-Date read-only
            # 2.3 Set Duration editable
            self.__set_effort_editability(stop)
            # 2.4 Set Presets dropdown enabled [Ref1]

            # 2.5 If Duration Unset-Action, Then disable Stop-Date
            if source_field == "duration" and total_seconds == 0:
                self._stop_date_time_combo.deactivate_value()

            # 2.6 If Stop-Date Unset-Action, Then set Duration = 0
            elif source_field == "stop" and stop is None:
                self._effort_duration_ctrl.set_duration(date.TimeDelta())

            # 2.7 If Stop-Date changed and exists, Then adj Start-Date
            # (stop - duration)
            elif source_field == "stop":
                if stop is not None and duration is not None:
                    self._start_date_time_combo.activate_value(stop - duration)

            # 2.8 If Duration changed and exists
            elif source_field == "duration":
                # 2.8.1 If Duration > 0
                if total_seconds > 0:
                    # 2.8.1.1 Enable Stop-Date
                    if stop is None:
                        self._stop_date_time_combo.activate_value()
                    # 2.8.1.2 Adj Start-Date (start = stop - duration)
                    if stop is not None and duration is not None:
                        self._start_date_time_combo.activate_value(
                            stop - duration
                        )
                # 2.8.2 If Duration = 0, Then disable Stop-Date
                # (already handled in 2.5 above)

            # 2.9 If Duration = 0, Then Autoheal, Thus
            if total_seconds == 0:
                # 2.9.1 Not possible: Disable Stop-Date Conflicts [Ref2]
                pass
            # 2.10 If Duration > 0, Then Autoheal, Thus
            elif total_seconds > 0:
                # 2.10.1 Enable Stop-Date [0.1, 0.2]
                if source_field != "stop" and stop is None:
                    self._stop_date_time_combo.activate_value()
                # 2.10.2 Adj Start-Date [0.1, 0.2] (stop - duration)
                if (
                    source_field != "start"
                    and stop is not None
                    and duration is not None
                ):
                    self._start_date_time_combo.activate_value(stop - duration)
            # 2.11 If Duration < 0, Then Negative Durations permitted

        elif self._effort_entry_mode == 2:  # 3. If Mode Implicit
            # 3.2 Set Presets dropdown disabled [Ref1]
            # 3.3 Set Start-Date editable
            # 3.4 and 3.5.1: Duration disabled without Stop-Date,
            # else enabled (Read-Only)
            self.__set_effort_editability(stop)

            # 3.4 If Stop-Date does not exist, Disable Duration
            if stop is None:
                self._effort_duration_ctrl.set_duration(date.TimeDelta())

            # 3.5 If Stop-Date exists
            elif stop is not None:
                # 3.5.2 Adj Duration (duration = stop - start)
                # 3.5.3 Negative Durations permitted
                if start is not None and stop is not None:
                    self._effort_duration_ctrl.set_duration(stop - start)

        self.__update_invalid_period_message()
        self.__update_field_states()

    def __set_effort_editability(self, stop):
        """Which fields the mode lets the user edit (steps 1.3 and 1.4,
        2.3 and 2.4, 3.4 to 3.6.1)."""
        mode = self._effort_entry_mode
        if mode == 1:  # Retroactive
            self._start_date_time_combo.SetReadOnly()
            self._start_from_last_effort_button.Enable(False)
        else:
            self._start_date_time_combo.SetEditable()
            self._start_from_last_effort_button.Enable(
                self._effort_list.max_date_time() is not None
            )
        if mode != 2:
            self._effort_duration_ctrl.Enable(True)
            self._effort_duration_ctrl.SetReadOnly(False)
        elif stop is None:  # Implicit
            self._effort_duration_ctrl.Enable(False)
        else:
            self._effort_duration_ctrl.Enable(True)
            self._effort_duration_ctrl.SetReadOnly(True)

    def __show_effort_change(self):
        """A change from elsewhere (undo, another window): the fields
        show it, and their states follow; no value is adjusted
        (docs/DURATION_CALCULATIONS.md, 0.5)."""
        self.__set_effort_editability(self._stop_date_time_combo.GetDateTime())
        self.__update_invalid_period_message()
        self.__update_field_states()

    def __update_field_states(self):
        """See UI Field States table in DURATION_CALCULATIONS.md.
        Currently only implements Time Spent and Presets dropdown."""
        # Presets: disabled in implicit, enabled otherwise [Ref1]
        if self._effort_entry_mode == 2:  # Implicit
            self._effort_duration_presets_choice.Enable(False)
        else:
            self._effort_duration_presets_choice.Enable(True)
        # Preset auto-align
        self.__update_effort_preset_selection()
        # Time Spent
        self.__update_time_spent_display()

    def __populate_effort_duration_presets(self):
        """Populate the effort duration presets dropdown from
        settings."""
        self._effort_duration_presets_choice.Clear()
        self._effort_duration_presets_choice.Append(
            _("Presets..."), None
        )  # Placeholder

        presets_str = settings.feature.effort_duration_presets
        if presets_str:
            presets = []
            for seconds_str in presets_str.split(","):
                try:
                    val = int(seconds_str.strip())
                    if val > 0:  # Only add non-zero presets
                        presets.append(val)
                except ValueError:
                    pass

            for total_seconds in sorted(presets):
                label = self.__format_effort_duration_preset(total_seconds)
                self._effort_duration_presets_choice.Append(
                    label, total_seconds
                )

        self._effort_duration_presets_choice.Append(
            _("Reset to zero"), 0
        )  # Reset option (last)

        self._effort_duration_presets_choice.SetSelection(0)

    def __format_effort_duration_preset(self, total_seconds):
        """Format seconds as a readable duration string for effort
        presets."""
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60

        parts = []
        if hours > 0:
            if hours == 1:
                parts.append(_("1 hour"))
            else:
                parts.append(_("%d hours") % hours)
        if minutes > 0:
            if minutes == 1:
                parts.append(_("1 min"))
            else:
                parts.append(_("%d mins") % minutes)
        if seconds > 0:
            if seconds == 1:
                parts.append(_("1 sec"))
            else:
                parts.append(_("%d secs") % seconds)

        if not parts:
            return _("0 secs")
        return " ".join(parts)

    def __on_effort_duration_domain_changed(self, event):
        """Domain duration changed: match the preset dropdown."""
        self.__update_effort_preset_selection()

    def __update_effort_preset_selection(self):
        """Update preset dropdown to match current duration value."""
        if not hasattr(self, "_effort_duration_ctrl"):
            return

        duration = self._effort_duration_ctrl.get_duration()
        current_seconds = int(duration.total_seconds())

        # Search for matching preset (start at 1 to skip placeholder,
        # stop before last "Reset to zero")
        for i in range(1, self._effort_duration_presets_choice.GetCount() - 1):
            preset_seconds = (
                self._effort_duration_presets_choice.GetClientData(i)
            )
            if preset_seconds == current_seconds:
                self._effort_duration_presets_choice.SetSelection(i)
                return

        # No match - reset to placeholder "Presets..."
        self._effort_duration_presets_choice.SetSelection(0)

    def __on_effort_duration_preset_selected(self, event):
        """Handle selection of a duration preset.

        Presets route through duration change - set duration via
        command, then let __sync_effort_state handle all derived
        adjustments.
        """
        idx = self._effort_duration_presets_choice.GetSelection()
        if idx == 0:  # Placeholder selected
            return

        total_seconds = self._effort_duration_presets_choice.GetClientData(idx)
        if total_seconds is None:
            return

        # set_duration -> EVT_VALUE_CHANGED -> AttributeSync -> command
        # -> change event -> preset update
        self._effort_duration_ctrl.set_duration(
            date.TimeDelta(seconds=total_seconds)
        )

    def __on_effort_presets_config_changed(self, event=None):
        """Handle changes to effort preset configuration."""
        self.__populate_effort_duration_presets()

    def __update_time_spent_display(self):
        """Enable/disable Time Spent and start/stop its clock.

        Activated when tracking (no Stop-Date), deactivated when
        Stop-Date exists. See DURATION_CALCULATIONS.md "Time Spent"
        section.
        """
        if not hasattr(self, "_time_spent_ctrl"):
            return

        stop = self._stop_date_time_combo.GetDateTime()
        if stop is not None:
            # Stop exists - deactivate time spent
            self._time_spent_ctrl.Enable(False)
            self.__stop_time_spent_clock()
        else:
            # Tracking - activate time spent (read-only)
            self._time_spent_ctrl.Enable(True)
            self._time_spent_ctrl.SetReadOnly(True)
            self.__start_time_spent_clock()

        self.__refresh_time_spent_value()

    def __refresh_time_spent_value(self):
        """Calculate and display Time Spent value (Now - Start).

        Called on every GlobalTimer tick and by
        __update_time_spent_display.
        """
        if not hasattr(self, "_time_spent_ctrl"):
            return

        start = self._start_date_time_combo.GetDateTime()
        if start is None:
            self._time_spent_ctrl.set_duration(datetime.timedelta(seconds=0))
            return

        stop = self._stop_date_time_combo.GetDateTime()
        if stop is None:
            stop = date.DateTime.now()

        total_seconds = int((stop - start).total_seconds())
        self._time_spent_ctrl.set_duration(
            datetime.timedelta(seconds=total_seconds)
        )

    def __on_time_spent_tick(self, event):
        """GlobalTimer tick: refresh the value only."""
        self.__refresh_time_spent_value()

    def __start_time_spent_clock(self):
        """Subscribe to the GlobalTimer tick.

        This can run after close_edit_book(), when a start time commit
        queued by the dialog's own focus loss is processed after the
        close handler. The page's destroy handler (remove_instance)
        removes the subscription, so it cannot outlive the page.
        """
        if not self._time_spent_clock_running:
            self.register_observer(
                self.__on_time_spent_tick, event_type="timer.second"
            )
            self._time_spent_clock_running = True

    def __stop_time_spent_clock(self):
        """Unsubscribe from the GlobalTimer tick."""
        if self._time_spent_clock_running:
            self.remove_observer(
                self.__on_time_spent_tick, event_type="timer.second"
            )
            self._time_spent_clock_running = False

    def __create_start_from_last_effort_button(self, parent=None):
        if parent is None:
            parent = self
        button = wx.Button(
            parent, label=_("Start tracking from last stop time")
        )
        self.Bind(wx.EVT_BUTTON, self.on_start_from_last_effort, button)
        if self._effort_list.max_date_time() is None:
            button.Disable()
        return button

    def __create_stop_now_button(self, parent=None):
        if parent is None:
            parent = self
        button = wx.Button(parent, label=_("Stop tracking now"))
        self.Bind(wx.EVT_BUTTON, self.on_stop_now, button)
        return button

    def __create_invalid_period_message(self):
        text = wx.StaticText(self, label="")
        font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
        font.SetWeight(wx.FONTWEIGHT_BOLD)
        text.SetFont(font)
        text.SetForegroundColour(wx.RED)
        return text

    def on_start_from_last_effort(self, event):
        max_date_time = self._effort_list.max_date_time()
        if max_date_time is not None:
            self._start_date_time_combo.activate_value(max_date_time)

    def on_stop_now(self, event):
        # Stop only the specific effort(s) being edited, not all efforts
        # for the task
        self._stop_date_time_combo.activate_value(date.Now())

    def __update_invalid_period_message(self):
        warnings = []
        try:
            now = date.DateTime.now()
            start_value = self._start_date_time_combo.GetValue()
            stop_value = None
            if self._stop_date_time_combo.IsActive():
                stop_value = self._stop_date_time_combo.GetValue()
            if (
                stop_value is not None
                and start_value is not None
                and start_value >= stop_value
            ):
                warnings.append(
                    _("Warning: start date-time is after the stop date-time!")
                )
            if stop_value is not None and stop_value > now:
                warnings.append(_("Warning: stop date-time is in the future!"))
            if start_value is not None and start_value > now:
                warnings.append(
                    _("Warning: start date-time is in the future!")
                )
        except AttributeError:
            pass  # Entries not created yet
        self._invalid_period_message.SetLabel("  ".join(warnings))

    def on_edit_task(self, event):
        task_to_edit = self._task_entry.GetValue()
        TaskEditor(
            None,
            [task_to_edit],
            self._task_file.tasks(),
            self._task_file,
        ).Show()

    def add_description_entry(self):
        def combined_description(items):
            distinct_descriptions = set(item.description() for item in items)
            if len(distinct_descriptions) == 1 and distinct_descriptions.pop():
                return items[0].description()
            lines = ["[%s]" % _("Edit to change all descriptions")]
            lines.extend(
                item.description() for item in items if item.description()
            )
            return "\n\n".join(lines)

        current_description = (
            self.items[0].description()
            if len(self.items) == 1
            else combined_description(self.items)
        )
        self._description_entry = widgets.MultiLineTextCtrl(
            self, current_description
        )
        self._description_entry.SetSizeHints(300, 150)
        self._description_sync = attributesync.AttributeSync(
            "description",
            self._description_entry,
            current_description,
            self.items,
            command.EditDescriptionCommand,
            wx.EVT_KILL_FOCUS,
            self.items[0].description_changed_event_type(),
        )
        # Description text box spans full width - label not needed as
        # purpose is obvious
        self.add_entry(
            self._description_entry, flags=[wx.ALL | wx.EXPAND], growable=True
        )
        if len(self.items) == 1 and self.items[0].is_preview_shown():
            self._description_entry.set_preview(True)

    def set_focus(self, column_name):
        self.set_focus_on_entry(column_name)

    def entries(self):
        return {
            "firstEntry": self._start_date_time_combo,
            "task": self._task_entry,
            "period": self._stop_date_time_combo,
            "description": self._description_entry,
            "timeSpent": self._stop_date_time_combo,
            "revenue": self._task_entry,
        }

    def close_edit_book(self):
        """Cleanup method called when dialog closes."""
        if len(self.items) == 1:
            self.remove_observer(self.__on_effort_duration_domain_changed)
            patterns.Publisher().remove_observer(
                self._on_domain_entry_mode_changed
            )
        # Stop the Time Spent clock
        self.__stop_time_spent_clock()


class Editor(BalloonTipManager, widgets.Dialog):
    edit_book_class = None  # Each editor names its own
    singular_title = "Subclass responsibility %s"
    item_type_plural = "Items"

    def __init__(self, parent, items, container, task_file, *args, **kwargs):
        try:
            self.__build(parent, items, container, task_file, *args, **kwargs)
        except Exception:
            self.__close_half_built()
            raise

    def __close_half_built(self):
        """An editor that fails while it is built stayed hidden, its
        half-made pages subscribed to the items, and the user saw
        nothing: closed at once, and the error shown."""
        error = traceback.format_exc()
        log_step("could not open:", error, prefix="EDITOR")
        try:
            windows = [self] + list(wxhelper.descendants(self))
        except RuntimeError:  # The wx window was never made
            windows = []
        for window in windows:
            if isinstance(window, Page):
                _end_subscriptions(window)  # Its field syncs' too
            patterns.Publisher().remove_observers_of(window)
        if windows:
            self.Hide()
            patterns.later.soon(self, self._deferred_destroy)
        wx.MessageBox(
            _(
                "This window could not open because of an error:\n%s\n\n"
                "Please open a bug report and include this message."
            )
            % error.strip().splitlines()[-1],
            _("%s error") % meta.name,
            style=wx.OK | wx.ICON_ERROR,
        )

    def __build(self, parent, items, container, task_file, *args, **kwargs):
        self._items = items
        self._task_file = task_file
        # The items the file holds as the editor opens; it closes when
        # one leaves the file (docs/UNDO_REDO.md, Windows)
        self.__held = [item for item in items if task_file.holds(item)]
        self.__items_are_new = kwargs.pop("items_are_new", False)
        column_name = kwargs.pop("column_name", "")
        # A partial adds no frame, so the log names the real caller
        self.__call_after = kwargs.get(
            "call_after", functools.partial(patterns.later.soon, self)
        )
        super().__init__(
            parent, self.__title(), button_types=wx.ID_CLOSE, *args, **kwargs
        )
        if not column_name:
            if self._interior.perspective() and hasattr(
                self._interior, "GetSelection"
            ):
                column_name = self._interior[
                    self._interior.GetSelection()
                ].page_name
            else:
                column_name = "subject"
        if column_name:
            self._interior.set_focus(column_name)

        patterns.Publisher().register_observer(
            self.on_item_removed,
            event_type=container.remove_item_event_type(),
            event_source=container,
        )
        patterns.Publisher().register_observer(
            self.on_item_removed, event_type="commandhistory.changed"
        )
        if len(self._items) == 1:
            patterns.Publisher().register_observer(
                self.on_subject_changed,
                event_type=self._items[0].subject_changed_event_type(),
                event_source=self._items[0],
            )
        self.Bind(wx.EVT_CLOSE, self.on_close_editor)

        # Note: We intentionally do NOT freeze viewers while the dialog
        # is open. Updates should propagate immediately so other windows
        # stay in sync. Controls fire EVT_VALUE_CHANGED on blur (user
        # edits) and from programmatic setters - AttributeSync commits
        # immediately.

        # Position and size handling is done by WindowGeometryTracker
        # which will center on parent if no saved position exists, or
        # restore the last saved position (must be on same monitor as
        # parent)
        self.__create_ui_commands()
        self.__dimensions_tracker = (
            windowdimensionstracker.WindowGeometryTracker(
                self,
                self._interior.settings_section(),
                parent=parent,
            )
        )
        if isinstance(self._interior, widgets.Notebook):
            # At its final size: the first frame shows tabs and fields,
            # not a gray window waiting for AGW's queued layouts
            self._interior.layout_now()

    def place(self):
        """Centred for the rules leaving the place to the system; the
        geometry tracker keeps the place through the first show."""
        wxhelper.centre(self)

    def __create_ui_commands(self):
        # Fixed keys, though a translation can show another in the menu
        # (docs/MASTER_SCHEDULER_REFACTOR.md, P109). The lists in an
        # editor have their own (Viewer.create_toolbar_ui_commands()).
        self.__new_effort_id = IdProvider.get()
        self.__next_tab_id = IdProvider.get()
        self.__prev_tab_id = IdProvider.get()
        table = wx.AcceleratorTable(
            [
                (wx.ACCEL_CMD, ord("Z"), wx.ID_UNDO),
                (wx.ACCEL_CMD, ord("Y"), wx.ID_REDO),
                (wx.ACCEL_CMD, ord("E"), self.__new_effort_id),
                (wx.ACCEL_CTRL, wx.WXK_TAB, self.__next_tab_id),
                (
                    wx.ACCEL_CTRL | wx.ACCEL_SHIFT,
                    wx.WXK_TAB,
                    self.__prev_tab_id,
                ),
            ]
        )
        self._interior.SetAcceleratorTable(table)
        # Bind tab navigation commands
        self._interior.Bind(
            wx.EVT_MENU, self.__on_next_tab, id=self.__next_tab_id
        )
        self._interior.Bind(
            wx.EVT_MENU, self.__on_prev_tab, id=self.__prev_tab_id
        )
        self.__undo_command = uicommand.EditUndo()
        self.__redo_command = uicommand.EditRedo()
        effort_page = self._interior.get_page("effort")
        effort_viewer = effort_page.viewer if effort_page else None
        self.__new_effort_command = uicommand.EffortNew(
            viewer=effort_viewer,
            task_list=self._task_file.tasks(),
            effort_list=self._task_file.efforts(),
        )
        self.__undo_command.bind(self._interior, wx.ID_UNDO)
        self.__redo_command.bind(self._interior, wx.ID_REDO)
        self.__new_effort_command.bind(self._interior, self.__new_effort_id)

    def __on_next_tab(self, event):
        """Handle Ctrl+Tab to move to next tab."""
        self._interior.advance_selection_forward()

    def __on_prev_tab(self, event):
        """Handle Ctrl+Shift+Tab to move to previous tab."""
        self._interior.advance_selection_backward()

    def create_interior(self):
        book = self.edit_book_class(
            self._panel,
            self._items,
            self._task_file,
            self.__items_are_new,
        )
        if isinstance(book, EditBook):
            # The pages report no best size, which would keep the editor
            # from shrinking; the first fit shows the largest one whole
            # (docs/WINDOW_GEOMETRY.md, Editors)
            book.SetMinSize(book.largest_page_size())
        return book

    def on_close_editor(self, event):
        # DO NOT call event.Skip() - we call Destroy() explicitly below.
        # Calling both is an anti-pattern: the default EVT_CLOSE handler
        # would run after Destroy(), accessing the dead dialog.
        self.Unbind(wx.EVT_CLOSE)
        self.__dimensions_tracker.save()
        self._interior.close_edit_book()
        patterns.Publisher().remove_observer(self.on_item_removed)
        patterns.Publisher().remove_observer(self.on_subject_changed)
        # On Mac OS X, the text control does not lose focus when
        # destroyed...
        if operating_system.is_mac():
            self._interior.SetFocusIgnoringChildren()
        # Clean up UICommands created in __create_ui_commands()
        self.__undo_command.unbind(self._interior, wx.ID_UNDO)
        self.__undo_command.remove_instance()
        self.__redo_command.unbind(self._interior, wx.ID_REDO)
        self.__redo_command.remove_instance()
        self.__new_effort_command.unbind(self._interior, self.__new_effort_id)
        self.__new_effort_command.remove_instance()
        IdProvider.put(self.__new_effort_id)
        IdProvider.put(self.__next_tab_id)
        IdProvider.put(self.__prev_tab_id)
        # Close any child Editor dialogs BEFORE Destroy(). Without
        # this, Destroy() cascades to children without sending
        # EVT_CLOSE, so their on_close_editor never runs - leaving
        # dangling observers and UICommands
        # that cause C++ segfaults.
        for child in list(self.GetChildren()):
            if isinstance(child, Editor) and child is not self:
                child.Close()
        # Hide first to stop GTK rendering, then destroy on next
        # idle cycle. Direct Destroy() crashes in C++ deferred
        # destruction with GTK popup widgets (PopupTransientWindow,
        # GTKPopupFrame). Separating hide from destroy lets pending
        # GTK events settle. Same pattern as PYTHON3_MIGRATION_1.md.
        self.Hide()
        patterns.later.soon(self, self._deferred_destroy)

    def _deferred_destroy(self):
        """Destroy the editor after one event loop iteration.
        Called later from on_close_editor to let GTK
        process pending events before C++ widget destruction."""
        try:
            if self:
                self.Destroy()
        except RuntimeError:
            log_step(
                "_deferred_destroy: already dead %x" % (id(self)),
                prefix="DEAD-OBJ",
            )

    def on_item_removed(self, event):
        """An item left a list, or the file changed (an action, undo,
        redo): the editor checks it still has what it edits."""
        if self:  # Prevent _wxPyDeadObject TypeError
            self.__call_after(self.__close_if_gone)

    def __close_if_gone(self):
        """Self-heal: close once the file no longer holds an item this
        editor edits (deleted, its creation undone, its owner gone). A
        filter hiding it is no reason."""
        # Run later: the editor may be closing by then
        if not self or self.IsBeingDeleted():
            log_step(
                "__close_if_gone: dialog already dead/deleting %x" % id(self),
                prefix="DEAD-OBJ",
            )
            return
        if not all(self._task_file.holds(item) for item in self.__held):
            self.Close()

    def on_subject_changed(self, event):
        self.SetTitle(self.__title())

    def __title(self):
        if len(self._items) > 1:
            # Indicate modal window for multi-item editing
            return (
                _("Editing Multiple %s - Modal Window") % self.item_type_plural
            )
        else:
            return self.singular_title % self._items[0].subject()


class TaskEditor(Editor):
    singular_title = _("%s (Task)")
    item_type_plural = _("Tasks")
    edit_book_class = TaskEditBook


class CategoryEditor(Editor):
    singular_title = _("%s (Category)")
    item_type_plural = _("Categories")
    edit_book_class = CategoryEditBook


class NoteEditor(Editor):
    singular_title = _("%s (Note)")
    item_type_plural = _("Notes")
    edit_book_class = NoteEditBook


class AttachmentEditor(Editor):
    singular_title = _("%s (Attachment)")
    item_type_plural = _("Attachments")
    edit_book_class = AttachmentEditBook


class EffortEditor(Editor):
    singular_title = _("%s (Effort)")
    item_type_plural = _("Efforts")
    edit_book_class = EffortEditBook

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._align_preview_button()

    def create_buttons(self):
        """The Preview toggle bottom left in the Close button's row
        (docs/MARKDOWN.md): the effort editor has no Description label
        to hang it under."""
        buttons = super().create_buttons()
        close = wxhelper.get_dialog_button(buttons, wx.ID_OK)
        self._preview_button = _preview_toggle_button(
            close.GetParent(), self.on_preview_toggle
        )
        self._preview_button.MoveBeforeInTabOrder(close)
        shown = len(self._items) == 1 and self._items[0].is_preview_shown()
        _label_preview_button(self._preview_button, shown)
        buttons.Insert(0, self._preview_button, 0, wx.ALIGN_CENTER_VERTICAL)
        self._interior.entries()["description"].Bind(
            widgets.EVT_PREVIEW_TOGGLED, self.on_preview_toggled
        )
        return buttons

    def _align_preview_button(self):
        """Line the button row up with the page: the toggle starts where
        the description box starts and Close ends where it ends. The
        row sits outside the page and its margins, so both edges are
        measured, not guessed."""
        box = self._interior.entries()["description"]
        left = 0
        window = box
        while window is not self:
            left += window.GetPosition().x
            window = window.GetParent()
        item = self._buttons.GetItem(0)
        item.SetFlag(wx.ALIGN_CENTER_VERTICAL | wx.LEFT)
        item.SetBorder(max(left - self._buttons.GetPosition().x, 0))
        self.Layout()
        close = wxhelper.get_dialog_button(self._buttons, wx.ID_OK)
        overshoot = (
            close.GetPosition().x
            + close.GetSize().width
            - (left + box.GetSize().width)
        )
        row = self.GetSizer().GetItem(self._buttons)
        if overshoot > 0 and row is not None:
            row.SetBorder(row.GetBorder() + overshoot)
            self.Layout()

    def on_preview_toggle(self, event):
        description = self._interior.entries()["description"]
        show = not description.is_preview()
        _label_preview_button(self._preview_button, show)
        description.set_preview(show)
        if len(self._items) == 1:
            self._items[0].show_preview(show)

    def on_preview_toggled(self, event):
        """F2 swapped the preview in the shared box: keep the
        button and the remembered state in step with it."""
        show = event.GetValue()
        _label_preview_button(self._preview_button, show)
        if len(self._items) == 1:
            self._items[0].show_preview(show)
