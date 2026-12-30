"""
Task Coach - Your friendly task manager
Copyright (C) 2004-2016 Task Coach developers <developers@taskcoach.org>
Copyright (C) 2008 Rob McMullen <rob.mcmullen@gmail.com>
Copyright (C) 2008 Thomas Sonne Olesen <tpo@sonnet.dk>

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

from taskcoachlib import command, patterns, widgets, domain, render
from taskcoachlib.config import settings
from taskcoachlib.domain import effort, date
from taskcoachlib.domain.base import filter
from taskcoachlib.gui import uicommand, dialog
import taskcoachlib.gui.menu
from taskcoachlib.i18n import _
from . import base
from . import mixin
from . import refresher
import wx


class EffortViewer(
    base.ListViewer,
    mixin.FilterableViewerForCategorizablesMixin,
    mixin.SortableViewerForEffortMixin,
    mixin.SearchableViewerMixin,
    base.SortableViewerWithColumns,
):
    default_title = _("Effort")
    default_bitmap = "nuvola_apps_clock"
    core_object_type = "efforts"
    sorter_class = effort.EffortSorter

    def __init__(self, parent, task_file, *args, **kwargs):
        kwargs.setdefault("settings_section", "effortviewer")
        self.__tasks_to_show_effort_for = kwargs.pop(
            "tasks_to_show_effort_for", []
        )
        self.aggregation = (
            "details"  # Temporary value, will be properly set below
        )
        self.__hidden_weekday_columns = []
        self.__hidden_total_columns = []
        self.__parent_row_filter = None
        self.__domain_objects_to_view = None
        super().__init__(parent, task_file, *args, **kwargs)
        self.second_refresher = refresher.SecondRefresher(
            self, effort.Effort.tracking_changed_event_type()
        )
        self.aggregation = self.options.aggregation
        self.__init_mode_toolbar_ui_commands()
        # Effort rows show their task's styles, path and categories
        for event_type in effort.Effort.effective_style_event_types() + (
            domain.task.Task.subject_changed_event_type(),
            domain.task.Task.category_added_event_type(),
            domain.task.Task.category_removed_event_type(),
            domain.task.Task.category_subject_changed_event_type(),
        ):
            self.register_observer(
                self.on_attribute_changed, event_type=event_type
            )
        # Start and stop change an effort's period and time spent
        for event_type in (
            effort.Effort.start_changed_event_type(),
            effort.Effort.stop_changed_event_type(),
        ):
            self.register_observer(
                self.on_attribute_changed, event_type=event_type
            )
        for option in ("round", "alwaysroundup", "consolidateeffortspertask"):
            self.register_observer(
                self.on_rounding_changed,
                event_type="%s.%s" % (self.settings_section(), option),
            )

    def selectable_columns(self):
        columns = list()
        for column in self.columns():
            if (
                column.name().startswith("total")
                and self.aggregation == "details"
            ):
                continue
            if (
                column.name()
                in [
                    "monday",
                    "tuesday",
                    "wednesday",
                    "thursday",
                    "friday",
                    "saturday",
                    "sunday",
                ]
                and self.aggregation != "week"
            ):
                continue
            columns.append(column)
        return columns

    def tasks_to_show_effort_for(self):
        return self.__tasks_to_show_effort_for

    def on_rounding_changed(self, event):
        self.__init_rounding_toolbar_ui_commands()
        self.refresh()

    def __init_mode_toolbar_ui_commands(self):
        self.aggregation_ui_command.set_choice(self.aggregation)
        self.__init_rounding_toolbar_ui_commands()

    def __init_rounding_toolbar_ui_commands(self):
        aggregated = self.is_showing_aggregated_effort()
        rounding = self.__round_precision() if aggregated else 0
        self.rounding_ui_command.set_choice(rounding)
        self.rounding_ui_command.enable(aggregated)
        self.always_round_up_ui_command.set_value(self.__always_round_up())
        self.always_round_up_ui_command.enable(aggregated and rounding != 0)
        self.consolidate_efforts_per_task_ui_command.set_value(
            self.__consolidate_efforts_per_task()
        )
        self.consolidate_efforts_per_task_ui_command.enable(
            aggregated and rounding != 0
        )

    def domain_objects_to_view(self):
        if self.__domain_objects_to_view is None:
            if self.__displaying_new_tasks():
                tasks = self.tasks_to_show_effort_for()
            else:
                tasks = domain.base.SelectedItemsFilter(
                    self.task_file.tasks(),
                    selected_items=self.tasks_to_show_effort_for(),
                )
            self.__domain_objects_to_view = tasks
        return self.__domain_objects_to_view

    def __displaying_new_tasks(self):
        return any(
            [
                task not in self.task_file.tasks()
                for task in self.tasks_to_show_effort_for()
            ]
        )

    def detach(self):
        super().detach()
        self.second_refresher.remove_instance()

    def is_showing_effort(self):
        return True

    def get_supported_paste_types(self):
        return (effort.Effort,)

    def paste_item_command(self):
        """Paste efforts from clipboard to the target task.

        When this viewer is showing efforts for a specific task (e.g.,
        in task editor), pasted efforts are added to that task.
        """
        from taskcoachlib.command.clipboard import Clipboard

        tasks = self.tasks_to_show_effort_for()
        if tasks:
            # Paste to the specific task this viewer is showing efforts
            # for
            target_task = (
                list(tasks)[0] if hasattr(tasks, "__iter__") else tasks
            )
            return command.AddEffortCommand(
                None, [target_task], efforts=Clipboard().items_to_paste()
            )
        # Fall back to generic paste when no specific target task
        return super().paste_item_command()

    def refresh_changed_items(self, items):
        """Refresh the rows of the changed efforts and of the changed
        tasks' efforts."""
        tasks = {each for each in items if hasattr(each, "efforts")}
        rows = [each for each in items if each not in tasks]
        if self.aggregation == "details":
            rows.extend(each for task in tasks for each in task.efforts())
        elif tasks:
            rows.extend(
                each for each in self.presentation() if each.task() in tasks
            )
        super().refresh_changed_items(rows)

    def set_aggregation(self, aggregation):
        """Change the aggregation mode. Can be one of 'details', 'day',
        'week' and 'month'."""
        assert aggregation in ("details", "day", "week", "month")
        self.options.aggregation = aggregation
        self.aggregation = aggregation
        self._refresh()
        patterns.Event(self.view_settings_changed_event_type(), self).send()

    def _refresh(self, clear=False):
        if clear:
            self.__domain_objects_to_view = None
        # Before the rows change: deselecting asks wx for the row's
        # text, which the new presentation may not have (P232)
        self.clear_selection()
        self.set_presentation(
            self.create_sorter(
                self.create_filter(self.domain_objects_to_view())
            )
        )
        self.second_refresher.update_presentation()
        self.register_presentation_observers()
        # If the widget is auto-resizing columns, turn it off
        # temporarily to make removing/adding columns faster
        auto_resizing = self.widget.IsAutoResizing()
        if auto_resizing:
            self.widget.toggle_auto_resizing(False)
        # Refresh first so that the list control doesn't think there are
        # more efforts than there really are when switching from
        # aggregate mode to detail mode.
        self.refresh()
        self._show_weekday_columns(show=self.aggregation == "week")
        self._show_total_columns(show=self.aggregation != "details")
        if auto_resizing:
            self.widget.toggle_auto_resizing(True)
        self.__init_rounding_toolbar_ui_commands()

    def is_showing_aggregated_effort(self):
        return self.aggregation != "details"

    def create_filter(self, task_list):
        """Return a class that filters the original list. In this case
        we create an effort aggregator that aggregates the effort
        records in the task_list, either individually (i.e. no
        aggregation), per day, per week, or per month."""
        aggregation = self.options.aggregation
        category_filter = super().create_filter(task_list)
        rows = self.create_aggregator(category_filter, aggregation)
        self.__parent_row_filter = None
        if aggregation != "details":
            rows = self.__parent_row_filter = effort.ParentRowFilter(
                rows, keep_parent_rows=self.__shows_total_column
            )
        search_filter = filter.SearchFilter(rows)
        return search_filter

    def __shows_total_column(self):
        """Return whether a column adding in subtasks is shown."""
        return any(name.startswith("total") for name in self.options.columns)

    def show_column(self, column, show=True, refresh=True):
        super().show_column(column, show, refresh)
        if self.__parent_row_filter is not None and column.name().startswith(
            "total"
        ):
            self.__parent_row_filter.reset()

    def create_aggregator(self, task_list, aggregation):
        """Return an instance of a class that aggregates the effort
        records in the task_list, either:
        - individually (aggregation == 'details'),
        - per day (aggregation == 'day'),
        - per week ('week'), or
        - per month ('month')."""
        if aggregation == "details":
            aggregator = effort.EffortList(task_list)
        else:
            aggregator = effort.EffortAggregator(
                task_list, aggregation=aggregation
            )
        return aggregator

    def create_widget(self):
        image_list = self.create_image_list()  # Has side-effects
        self._columns = self.ordered_columns(self._create_columns())
        item_popup_menu = taskcoachlib.gui.menu.EffortPopupMenu(
            self.parent,
            self.task_file.tasks(),
            self.task_file.efforts(),
            self,
        )
        column_popup_menu = taskcoachlib.gui.menu.EffortViewerColumnPopupMenu(
            self
        )
        self._popup_menus.extend([item_popup_menu, column_popup_menu])
        widget = widgets.VirtualListCtrl(
            self,
            self.columns(),
            self.on_select,
            uicommand.Edit(viewer=self),
            item_popup_menu,
            column_popup_menu,
            resizeable_column=1,
            **self.widget_creation_keyword_arguments()
        )
        widget.SetImageList(image_list, wx.IMAGE_LIST_SMALL)
        return widget

    def fill_column_name(self):
        return "task"

    def _create_columns(self):
        kwargs = dict(resize_callback=self.on_resize_column)

        return (
            [
                widgets.Column(
                    name,
                    column_header,
                    event_type,
                    render_callback=render_callback,
                    sort_callback=sort_callback,
                    width=self.get_column_width(name),
                    **kwargs
                )
                for (
                    name,
                    column_header,
                    event_type,
                    render_callback,
                    sort_callback,
                ) in [
                    (
                        "period",
                        _("Period"),
                        effort.Effort.duration_changed_event_type(),
                        self.__render_period,
                        uicommand.ViewerSortByCommand(
                            viewer=self, value="period"
                        ),
                    ),
                    (
                        "task",
                        _("Task"),
                        effort.Effort.task_changed_event_type(),
                        lambda effort: effort.task().subject(recursive=True),
                        None,
                    ),
                    (
                        "description",
                        _("Description"),
                        effort.Effort.description_changed_event_type(),
                        lambda effort: effort.description(),
                        None,
                    ),
                ]
            ]
            + [
                widgets.Column(
                    "categories",
                    _("Categories"),
                    width=self.get_column_width("categories"),
                    render_callback=self.render_categories,
                    **kwargs
                )
            ]
            + [
                widgets.Column(
                    name,
                    column_header,
                    event_type,
                    width=self.get_column_width(name),
                    render_callback=render_callback,
                    alignment=wx.LIST_FORMAT_RIGHT,
                    **kwargs
                )
                for name, column_header, event_type, render_callback in [
                    (
                        "timeSpent",
                        _("Time spent"),
                        effort.Effort.duration_changed_event_type(),
                        self.__render_time_spent,
                    ),
                    (
                        "totalTimeSpent",
                        _("Total time spent"),
                        effort.Effort.duration_changed_event_type(),
                        self.__render_total_time_spent,
                    ),
                    (
                        "revenue",
                        _("Revenue"),
                        effort.Effort.revenue_changed_event_type(),
                        self.__render_revenue,
                    ),
                    (
                        "totalRevenue",
                        _("Total revenue"),
                        effort.Effort.revenue_changed_event_type(),
                        self.__render_total_revenue,
                    ),
                ]
            ]
            + [
                widgets.Column(
                    name,
                    column_header,
                    event_type,
                    render_callback=render_callback,
                    alignment=wx.LIST_FORMAT_RIGHT,
                    width=self.get_column_width(name),
                    **kwargs
                )
                for name, column_header, event_type, render_callback in [
                    (
                        "monday",
                        _("Monday"),
                        effort.Effort.duration_changed_event_type(),
                        lambda effort: self.__render_time_spent_on_day(
                            effort, 0
                        ),
                    ),
                    (
                        "tuesday",
                        _("Tuesday"),
                        effort.Effort.duration_changed_event_type(),
                        lambda effort: self.__render_time_spent_on_day(
                            effort, 1
                        ),
                    ),
                    (
                        "wednesday",
                        _("Wednesday"),
                        effort.Effort.duration_changed_event_type(),
                        lambda effort: self.__render_time_spent_on_day(
                            effort, 2
                        ),
                    ),
                    (
                        "thursday",
                        _("Thursday"),
                        effort.Effort.duration_changed_event_type(),
                        lambda effort: self.__render_time_spent_on_day(
                            effort, 3
                        ),
                    ),
                    (
                        "friday",
                        _("Friday"),
                        effort.Effort.duration_changed_event_type(),
                        lambda effort: self.__render_time_spent_on_day(
                            effort, 4
                        ),
                    ),
                    (
                        "saturday",
                        _("Saturday"),
                        effort.Effort.duration_changed_event_type(),
                        lambda effort: self.__render_time_spent_on_day(
                            effort, 5
                        ),
                    ),
                    (
                        "sunday",
                        _("Sunday"),
                        effort.Effort.duration_changed_event_type(),
                        lambda effort: self.__render_time_spent_on_day(
                            effort, 6
                        ),
                    ),
                ]
            ]
            + [
                widgets.Column(
                    "id",
                    _("ID"),
                    width=self.get_column_width("id"),
                    render_callback=lambda effort: effort.id(),
                    sort_callback=uicommand.ViewerSortByCommand(
                        viewer=self, value="id"
                    ),
                    **kwargs
                )
            ]
        )

    def _show_weekday_columns(self, show=True):
        if show:
            columns_to_show = self.__hidden_weekday_columns[:]
            self.__hidden_weekday_columns = []
        else:
            self.__hidden_weekday_columns = columns_to_show = [
                column
                for column in self.visible_columns()
                if column.name()
                in [
                    "monday",
                    "tuesday",
                    "wednesday",
                    "thursday",
                    "friday",
                    "saturday",
                    "sunday",
                ]
            ]
        for column in columns_to_show:
            self.show_column(column, show, refresh=False)

    def _show_total_columns(self, show=True):
        if show:
            columns_to_show = self.__hidden_total_columns[:]
            self.__hidden_total_columns = []
        else:
            self.__hidden_total_columns = columns_to_show = [
                column
                for column in self.visible_columns()
                if column.name().startswith("total")
            ]
        for column in columns_to_show:
            self.show_column(column, show, refresh=False)

    def get_column_ui_commands(self):
        # Create new UI commands every time since the UI commands depend
        # on the aggregation mode
        column_ui_commands = [
            uicommand.ToggleAutoColumnResizing(viewer=self),
            uicommand.Separator(),
            uicommand.ViewColumn(
                menu_text=_("&Description"),
                help_text=_("Show/hide description column"),
                setting="description",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menu_text=_("&Categories"),
                help_text=_("Show/hide categories column"),
                setting="categories",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menu_text=_("&Time spent"),
                help_text=_("Show/hide time spent column"),
                setting="timeSpent",
                viewer=self,
            ),
            uicommand.ViewColumn(
                menu_text=_("&Revenue"),
                help_text=_("Show/hide revenue column"),
                setting="revenue",
                viewer=self,
            ),
        ]
        if self.aggregation != "details":
            column_ui_commands.insert(
                5,
                uicommand.ViewColumn(
                    menu_text=_("&Total time spent"),
                    help_text=_("Show/hide total time spent column"),
                    setting="totalTimeSpent",
                    viewer=self,
                ),
            )
            column_ui_commands.insert(
                7,
                uicommand.ViewColumn(
                    menu_text=_("&Total revenue"),
                    help_text=_("Show/hide total revenue column"),
                    setting="totalRevenue",
                    viewer=self,
                ),
            )
        if self.aggregation == "week":
            column_ui_commands.append(
                uicommand.ViewColumns(
                    menu_text=_("Effort per weekday"),
                    help_text=_("Show/hide time spent per weekday columns"),
                    setting=[
                        "monday",
                        "tuesday",
                        "wednesday",
                        "thursday",
                        "friday",
                        "saturday",
                        "sunday",
                    ],
                    viewer=self,
                )
            )
        column_ui_commands.append(
            uicommand.ViewColumn(
                menu_text=_("&ID"),
                help_text=_("Show/hide ID column"),
                setting="id",
                viewer=self,
            )
        )
        return column_ui_commands

    def create_creation_toolbar_ui_commands(self):
        return (
            uicommand.EffortNew(
                viewer=self,
                effort_list=self.presentation(),
                task_list=self.task_file.tasks(),
            ),
        )

    def create_action_toolbar_ui_commands(self):
        tasks = self.task_file.tasks()
        return (
            uicommand.EffortStartForEffort(viewer=self, task_list=tasks),
            uicommand.EffortStop(
                viewer=self,
                effort_list=self.task_file.efforts(),
                task_list=tasks,
            ),
        )

    def create_mode_toolbar_ui_commands(self):
        # These are instance variables so that the choice can be changed
        # programmatically
        self.aggregation_ui_command = uicommand.EffortViewerAggregationChoice(
            viewer=self
        )
        self.rounding_ui_command = uicommand.RoundingPrecision(viewer=self)
        self.always_round_up_ui_command = uicommand.AlwaysRoundUp(viewer=self)
        self.consolidate_efforts_per_task_ui_command = (
            uicommand.ConsolidateEffortsPerTask(viewer=self)
        )
        return (
            self.aggregation_ui_command,
            self.rounding_ui_command,
            self.always_round_up_ui_command,
            self.consolidate_efforts_per_task_ui_command,
        )

    def supports_rounding(self):
        return True

    def get_rounding_ui_commands(self):
        return (
            [
                uicommand.AlwaysRoundUp(viewer=self),
                uicommand.Separator(),
            ]
            + [
                uicommand.ConsolidateEffortsPerTask(viewer=self),
                uicommand.Separator(),
            ]
            + [
                uicommand.RoundBy(
                    menu_text=menu_text,
                    value=value,
                    viewer=self,
                )
                for (menu_text, value) in zip(
                    uicommand.RoundingPrecision.choice_labels,
                    uicommand.RoundingPrecision.choice_data,
                )
            ]
        )

    def has_modes(self):
        return True

    def get_mode_ui_commands(self):
        return [
            uicommand.DisabledLabel(_("Effort aggregation")),
            uicommand.Separator(),
        ] + [
            uicommand.EffortViewerAggregationOption(
                menu_text=menu_text,
                value=value,
                viewer=self,
            )
            for (menu_text, value) in zip(
                uicommand.EffortViewerAggregationChoice.choice_labels,
                uicommand.EffortViewerAggregationChoice.choice_data,
            )
        ]

    def get_item_images(self, index, column=0):
        return {wx.TreeItemIcon_Normal: -1}

    def curselection(self):
        selection = super().curselection()
        if self.aggregation != "details":
            selection = [
                an_effort
                for composite_effort in selection
                for an_effort in composite_effort
            ]
        return selection

    def isselected(self, item):
        """When this viewer is in aggregation mode, L{curselection}
        returns the actual underlying L{Effort} objects instead of
        aggregates. This is a problem e.g. when exporting only a
        selection, since items we're iterating over (aggregates) are
        never in curselection(). This method is used instead. It just
        ignores the overridden version of curselection."""

        return item in super().curselection()

    def __sum_time_spent(self, efforts):
        td = date.TimeDelta()
        for an_effort in efforts:
            td = td + an_effort.time_spent()

        sum_time_spent = render.time_spent(
            td,
            show_seconds=self.__show_seconds(),
            decimal=settings.feature.decimal_time,
        )

        if sum_time_spent == "":
            if settings.feature.decimal_time:
                sum_time_spent = "0.0"
            elif self.__show_seconds():
                sum_time_spent = "0:00:00"
            else:
                sum_time_spent = "0:00"
        return sum_time_spent

    def status_messages(self):
        # Each effort once: a Total row holds those of its period's
        # other rows, a parent's row its subtasks' too
        selected = set(self.curselection())
        visible = [row for row in self.presentation() if not row.is_total()]
        status1 = _(
            "Effort: %d selected, %d visible, %d total. Time spent: %s "
            "selected, %s visible, %s total"
        ) % (
            len(selected),
            len(self.presentation()),
            len(self.task_file.efforts()),
            self.__sum_time_spent(selected),
            self.__sum_time_spent(visible),
            self.__sum_time_spent(self.task_file.efforts()),
        )
        status2 = (
            _("Status: %d tracking") % self.presentation().nr_being_tracked()
        )
        return status1, status2

    def new_item_dialog(self, *args, **kwargs):
        selected_tasks = kwargs.get("selected_tasks", [])
        icon_id = kwargs.get("icon_id", "nuvola_actions_document-new")
        if not selected_tasks:
            subject_decorated_task_list = [
                (task.subject(recursive=True), task)
                for task in self.tasks_to_show_effort_for()
            ]
            subject_decorated_task_list.sort()  # Sort by subject
            selected_tasks = [subject_decorated_task_list[0][1]]
        return super().new_item_dialog(selected_tasks, icon_id=icon_id)

    def item_editor_class(self):
        return dialog.editor.EffortEditor

    def new_item_command_class(self):
        return command.NewEffortCommand

    def new_sub_item_command_class(self):
        pass  # efforts are not composite.

    def delete_item_command_class(self):
        return command.DeleteEffortCommand

    # Rendering

    period_renderers = dict(
        details=lambda an_effort, human_readable=True: render.date_time_period(
            an_effort.get_start(),
            an_effort.get_stop(),
            human_readable=human_readable,
        ),
        day=lambda an_effort, human_readable=True: render.date(
            an_effort.get_start(), human_readable=human_readable
        ),
        week=lambda an_effort, human_readable=True: render.week_number(
            an_effort.get_start()
        ),
        month=lambda an_effort, human_readable=True: render.month(
            an_effort.get_start()
        ),
    )

    def __render_period(self, an_effort, human_readable=True):
        """Return the period the effort belongs to. This depends on the
        current aggregation. When rendering for on-screen display and
        the period is the same as the previous record, an empty string
        is returned to avoid visual repetition. When exporting
        (human_readable is False) the full period is always rendered,
        both because the effort may not be part of the viewer's
        presentation (e.g. exporting all efforts) and because blank
        period cells make the exported data harder to process."""
        if human_readable and self.__has_repeated_period(an_effort):
            return ""
        return self.period_renderers[self.aggregation](
            an_effort, human_readable=human_readable
        )

    def __has_repeated_period(self, an_effort):
        """Return whether the effort has the same period as the previous
        effort record."""
        index = self.presentation().index(an_effort)
        previous_effort = index > 0 and self.presentation()[index - 1] or None
        if not previous_effort:
            return False
        if an_effort.get_start() != previous_effort.get_start():
            # Starts are not equal, so period cannot be repeated
            return False
        if self.is_showing_aggregated_effort():
            # Starts and length of period are equal, so period is
            # repeated
            return True
        # If we get here, we are in details mode and the starts are
        # equal
        # Period can only be repeated when the stop times are also equal
        return an_effort.get_stop() == previous_effort.get_stop()

    def __render_time_spent(self, an_effort):
        """Return a rendered version of the effort time spent."""
        if isinstance(an_effort, effort.BaseCompositeEffort):
            time_spent = an_effort.total_time_spent(
                rounding=self.__round_precision(),
                round_up=self.__always_round_up(),
            )
        else:
            time_spent = an_effort.time_spent()
        # Check for aggregation because we never round in details mode
        if self.is_showing_aggregated_effort():
            time_spent = self.__round_time_spent(time_spent)
            show_seconds = self.__show_seconds()
        else:
            show_seconds = True
        return render.time_spent(
            time_spent,
            show_seconds=show_seconds,
            decimal=settings.feature.decimal_time,
        )

    def __render_total_time_spent(self, an_effort):
        """Return a rendered version of the total time spent (aggregated
        mode only)."""
        total_time_spent = an_effort.total_time_spent(
            recursive=True,
            rounding=self.__round_precision(),
            round_up=self.__always_round_up(),
            consolidate=self.__consolidate_efforts_per_task(),
        )
        return render.time_spent(
            total_time_spent,
            show_seconds=self.__show_seconds(),
            decimal=settings.feature.decimal_time,
        )

    def __render_time_spent_on_day(self, an_effort, day_offset):
        """Return a rendered version of the time spent on a specific
        day."""
        if self.aggregation != "week":
            time_spent = date.TimeDelta()
        elif isinstance(an_effort, effort.BaseCompositeEffort):
            time_spent = an_effort.total_time_spent_for_day(
                day_offset,
                rounding=self.__round_precision(),
                round_up=self.__always_round_up(),
                consolidate=self.__consolidate_efforts_per_task(),
            )
        else:
            time_spent = an_effort.time_spent()
        return render.time_spent(
            self.__round_time_spent(time_spent),
            show_seconds=self.__show_seconds(),
            decimal=settings.feature.decimal_time,
        )

    def get_item_tooltip_data(self, item):
        result = super().get_item_tooltip_data(item)
        if isinstance(item, effort.CompositeEffort) and len(item):
            details = [_("Details:")]
            for the_effort in item:
                details.append(
                    "%s (%s)"
                    % (
                        render.date_time_period(
                            the_effort.get_start(),
                            the_effort.get_stop(),
                            human_readable=True,
                        ),
                        self.__render_time_spent(the_effort),
                    )
                )
            result.append((None, details))
        return result

    @staticmethod
    def __render_revenue(an_effort):
        """Return the revenue of the effort as a monetary value."""
        return render.monetary_amount(an_effort.revenue())

    @staticmethod
    def __render_total_revenue(an_effort):
        """Return the total revenue of the effort as a monetary
        value."""
        return render.monetary_amount(an_effort.revenue(recursive=True))

    def __round_time_spent(self, time_spent):
        """Round time spent with the current precision and direction."""
        return time_spent.round(
            seconds=self.__round_precision(),
            always_up=self.__always_round_up(),
        )

    def __show_seconds(self):
        """Return whether the viewer is showing seconds as part of
        durations."""
        return self.__round_precision() == 0

    def __round_precision(self):
        """Return with what precision the viewer is rounding
        durations."""
        return self.options.round

    def __always_round_up(self):
        """Return whether durations are always rounded up or not."""
        return self.options.alwaysroundup

    def __consolidate_efforts_per_task(self):
        """Return whether task efforts are consolidated before
        rounding."""
        return self.options.consolidateeffortspertask


class EffortViewerForSelectedTasks(EffortViewer):
    default_title = _("Effort for selected task(s)")

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("settings_section", "effortviewerforselectedtasks")
        self.__viewer_container = kwargs.pop("viewer_container")
        active_viewer = self.__viewer_container.active_viewer()
        self.__current_task_viewer = (
            active_viewer
            if active_viewer is not None and active_viewer.is_showing_tasks()
            else None
        )
        super().__init__(*args, **kwargs)
        # After the window exists: its subscriptions end with it
        patterns.Publisher().register_observer(
            self.on_task_selection_changed,
            event_type=self.__viewer_container.all_viewers_status_event_type(),
            event_source=self.__viewer_container,
        )

    def tasks_to_show_effort_for(self):
        if self.__current_task_viewer is not None:
            return domain.task.TaskList(
                self.__current_task_viewer.curselection()
            )
        return []

    def on_task_selection_changed(self, event):
        viewer = event.value()
        if viewer.is_showing_tasks():
            self.__current_task_viewer = viewer
            self._refresh(clear=True)
