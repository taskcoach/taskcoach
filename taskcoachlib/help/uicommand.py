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

from taskcoachlib.i18n import _
from taskcoachlib import meta

# Help texts for menu items and toolbar buttons (so called uicommands).
# At the moment this lists mostly the uicommands that have a keyboard
# shortcut because we need to be able to reuse the help text in the help
# dialog.

add_attachment = _(
    "Browse for files to add as attachment to the selected item(s)"
)
add_note = _("Add a note to the selected item(s)")
category_new = _("Insert a new category")
edit_cut = _("Cut the selected item(s) to the clipboard")
edit_copy = _("Copy the selected item(s) to the clipboard")
edit_deselect_all = _("Deselect all items")
edit_paste = _("Paste item(s) from the clipboard")
edit_paste_as_subitem = _(
    "Paste item(s) from the clipboard as subitem of the selected item"
)
edit_preferences = _("Edit preferences")
edit_redo = _("Redo the last command that was undone")
edit_select_all = _("Select all items in the current view")
edit_undo = _("Undo the last command")
effort_new = _("Add an effort period to the selected task(s)")
effort_start = _("Start tracking effort for the selected task(s)")
effort_stop_or_resume = _("Stop tracking effort or resume tracking effort")
effort_stop_all = _("Stop tracking effort for all tracked tasks")
effort_stop_selected = _("Stop tracking effort for the selected tasks")
file_close = _("Close the current file")
file_quit = _("Exit %s") % meta.name
file_open = _("Open a %s file") % meta.name
file_save = _("Save the current file")
file_save_as = _("Save the current file under a new name")
help = _("Help about the program")
mail_item = _("Mail the selected item(s), using your default mailer")
note_new = _("Insert a new note")
open_all_attachments = _("Open all attachments of the selected item(s)")
open_all_notes = _("Open all notes of the selected item(s)")
print_ = _("Print the current file")
print_page_setup = _("Setup the characteristics of the printer page")
reset_filter = _("Show all items (reset all filters)")
reset_category_filter = _("Show all items regardless of category")
search = _("Move keyboard focus from viewer to search control")
task_decrease_priority = _("Decrease the priority of the selected task(s)")
task_increase_priority = _("Increase the priority of the selected task(s)")
task_max_priority = _("Make the selected task(s) the highest priority task(s)")
task_min_priority = _("Make the selected task(s) the lowest priority task(s)")
task_new = _("Insert a new task")
view_collapse_all = _("Collapse all items with subitems")
view_expand_all = _("Expand all items with subitems")
view_next_viewer = _("Activate the next open viewer")
view_previous_viewer = _("Activate the previous open viewer")
