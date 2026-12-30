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
from taskcoachlib import render
from taskcoachlib.domain import date
from taskcoachlib.tools import names
import io


def extended_with_ancestors(selection):
    extended_selection = selection[:]
    for item in selection:
        for ancestor in item.ancestors():
            if ancestor not in extended_selection:
                extended_selection.append(ancestor)
    return extended_selection


class RowBuilder:
    date_and_time_column_headers = {
        "actualStartDateTime": [
            _("Actual start date"),
            _("Actual start time"),
        ],
        "plannedStartDateTime": [
            _("Planned start date"),
            _("Planned start time"),
        ],
        "dueDateTime": [_("Due date"), _("Due time")],
        "completionDateTime": [_("Completion date"), _("Completion time")],
        "reminder": [_("Reminder date"), _("Reminder time")],
        "creationDateTime": [_("Creation date"), _("Creation time")],
        "period": [
            _("Period start date"),
            _("Period start time"),
            _("Period end date"),
            _("Period end time"),
        ],
    }

    def __init__(self, columns, is_tree, separate_date_and_time_columns):
        self.__columns = columns
        self.__separate_date_and_time_columns = separate_date_and_time_columns
        if is_tree:
            self.indent = lambda item: " " * len(item.ancestors())
        else:
            self.indent = lambda item: ""

    def header_row(self):
        headers = []
        for column in self.__columns:
            if self.should_split_date_and_time(column):
                headers.extend(
                    self.date_and_time_column_headers[column.name()]
                )
            else:
                headers.append(column.header())
        return headers

    def item_row(self, item):
        row = []
        for column in self.__columns:
            if self.should_split_date_and_time(column):
                row.extend(self.split_date_and_time(column, item))
            elif column.name() == "notes":

                def render_notes(notes, indent=0):
                    bf = io.StringIO()
                    spaces = "  " * indent
                    for note in sorted(notes, key=lambda note: note.subject()):
                        bf.write(
                            "%s%s\n%s%s\n"
                            % (
                                spaces,
                                note.subject(),
                                spaces,
                                note.description(),
                            )
                        )
                        bf.write(render_notes(note.children(), indent + 1))
                    return bf.getvalue()

                row.append(render_notes(item.notes()))
            elif column.name() == "attachments":
                row.append(
                    "\n".join(
                        sorted(
                            [
                                attachment.subject()
                                for attachment in item.attachments()
                            ]
                        )
                    )
                )
            else:
                row.append(column.render(item, human_readable=False))
        row[0] = self.indent(item) + row[0]
        return row

    def should_split_date_and_time(self, column):
        return (
            self.__separate_date_and_time_columns
            and column.name() in self.date_and_time_column_headers
        )

    def split_date_and_time(self, column, item):
        if column.name() == "period":
            return self.__split_date_and_time(
                item.get_start()
            ) + self.__split_date_and_time(item.get_stop())
        return self.__split_date_and_time(
            getattr(item, names.snake_case(column.name()))()
        )

    def __split_date_and_time(self, date_time):
        if date_time == date.DateTime() or date_time is None:
            return "", ""
        return render.date(date_time), render.time(date_time)

    def item_rows(self, items):
        return [self.item_row(item) for item in items]

    def rows(self, items):
        return [self.header_row()] + self.item_rows(items)


def viewer2csv(
    viewer,
    selection_only=False,
    separate_date_and_time_columns=False,
    columns=None,
):
    """Convert the items displayed by a viewer into a list of rows,
    where each row consists of a list of values. If the viewer is in
    tree mode, indent the first value (typically the subject of the
    item) to indicate the depth of the item in the tree."""

    is_tree = viewer.is_tree_viewer()
    columns = columns or viewer.visible_columns()
    row_builder = RowBuilder(columns, is_tree, separate_date_and_time_columns)
    items = viewer.visible_items()
    if selection_only:
        items = [item for item in items if viewer.isselected(item)]
        if is_tree:
            items = extended_with_ancestors(items)
    return row_builder.rows(items)
