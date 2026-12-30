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

from taskcoachlib.patterns import ObservableList
from taskcoachlib.i18n import _


class AttachmentList(ObservableList):
    new_item_menu_text = _("New attachment...")
    new_item_help_text = _("Insert a new attachment")
    open_item_menu_text = _("Open attachment")
    open_item_help_text = _("Open the selected attachments")
