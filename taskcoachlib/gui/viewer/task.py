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

import math
import wx.lib.agw.piectrl
from taskcoachlib.gui.icons.icon_library import icon_catalog, LIST_ICON_SIZE
from taskcoachlib.gui.icons import image_list_cache
from taskcoachlib import command, widgets, render, patterns
from taskcoachlib.config import settings
from taskcoachlib.domain import task, date
from taskcoachlib.domain.base import by_style_priority
from taskcoachlib.gui import uicommand, dialog
import taskcoachlib.gui.menu
from taskcoachlib.i18n import _
from taskcoachlib.tools import names
from taskcoachlib.tools import wxhelper
from taskcoachlib.thirdparty.wxScheduler import (
    wxSCHEDULER_TODAY,
    wxBaseDrawer,
    wxFancyDrawer,
)
from taskcoachlib.widgets import (
    CalendarConfigDialog,
    HierarchicalCalendarConfigDialog,
)

# NOTE (Twisted Removal - 2024): Replaced deferToThread/inlineCallbacks
# with concurrent.futures ThreadPoolExecutor. This provides the same
# async thread execution without Twisted reactor dependency.
from . import base
from . import inplace_editor
from . import mixin
from . import refresher
import wx


class DueDateTimeCtrl(inplace_editor.DateTimeCtrl):
    """Inline due date editor. It hands on the planned start, for the
    dropdown of offsets from it that 1.x had and the date control has
    not (docs/MASTER_SCHEDULER_REFACTOR.md, P109)."""

    def __init__(self, parent, wx_id, item, column, owner, value, **kwargs):
        kwargs["relative"] = True
        kwargs["start_date_time"] = item.GetData().planned_start_date_time()
        super().__init__(parent, wx_id, item, column, owner, value, **kwargs)


class TaskViewerStatusMessages:
    template1 = _("Tasks: %d selected, %d visible, %d total")
    template2 = _("Status: %d overdue, %d late, %d inactive, %d completed")

    def __init__(self, viewer):
        super().__init__()
        self.__viewer = viewer
        self.__presentation = viewer.presentation()

    def __call__(self):
        count = self.__presentation.observable(
            recursive=True
        ).nr_of_tasks_per_status()
        return self.template1 % (
            len(self.__viewer.curselection()),
            self.__viewer.nr_of_visible_tasks(),
            self.__presentation.original_length(),
        ), self.template2 % (
            count[task.status.overdue],
            count[task.status.late],
            count[task.status.inactive],
            count[task.status.completed],
        )


class BaseTaskViewer(
    mixin.SearchableViewerMixin,
    mixin.FilterableViewerForTasksMixin,
    base.CategorizableViewerMixin,
    base.WithAttachmentsViewerMixin,
    base.TreeViewer,
):
    core_object_type = "tasks"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.status_messages = TaskViewerStatusMessages(self)
        self.__register_for_appearance_changes()
        patterns.later.soon(self, self.__display_balloon)

    def __display_balloon(self):
        # Run later: the viewer may be closing by then
        if self.is_closing():
            return
        if (
            self.toolbar.get_tool_id_by_command("ViewerHideTasks_completed")
            != wx.ID_ANY
            and self.toolbar.IsShownOnScreen()
            and hasattr(wx.GetTopLevelParent(self), "add_balloon_tip")
        ):
            wx.GetTopLevelParent(self).add_balloon_tip(
                "filtershiftclick",
                self.toolbar,
                get_rect=lambda: self.toolbar.GetToolRect(
                    self.toolbar.get_tool_id_by_command(
                        "ViewerHideTasks_completed"
                    )
                ),
                message=_(
                    "Shift-click on a filter tool to see only tasks belonging "
                    "to the corresponding status"
                ),
            )

    def __register_for_appearance_changes(self):
        for appearance in (
            "font",
            "fgcolor",
            "bgcolor",
            "icon",
            "font_dark",
            "fgcolor_dark",
            "bgcolor_dark",
            "icon_dark",
        ):
            # Its options are the statuses
            self.register_observer(
                self.on_appearance_setting_change,
                event_type=settings.Settings.section_changed_event_type(
                    appearance
                ),
            )
        self.register_observer(
            self.on_appearance_setting_change,
            event_type="window.theme",
        )
        for event_type in task.Task.effective_style_event_types():
            self.register_observer(
                self.on_attribute_changed, event_type=event_type
            )
        self.register_observer(
            self.on_attribute_changed,
            event_type=task.Task.prerequisites_changed_event_type(),
        )
        self.register_observer(self._on_power_on, event_type="powermgt.on")

    def _on_power_on(self, event):
        self.refresh()

    def detach(self):
        super().detach()
        self.status_messages = None  # Break cycle

    def _render_time_spent(self, *args, **kwargs):
        kwargs.setdefault("decimal", settings.feature.decimal_time)
        return render.time_spent(*args, **kwargs)

    def _render_budget(self, *args, **kwargs):
        kwargs.setdefault("decimal", settings.feature.decimal_time)
        return render.budget(*args, **kwargs)

    def on_appearance_setting_change(self, event):
        if self:
            patterns.later.soon(
                self, self.refresh
            )  # Let domain objects update appearance first
        # Show/hide status in toolbar may change too
        self.toolbar.load_perspective(self.toolbar.perspective(), cache=False)

    def domain_objects_to_view(self):
        return self.task_file.tasks()

    def is_showing_tasks(self):
        return True

    def create_filter(self, task_list):
        return super().create_filter(task_list)

    def nr_of_visible_tasks(self):
        # Make this overridable for viewers where the widget does not
        # show all items in the presentation, i.e. the widget does
        # filtering on its own.
        return len(self.presentation())


class BaseTaskTreeViewer(BaseTaskViewer):
    default_title = _("Tasks")
    default_bitmap = "nuvola_actions_ledblue"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if kwargs.get("doRefresh", True):
            self.second_refresher = refresher.SecondRefresher(
                self, task.Task.tracking_changed_event_type()
            )
            self.minute_refresher = refresher.MinuteRefresher(self)
        else:
            self.second_refresher = self.minute_refresher = None

    def detach(self):
        super().detach()
        if hasattr(self, "second_refresher") and self.second_refresher:
            self.second_refresher.stop_clock()
            self.second_refresher.remove_instance()
            del self.second_refresher
        if hasattr(self, "minute_refresher") and self.minute_refresher:
            self.minute_refresher.stop_clock()
            del self.minute_refresher

    def new_item_dialog(self, *args, **kwargs):
        kwargs["categories"] = (
            self.task_file.categories().filtered_categories()
        )
        return super().new_item_dialog(*args, **kwargs)

    def edit_item_dialog(
        self, items, icon_id, column_name="", items_are_new=False
    ):
        if isinstance(items[0], task.Task):
            return super().edit_item_dialog(
                items,
                icon_id,
                column_name=column_name,
                items_are_new=items_are_new,
            )
        else:
            self.cancel_tip()
            parent = wx.GetTopLevelParent(self)
            # Same fix as base.py: if viewer is inside an Editor dialog,
            # parent to main window to avoid cascade-Destroy segfault.
            if isinstance(parent, wx.Dialog):
                parent = wx.GetApp().TopWindow
            return dialog.editor.EffortEditor(
                parent,
                items,
                self.task_file.efforts(),
                self.task_file,
                icon_id=icon_id,
                items_are_new=items_are_new,
            )

    def item_editor_class(self):
        return dialog.editor.TaskEditor

    def new_item_command_class(self):
        return command.NewTaskCommand

    def new_sub_item_command_class(self):
        return command.NewSubTaskCommand

    def new_sub_item_command(self):
        kwargs = dict()
        if self.__should_preset_planned_start_date_time():
            kwargs["planned_start_date_time"] = (
                task.Task.suggested_planned_start_date_time()
            )
        if self.__should_preset_due_date_time():
            kwargs["due_date_time"] = task.Task.suggested_due_date_time()
        if self.__should_preset_actual_start_date_time():
            kwargs["actual_start_date_time"] = (
                task.Task.suggested_actual_start_date_time()
            )
        if self.__should_preset_reminder_date_time():
            kwargs["reminder"] = task.Task.suggested_reminder_date_time()
        return self.new_sub_item_command_class()(
            self.presentation(), self.curselection(), **kwargs
        )

    def __should_preset_planned_start_date_time(self):
        return settings.view.defaultplannedstartdatetime.startswith("preset")

    def __should_preset_due_date_time(self):
        return settings.view.defaultduedatetime.startswith("preset")

    def __should_preset_actual_start_date_time(self):
        return settings.view.defaultactualstartdatetime.startswith("preset")

    def __should_preset_reminder_date_time(self):
        return settings.view.defaultreminderdatetime.startswith("preset")

    def delete_item_command(self):
        return command.DeleteTaskCommand(
            self.presentation(),
            self.curselection(),
        )

    def get_supported_paste_types(self):
        return (task.Task,)

    def create_task_popup_menu(self):
        return taskcoachlib.gui.menu.TaskPopupMenu(
            self.parent,
            self.presentation(),
            self.task_file.efforts(),
            self.task_file.categories(),
            self,
        )

    def create_creation_toolbar_ui_commands(self):
        return (
            uicommand.TaskNew(task_list=self.presentation()),
            uicommand.NewSubItem(viewer=self),
            uicommand.TaskNewFromTemplateButton(
                task_list=self.presentation(),
                icon_id="taskcoach_actions_newtmpl",
            ),
        ) + super().create_creation_toolbar_ui_commands()

    def create_action_toolbar_ui_commands(self):
        ui_commands = (
            uicommand.AddNote(viewer=self),
            uicommand.TaskMarkInactive(viewer=self),
            uicommand.TaskMarkActive(viewer=self),
            uicommand.TaskMarkCompleted(viewer=self),
        )
        ui_commands += (
            # EffortStart needs a reference to the original (task) list
            # to be able to stop tracking effort for tasks that are
            # already being tracked, but that might be filtered in the
            # viewer's presentation.
            uicommand.Separator(),
            uicommand.EffortStart(
                viewer=self, task_list=self.task_file.tasks()
            ),
            uicommand.EffortStop(
                viewer=self,
                effort_list=self.task_file.efforts(),
                task_list=self.task_file.tasks(),
            ),
        )
        return ui_commands + super().create_action_toolbar_ui_commands()

    def create_mode_toolbar_ui_commands(self):
        hide_ui_commands = tuple(
            [
                uicommand.ViewerHideTasks(task_status=status, viewer=self)
                for status in task.Task.possible_statuses()
            ]
        )
        other_mode_ui_commands = super().create_mode_toolbar_ui_commands()
        separator = (uicommand.Separator(),) if other_mode_ui_commands else ()
        return (
            hide_ui_commands
            + separator
            + other_mode_ui_commands
            + (uicommand.ToggleAutoScroll(),)
        )

    def get_item_tooltip_data(self, task):
        result = [
            (
                task.shown_icon_id(),
                [self.get_item_text(task)],
            )
        ]
        if task.notes():
            result.append(
                (
                    "nuvola_apps_knotes",
                    sorted([note.subject() for note in task.notes()]),
                )
            )
        # Note: attachments are handled by WithAttachmentsViewerMixin
        return result + super().get_item_tooltip_data(task)

    def label(self, task):
        return self.get_item_text(task)


class RootNode:
    def __init__(self, tasks):
        self.tasks = tasks

    def subject(self):
        return ""

    def children(self, recursive=False):
        if recursive:
            return self.tasks[:]
        else:
            return self.tasks.root_items()

    def shown_fg_color(self):
        return None

    def shown_bg_color(self):
        return None

    def shown_font(self):
        return None

    def completed(self, *args, **kwargs):
        return False

    late = due_soon = inactive = overdue = is_being_tracked = completed


class SquareMapRootNode(RootNode):
    def __getattr__(self, attr):
        def get_task_attribute(recursive=True):
            if recursive:
                return max(
                    sum(
                        (
                            getattr(task, attr)(recursive=True)
                            for task in self.children()
                        ),
                        self.__zero,
                    ),
                    self.__zero,
                )
            else:
                return self.__zero

        self.__zero = (
            date.TimeDelta()
            if attr in ("budget", "budget_left", "time_spent")
            else 0
        )
        return get_task_attribute


class TimelineRootNode(RootNode):
    def children(self, recursive=False):
        children = super().children(recursive)
        children.sort(key=lambda task: task.planned_start_date_time())
        return children

    def parallel_children(self, recursive=False):
        return self.children(recursive)

    def sequential_children(self):
        return []

    def planned_start_date_time(self, recursive=False):
        planned_start_date_times = [
            item.planned_start_date_time(recursive=True)
            for item in self.parallel_children()
        ]
        planned_start_date_times = [
            dt for dt in planned_start_date_times if dt != date.DateTime()
        ]
        if not planned_start_date_times:
            planned_start_date_times.append(date.Now())
        return min(planned_start_date_times)

    def due_date_time(self, recursive=False):
        due_date_times = [
            item.due_date_time(recursive=True)
            for item in self.parallel_children()
        ]
        due_date_times = [dt for dt in due_date_times if dt != date.DateTime()]
        if not due_date_times:
            due_date_times.append(date.Tomorrow())
        return max(due_date_times)


class TimelineViewer(BaseTaskTreeViewer):
    default_title = _("Timeline")
    default_bitmap = "taskcoach_actions_timelineviewer"

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("settings_section", "timelineviewer")
        super().__init__(*args, **kwargs)
        for event_type in (
            task.Task.subject_changed_event_type(),
            task.Task.planned_start_date_time_changed_event_type(),
            task.Task.due_date_time_changed_event_type(),
            task.Task.completion_date_time_changed_event_type(),
        ):
            self.register_observer(self.on_attribute_changed, event_type)

    def create_widget(self):
        self.root_node = TimelineRootNode(self.presentation())
        item_popup_menu = self.create_task_popup_menu()
        self._popup_menus.append(item_popup_menu)
        return widgets.Timeline(
            self, self.root_node, self.on_select, self.on_edit, item_popup_menu
        )

    def on_edit(self, item):
        edit = uicommand.Edit(viewer=self)
        edit(item)

    def curselection(self):
        # No indices to translate back to domain objects: the widget
        # returns the selected domain objects themselves
        return self.widget.curselection()

    def bounds(self, item):
        times = [self.start(item), self.stop(item)]
        for child in self.parallel_children(item) + self.sequential_children(
            item
        ):
            times.extend(self.bounds(child))
        times = [time for time in times if time is not None]
        return (min(times), max(times)) if times else []

    def start(self, item, recursive=False):
        try:
            start = item.planned_start_date_time(recursive=recursive)
            if start == date.DateTime():
                return None
        except AttributeError:
            start = item.get_start()
        return start.toordinal()

    def stop(self, item, recursive=False):
        try:
            if item.completed():
                stop = item.completion_date_time(recursive=recursive)
            else:
                stop = item.due_date_time(recursive=recursive)
            if stop == date.DateTime():
                return None
            else:
                stop += date.ONE_DAY
        except AttributeError:
            stop = item.get_stop()
            if not stop:
                return None
        return stop.toordinal()

    def sequential_children(self, item):
        try:
            return item.efforts()
        except AttributeError:
            return []

    def parallel_children(self, item, recursive=False):
        try:
            children = [
                child
                for child in item.children(recursive=recursive)
                if child in self.presentation()
            ]
            children.sort(key=lambda task: task.planned_start_date_time())
            return children
        except AttributeError:
            return []

    def foreground_color(self, item, depth=0):
        return item.shown_fg_color()

    def background_color(self, item, depth=0):
        return item.shown_bg_color()

    def font(self, item, depth=0):
        return item.shown_font()

    def get_wx_icon(self, item, is_selected=False):
        # Empty until the master loop's first pass styles the item
        icon_id = item.shown_icon_id()
        if not icon_id:
            return None
        return icon_catalog.get_wx_icon(icon_id, LIST_ICON_SIZE)

    def now(self):
        return date.Now().toordinal()

    def nowlabel(self):
        return _("Now")

    def get_item_tooltip_data(self, item):
        if isinstance(item, task.Task):
            result = super().get_item_tooltip_data(item)
        else:
            result = [
                (
                    None,
                    [
                        render.date_time_period(
                            item.get_start(),
                            item.get_stop(),
                            human_readable=True,
                        )
                    ],
                )
            ]
            if item.description():
                result.append(
                    (
                        None,
                        [
                            line.rstrip("\n")
                            for line in item.description().split("\n")
                        ],
                    )
                )
        return result


class SquareTaskViewer(BaseTaskTreeViewer):
    default_title = _("Task square map")
    default_bitmap = "taskcoach_actions_squaremapviewer"

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("settings_section", "squaretaskviewer")
        self.__order_by = "revenue"
        self.__transform_task_attribute = lambda x: x
        self.__zero = 0
        self.renderer = {
            "budget": self._render_budget,
            "timeSpent": self._render_time_spent,
            "fixedFee": render.monetary_amount,
            "revenue": render.monetary_amount,
            "priority": render.priority,
        }
        super().__init__(*args, **kwargs)
        sort_keys = self.options.sortby
        initial_key = sort_keys[0] if sort_keys else "budget"
        self._apply_order_by(initial_key.lstrip("-"))
        self.order_ui_command.set_choice(self.__order_by)
        for event_type in (
            task.Task.subject_changed_event_type(),
            task.Task.due_date_time_changed_event_type(),
            task.Task.planned_start_date_time_changed_event_type(),
            task.Task.completion_date_time_changed_event_type(),
        ):
            self.register_observer(self.on_attribute_changed, event_type)

    def create_widget(self):
        item_popup_menu = self.create_task_popup_menu()
        self._popup_menus.append(item_popup_menu)
        return widgets.TcSquareMap(
            self,
            SquareMapRootNode(self.presentation()),
            self.on_select,
            uicommand.Edit(viewer=self),
            item_popup_menu,
        )

    def create_mode_toolbar_ui_commands(self):
        self.order_ui_command = uicommand.SquareTaskViewerOrderChoice(
            viewer=self
        )
        return super().create_mode_toolbar_ui_commands() + (
            self.order_ui_command,
        )

    def has_modes(self):
        return True

    def get_mode_ui_commands(self):
        return [
            uicommand.DisabledLabel(_("Lay out tasks by")),
            uicommand.Separator(),
        ] + [
            uicommand.SquareTaskViewerOrderByOption(
                menu_text=menu_text,
                value=value,
                viewer=self,
            )
            for (menu_text, value) in zip(
                uicommand.SquareTaskViewerOrderChoice.choice_labels,
                uicommand.SquareTaskViewerOrderChoice.choice_data,
            )
        ]

    @property
    def order_by(self):
        return self.__order_by

    def set_order_by(self, choice):
        """Change the order-by attribute. Called by toolbar and menu."""
        self.options.sortby = [choice]
        self._apply_order_by(choice)
        patterns.Event(self.view_settings_changed_event_type(), self).send()

    def _apply_order_by(self, choice):
        if choice == self.__order_by:
            return
        old_choice = self.__order_by
        self.__order_by = choice
        try:
            old_event_type = getattr(
                task.Task,
                "%s_changed_event_type" % names.snake_case(old_choice),
            )()
        except AttributeError:
            old_event_type = "task.%s" % old_choice
        self.remove_observer(self.on_attribute_changed, old_event_type)
        try:
            new_event_type = getattr(
                task.Task, "%s_changed_event_type" % names.snake_case(choice)
            )()
        except AttributeError:
            new_event_type = "task.%s" % choice
        self.register_observer(self.on_attribute_changed, new_event_type)
        if choice in ("budget", "timeSpent"):
            self.__transform_task_attribute = (
                lambda time_spent: time_spent.milliseconds() / 1000
            )
            self.__zero = date.TimeDelta()
        else:
            self.__transform_task_attribute = lambda x: x
            self.__zero = 0
        self.refresh()

    def curselection(self):
        # No indices to translate back to domain objects: the widget
        # returns the selected domain objects themselves
        return self.widget.curselection()

    def __order_by_getter(self):
        """The task method named by the choice, which the settings hold
        as older releases wrote it ("timeSpent")."""
        return names.snake_case(self.__order_by)

    def nr_of_visible_tasks(self):
        return len(
            [
                each_task
                for each_task in self.presentation()
                if getattr(each_task, self.__order_by_getter())(recursive=True)
                > self.__zero
            ]
        )

    # SquareMap adapter methods:

    def overall(self, task):
        return self.__transform_task_attribute(
            max(
                getattr(task, self.__order_by_getter())(recursive=True),
                self.__zero,
            )
        )

    def children_sum(self, children, parent):
        children_sum = sum(
            (
                max(
                    getattr(child, self.__order_by_getter())(recursive=True),
                    self.__zero,
                )
                for child in children
                if child in self.presentation()
            ),
            self.__zero,
        )
        return self.__transform_task_attribute(max(children_sum, self.__zero))

    def empty(self, task):
        overall = self.overall(task)
        if overall:
            children_sum = self.children_sum(self.children(task), task)
            return max(
                self.__transform_task_attribute(self.__zero),
                (overall - children_sum),
            ) / float(overall)
        return 0

    def get_item_text(self, task):
        text = super().get_item_text(task)
        value = self.render(
            getattr(task, self.__order_by_getter())(recursive=False)
        )
        return "%s (%s)" % (text, value) if value else text

    def value(self, task, parent=None):
        return self.overall(task)

    def foreground_color(self, task, depth):
        return task.shown_fg_color()

    def background_color(self, task, depth):
        red = blue = 255 - (depth * 3) % 100
        green = 255 - (depth * 2) % 100
        color = wx.Colour(red, green, blue)
        return task.shown_bg_color() or color

    def font(self, task, depth):
        return task.shown_font()

    def icon(self, task, is_selected):
        icon_id = task.shown_icon_id() or "nuvola_actions_ledblue"
        return icon_catalog.get_wx_icon(icon_id, LIST_ICON_SIZE)

    # Helper methods

    def render(self, value):
        return self.renderer[self.__order_by](value)


class HierarchicalCalendarViewer(
    mixin.AttachmentDropTargetMixin,
    mixin.SortableViewerForTasksMixin,
    BaseTaskTreeViewer,
):
    default_title = _("Hierarchical calendar")
    default_bitmap = "nuvola_apps_date"

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("settings_section", "hierarchicalcalendarviewer")
        super().__init__(*args, **kwargs)

        for event_type in (
            task.Task.subject_changed_event_type(),
            task.Task.attachments_changed_event_type(),
            task.Task.notes_changed_event_type(),
            task.Task.tracking_changed_event_type(),
            task.Task.percentage_complete_changed_event_type(),
        ):
            self.register_observer(self.on_attribute_changed, event_type)

        # Dates are treated separately: the layout may change
        # (_invalidate)
        for event_type in (
            task.Task.planned_start_date_time_changed_event_type(),
            task.Task.due_date_time_changed_event_type(),
            task.Task.completion_date_time_changed_event_type(),
        ):
            self.register_observer(
                self.on_layout_attribute_changed, event_type
            )

        self.reconfig()

        # Sent after the scheduler's processing; removed by detach()
        self.register_observer(
            self._on_date_changed, event_type="scheduler.date"
        )
        self.register_observer(
            self._on_minute_changed, event_type="scheduler.minute"
        )

    def _on_date_changed(self, event):
        self.at_midnight()

    def _on_minute_changed(self, event):
        self.widget.refresh_now_line()

    def needs_second_refresh(self):
        # Nothing shown changes every second while tracking
        return False

    def reconfig(self):
        self.widget.set_calendar_format(self.options.calendarformat)
        self.widget.set_header_format(self.options.headerformat)
        self.widget.set_draw_now(self.options.drawnow)
        self.widget.set_today_color(
            list(
                map(
                    int,
                    self.options.todaycolor.split(","),
                )
            )
        )

    def configure(self):
        dialog = HierarchicalCalendarConfigDialog(
            self.settings_section(),
            self,
            title=_("Hierarchical calendar viewer configuration"),
        )
        wxhelper.centre_on_parent(dialog)
        if dialog.ShowModal() == wx.ID_OK:
            self.reconfig()

    def create_mode_toolbar_ui_commands(self):
        return super().create_mode_toolbar_ui_commands() + (
            uicommand.Separator(),
            uicommand.HierarchicalCalendarViewerConfigure(viewer=self),
            uicommand.HierarchicalCalendarViewerPreviousPeriod(viewer=self),
            uicommand.HierarchicalCalendarViewerToday(viewer=self),
            uicommand.HierarchicalCalendarViewerNextPeriod(viewer=self),
        )

    def at_midnight(self):
        self.widget.set_calendar_format(self.widget.calendar_format())

    def on_layout_attribute_changed(self, event):
        self.refresh()

    def is_tree_viewer(self):
        return True

    def create_widget(self):
        item_popup_menu = self.create_task_popup_menu()
        self._popup_menus.append(item_popup_menu)
        widget = widgets.HierarchicalCalendar(
            self,
            self.presentation(),
            self.on_select,
            self.on_edit,
            self.on_create,
            item_popup_menu,
            **self.widget_creation_keyword_arguments()
        )
        return widget

    def on_edit(self, item):
        edit = uicommand.Edit(viewer=self)
        edit(item)

    def on_create(self, date_time, show=True):
        planned_start_date_time = date_time
        due_date_time = (
            date_time.endOfDay()
            if date_time == date_time.startOfDay()
            else date_time
        )
        create = uicommand.TaskNew(
            task_list=self.presentation(),
            task_keywords=dict(
                planned_start_date_time=planned_start_date_time,
                due_date_time=due_date_time,
            ),
        )
        return create(event=None, show=show)


class CalendarViewer(
    mixin.AttachmentDropTargetMixin,
    mixin.SortableViewerForTasksMixin,
    BaseTaskTreeViewer,
):
    default_title = _("Calendar")
    default_bitmap = "nuvola_apps_date"

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("settings_section", "calendarviewer")
        kwargs["doRefresh"] = False
        super().__init__(*args, **kwargs)

        start = self.options.viewdate
        if start:
            dt = wx.DateTime.Now()
            dt.ParseDateTime(start)
            self.widget.SetDate(dt)

        self._on_week_start_changed()
        self.widget.SetWorkHours(
            settings.view.efforthourstart,
            settings.view.efforthourend,
        )

        self.reconfig()
        self.widget.SetPeriodWidth(self.options.periodwidth)

        for event_type in (
            task.Task.subject_changed_event_type(),
            task.Task.planned_start_date_time_changed_event_type(),
            task.Task.due_date_time_changed_event_type(),
            task.Task.completion_date_time_changed_event_type(),
            task.Task.attachments_changed_event_type(),
            task.Task.notes_changed_event_type(),
            task.Task.tracking_changed_event_type(),
            task.Task.percentage_complete_changed_event_type(),
        ):
            self.register_observer(self.on_attribute_changed, event_type)
        # Sent after the scheduler's processing; removed by detach()
        self.register_observer(
            self._on_date_changed, event_type="scheduler.date"
        )
        self.register_observer(
            self._on_minute_changed, event_type="scheduler.minute"
        )
        self.register_observer(
            self._on_calendar_colours_changed,
            event_type="calendar.colours.changed",
        )
        # Preferences apply at once, but for the work hours
        # (docs/PUBLISHER_OBSERVER.md, Migration Log)
        self.register_observer(
            self._on_week_start_changed,
            event_type="view.weekstart",
        )
        self.register_observer(
            self._on_gradient_changed,
            event_type="calendarviewer.gradient",
        )

    def _on_week_start_changed(self, event=None):
        if settings.view.weekstart == "monday":
            self.widget.set_week_start_monday()
        else:
            self.widget.set_week_start_sunday()

    def _on_gradient_changed(self, event):
        # The widget exists by now: set at once, unlike at creation
        self.widget.SetDrawer(
            wxFancyDrawer if settings.calendarviewer.gradient else wxBaseDrawer
        )

    def _on_date_changed(self, event):
        self.at_midnight()

    def _on_minute_changed(self, event):
        self.widget.refresh_now_line()

    def _on_calendar_colours_changed(self, event):
        self.reconfig()

    def is_tree_viewer(self):
        return False

    def at_midnight(self):
        if not self.options.viewdate:
            # User has selected the "current" date/time; it may have
            # changed now
            self.set_view_type(wxSCHEDULER_TODAY)

    def create_widget(self):
        item_popup_menu = self.create_task_popup_menu()
        self._popup_menus.append(item_popup_menu)
        widget = widgets.Calendar(
            self,
            self.presentation(),
            self.on_select,
            self.on_edit,
            self.on_create,
            self.on_change_config,
            item_popup_menu,
            **self.widget_creation_keyword_arguments()
        )

        if settings.calendarviewer.gradient:
            # If called directly, we crash with a Cairo assert
            # failing...
            patterns.later.soon(
                self, self.__safe_set_drawer, widget, wxFancyDrawer
            )

        return widget

    def __safe_set_drawer(self, widget, drawer):
        """Safely set the drawer on a widget, guarding against deleted
        C++ objects."""
        try:
            if widget:
                widget.SetDrawer(drawer)
        except RuntimeError:
            # wrapped C/C++ object has been deleted
            pass

        return widget

    def on_change_config(self):
        self.options.periodwidth = self.widget.GetPeriodWidth()

    def on_edit(self, item):
        edit = uicommand.Edit(viewer=self)
        edit(item)

    def on_create(self, date_time, show=True):
        planned_start = date_time
        due = (
            date_time.endOfDay()
            if date_time == date_time.startOfDay()
            else date_time
        )
        create = uicommand.TaskNew(
            task_list=self.presentation(),
            task_keywords=dict(
                planned_start_date_time=planned_start,
                due_date_time=due,
            ),
        )
        return create(event=None, show=show)

    def create_mode_toolbar_ui_commands(self):
        return super().create_mode_toolbar_ui_commands() + (
            uicommand.Separator(),
            uicommand.CalendarViewerConfigure(viewer=self),
            uicommand.CalendarViewerPreviousPeriod(viewer=self),
            uicommand.CalendarViewerToday(viewer=self),
            uicommand.CalendarViewerNextPeriod(viewer=self),
        )

    def set_view_type(self, type_):
        self.widget.SetViewType(type_)
        dt = self.widget.GetDate()
        now = wx.DateTime.Today()
        if (dt.GetYear(), dt.GetMonth(), dt.GetDay()) == (
            now.GetYear(),
            now.GetMonth(),
            now.GetDay(),
        ):
            to_save = ""
        else:
            to_save = dt.Format()
        self.options.viewdate = to_save

    def reconfig(self):
        self._do_reconfig()

    def _do_reconfig(self):
        self.widget.Freeze()
        try:
            self.widget.SetPeriodCount(self.options.periodcount)
            self.widget.SetViewType(self.options.viewtype)
            self.widget.SetStyle(self.options.vieworientation)
            self.widget.set_show_no_start_date(self.options.shownostart)
            self.widget.set_show_no_due_date(self.options.shownodue)
            self.widget.set_show_unplanned(self.options.showunplanned)
            self.widget.SetShowNow(self.options.shownow)

            hcolor = self.options.highlightcolor
            if hcolor:
                highlight_color = wx.Colour(
                    *tuple([int(c) for c in hcolor.split(",")])
                )
                self.widget.SetHighlightColor(highlight_color)

            # Other month days background color
            section = (
                "calendar_dark"
                if settings.window.theme_is_dark
                else "calendar_light"
            )
            use_system = settings.get(section, "other_month_bg_system")
            if use_system:
                self.widget.SetOtherMonthColor(None)
            else:
                color_tuple = settings.get(section, "other_month_bg")
                self.widget.SetOtherMonthColor(wx.Colour(*color_tuple))

            self.widget.refresh_all_items(0)
        finally:
            self.widget.Thaw()

    def configure(self):
        dialog = CalendarConfigDialog(
            self.settings_section(),
            self,
            title=_("Calendar viewer configuration"),
        )
        wxhelper.centre_on_parent(dialog)
        if dialog.ShowModal() == wx.ID_OK:
            self.reconfig()


class TaskViewer(
    mixin.AttachmentDropTargetMixin,
    mixin.SortableViewerForTasksMixin,
    mixin.NoteColumnMixin,
    mixin.AttachmentColumnMixin,
    base.SortableViewerWithColumns,
    BaseTaskTreeViewer,
):

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("settings_section", "taskviewer")
        super().__init__(*args, **kwargs)
        if self.is_visible_column_by_name("timeLeft"):
            self.minute_refresher.start_clock()

    def activate(self):
        if hasattr(wx.GetTopLevelParent(self), "add_balloon_tip"):
            wx.GetTopLevelParent(self).add_balloon_tip(
                "manualordering",
                self.widget,
                title=_("Manual ordering"),
                get_rect=lambda: wx.Rect(0, 0, 28, 16),
                message=_(
                    'Show the "Manual ordering" column, then drag and drop '
                    "items from this column to sort them arbitrarily."
                ),
            )

    def is_tree_viewer(self):
        # The presentation knows its mode. While the viewer is made
        # there may be none yet (AttributeError): the settings then
        try:
            return self.presentation().tree_mode()
        except AttributeError:
            return self.options.treemode

    def show_column(self, column, show=True, *args, **kwargs):
        if column.name() == "timeLeft":
            if show:
                self.minute_refresher.start_clock()
            else:
                self.minute_refresher.stop_clock()
        super().show_column(column, show, *args, **kwargs)

    def create_widget(self):
        image_list = self.create_image_list()  # Has side-effects
        self._columns = self.ordered_columns(self._create_columns())
        item_popup_menu = self.create_task_popup_menu()
        column_popup_menu = self.create_column_popup_menu()
        self._popup_menus.extend([item_popup_menu, column_popup_menu])
        widget = widgets.TreeListCtrl(
            self,
            self.columns(),
            self.on_select,
            uicommand.Edit(viewer=self),
            uicommand.TaskDragAndDrop(
                task_list=self.presentation(), viewer=self
            ),
            item_popup_menu,
            column_popup_menu,
            resizeable_column=0,  # The subject's place once shown
            validate_drag=self.validate_drag,
            **self.widget_creation_keyword_arguments()
        )
        widget.SetImageList(image_list)
        widget.show_expand_buttons(self.is_tree_viewer())
        # In list mode a row shows the subject after its parents'; the
        # box editing it in place holds the task's own subject, from
        # the column (docs/LIST_MANAGEMENT.md#in-place-editing)
        return widget

    def _create_columns(self):
        kwargs = dict(resize_callback=self.on_resize_column)
        columns = (
            [
                widgets.Column(
                    "ordering",
                    "",
                    task.Task.ordering_changed_event_type(),
                    sort_callback=uicommand.ViewerSortByCommand(
                        viewer=self, value="ordering"
                    ),
                    render_callback=lambda task: "",
                    image_indices_callback=self.ordering_image_indices,
                    width=self.get_column_width("ordering"),
                ),
                widgets.Column(
                    "subject",
                    _("Subject"),
                    task.Task.subject_changed_event_type(),
                    task.Task.completion_date_time_changed_event_type(),
                    task.Task.actual_start_date_time_changed_event_type(),
                    task.Task.due_date_time_changed_event_type(),
                    task.Task.planned_start_date_time_changed_event_type(),
                    task.Task.tracking_changed_event_type(),
                    sort_callback=uicommand.ViewerSortByCommand(
                        viewer=self, value="subject"
                    ),
                    width=self.get_column_width("subject"),
                    image_indices_callback=self.subject_image_indices,
                    render_callback=self.render_subject,
                    edit_callback=self.on_edit_subject,
                    edit_control=inplace_editor.SubjectCtrl,
                    **kwargs
                ),
            ]
            + [
                widgets.Column(
                    "description",
                    _("Description"),
                    task.Task.description_changed_event_type(),
                    sort_callback=uicommand.ViewerSortByCommand(
                        viewer=self, value="description"
                    ),
                    render_callback=lambda task: task.description(),
                    width=self.get_column_width("description"),
                    edit_callback=self.on_edit_description,
                    edit_control=inplace_editor.DescriptionCtrl,
                    **kwargs
                )
            ]
            + [
                widgets.Column(
                    "attachments",
                    _("Attachments"),
                    task.Task.attachments_changed_event_type(),
                    width=self.get_column_width("attachments"),
                    alignment=wx.LIST_FORMAT_LEFT,
                    image_indices_callback=self.attachment_image_indices,
                    header_image_index=image_list_cache.get_index(
                        "nuvola_status_mail-attachment"
                    ),
                    render_callback=lambda task: "",
                    **kwargs
                )
            ]
        )
        columns.append(
            widgets.Column(
                "notes",
                _("Notes"),
                task.Task.notes_changed_event_type(),
                width=self.get_column_width("notes"),
                alignment=wx.LIST_FORMAT_LEFT,
                image_indices_callback=self.note_image_indices,
                header_image_index=image_list_cache.get_index(
                    "nuvola_apps_knotes"
                ),
                render_callback=lambda task: "",
                **kwargs
            )
        )
        columns.extend(
            [
                widgets.Column(
                    "categories",
                    _("Categories"),
                    task.Task.category_added_event_type(),
                    task.Task.category_removed_event_type(),
                    task.Task.category_subject_changed_event_type(),
                    task.Task.expansion_changed_event_type(),
                    sort_callback=uicommand.ViewerSortByCommand(
                        viewer=self, value="categories"
                    ),
                    width=self.get_column_width("categories"),
                    render_callback=self.render_categories,
                    **kwargs
                ),
                widgets.Column(
                    "categoryIcons",
                    _("Category icons"),
                    task.Task.category_added_event_type(),
                    task.Task.category_removed_event_type(),
                    width=self.get_column_width("categoryIcons"),
                    alignment=wx.LIST_FORMAT_LEFT,
                    multi_image_indices_callback=(
                        self.category_icons_image_indices
                    ),
                    render_callback=lambda task: "",
                    **kwargs
                ),
                widgets.Column(
                    "prerequisites",
                    _("Prerequisites"),
                    task.Task.prerequisites_changed_event_type(),
                    task.Task.expansion_changed_event_type(),
                    sort_callback=uicommand.ViewerSortByCommand(
                        viewer=self, value="prerequisites"
                    ),
                    render_callback=self.render_prerequisites,
                    width=self.get_column_width("prerequisites"),
                    **kwargs
                ),
                widgets.Column(
                    "dependencies",
                    _("Dependents"),
                    task.Task.dependencies_changed_event_type(),
                    task.Task.expansion_changed_event_type(),
                    sort_callback=uicommand.ViewerSortByCommand(
                        viewer=self, value="dependencies"
                    ),
                    render_callback=self.render_dependencies,
                    width=self.get_column_width("dependencies"),
                    **kwargs
                ),
            ]
        )

        for name, column_header, edit_ctrl, edit_callback, event_types in [
            (
                "plannedStartDateTime",
                _("Planned start date"),
                inplace_editor.DateTimeCtrl,
                self.on_edit_planned_start_date_time,
                [],
            ),
            (
                "dueDateTime",
                _("Due date"),
                DueDateTimeCtrl,
                self.on_edit_due_date_time,
                [task.Task.expansion_changed_event_type()],
            ),
            (
                "actualStartDateTime",
                _("Actual start date"),
                inplace_editor.DateTimeCtrl,
                self.on_edit_actual_start_date_time,
                [task.Task.expansion_changed_event_type()],
            ),
            (
                "completionDateTime",
                _("Completion date"),
                inplace_editor.DateTimeCtrl,
                self.on_edit_completion_date_time,
                [task.Task.expansion_changed_event_type()],
            ),
        ]:
            render_callback = getattr(
                self, "render_%s" % names.snake_case(name)
            )
            columns.append(
                widgets.Column(
                    name,
                    column_header,
                    sort_callback=uicommand.ViewerSortByCommand(
                        viewer=self, value=name
                    ),
                    render_callback=render_callback,
                    width=self.get_column_width(name),
                    alignment=wx.LIST_FORMAT_RIGHT,
                    edit_control=edit_ctrl,
                    edit_callback=edit_callback,
                    *event_types,
                    **kwargs
                )
            )

        # Status columns (derived from dates, updated by scheduler)
        columns.append(
            widgets.Column(
                "status",
                _("Status"),
                task.Task.status_changed_event_type(),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self, value="status"
                ),
                render_callback=lambda task: task.status_text(),
                width=self.get_column_width("status"),
                **kwargs
            )
        )
        columns.append(
            widgets.Column(
                "statusIcon",
                _("Status icon"),
                task.Task.status_changed_event_type(),
                width=self.get_column_width("statusIcon"),
                alignment=wx.LIST_FORMAT_LEFT,
                image_indices_callback=self.status_image_indices,
                render_callback=lambda task: "",
                **kwargs
            )
        )
        columns.append(
            widgets.Column(
                "statusIconText",
                _("Status combo"),
                task.Task.status_changed_event_type(),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self, value="status"
                ),
                render_callback=lambda task: task.status_text(),
                width=self.get_column_width("statusIconText"),
                image_indices_callback=self.status_image_indices,
                **kwargs
            )
        )

        for name, column_header, edit_ctrl, edit_callback, event_types in [
            (
                "percentageComplete",
                _("% complete"),
                inplace_editor.PercentageCtrl,
                self.on_edit_percentage_complete,
                [
                    task.Task.expansion_changed_event_type(),
                    task.Task.percentage_complete_changed_event_type(),
                ],
            ),
            (
                "timeLeft",
                _("Time left"),
                None,
                None,
                [
                    task.Task.expansion_changed_event_type(),
                    task.Task.due_date_time_changed_event_type(),
                ],
            ),
            (
                "recurrence",
                _("Recurrence"),
                None,
                None,
                [
                    task.Task.expansion_changed_event_type(),
                    task.Task.recurrence_changed_event_type(),
                ],
            ),
            (
                "budget",
                _("Budget"),
                inplace_editor.BudgetCtrl,
                self.on_edit_budget,
                [
                    task.Task.expansion_changed_event_type(),
                    task.Task.budget_changed_event_type(),
                ],
            ),
            (
                "timeSpent",
                _("Time spent"),
                None,
                None,
                [
                    task.Task.expansion_changed_event_type(),
                    task.Task.time_spent_changed_event_type(),
                ],
            ),
            (
                "budgetLeft",
                _("Budget left"),
                None,
                None,
                [
                    task.Task.expansion_changed_event_type(),
                    task.Task.budget_left_changed_event_type(),
                ],
            ),
            (
                "priority",
                _("Priority"),
                inplace_editor.PriorityCtrl,
                self.on_edit_priority,
                [
                    task.Task.expansion_changed_event_type(),
                    task.Task.priority_changed_event_type(),
                ],
            ),
            (
                "hourlyFee",
                _("Hourly fee"),
                inplace_editor.AmountCtrl,
                self.on_edit_hourly_fee,
                [task.Task.hourly_fee_changed_event_type()],
            ),
            (
                "fixedFee",
                _("Fixed fee"),
                inplace_editor.AmountCtrl,
                self.on_edit_fixed_fee,
                [
                    task.Task.expansion_changed_event_type(),
                    task.Task.fixed_fee_changed_event_type(),
                ],
            ),
            (
                "revenue",
                _("Revenue"),
                None,
                None,
                [
                    task.Task.expansion_changed_event_type(),
                    task.Task.revenue_changed_event_type(),
                ],
            ),
        ]:
            render_callback = getattr(
                self, "render_%s" % names.snake_case(name)
            )
            columns.append(
                widgets.Column(
                    name,
                    column_header,
                    sort_callback=uicommand.ViewerSortByCommand(
                        viewer=self, value=name
                    ),
                    render_callback=render_callback,
                    width=self.get_column_width(name),
                    alignment=wx.LIST_FORMAT_RIGHT,
                    edit_control=edit_ctrl,
                    edit_callback=edit_callback,
                    *event_types,
                    **kwargs
                )
            )

        columns.append(
            widgets.Column(
                "reminder",
                _("Reminder"),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self, value="reminder"
                ),
                render_callback=self.render_reminder,
                width=self.get_column_width("reminder"),
                alignment=wx.LIST_FORMAT_RIGHT,
                edit_control=inplace_editor.DateTimeCtrl,
                edit_callback=self.on_edit_reminder_date_time,
                *[
                    task.Task.expansion_changed_event_type(),
                    task.Task.reminder_changed_event_type(),
                ],
                **kwargs
            )
        )
        columns.append(
            widgets.Column(
                "creationDateTime",
                _("Creation date"),
                width=self.get_column_width("creationDateTime"),
                render_callback=self.render_creation_date_time,
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self, value="creationDateTime"
                ),
                **kwargs
            )
        )
        columns.append(
            widgets.Column(
                "modificationDateTime",
                _("Modification date"),
                task.Task.modification_datetime_changed_event_type(),
                width=self.get_column_width("modificationDateTime"),
                render_callback=self.render_modification_date_time,
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self, value="modificationDateTime"
                ),
                **kwargs
            )
        )
        columns.append(
            widgets.Column(
                "id",
                _("ID"),
                width=self.get_column_width("id"),
                render_callback=lambda task: task.id(),
                sort_callback=uicommand.ViewerSortByCommand(
                    viewer=self, value="id"
                ),
                **kwargs
            )
        )
        return columns

    def create_column_ui_commands(self):
        commands = [
            uicommand.ToggleAutoColumnResizing(viewer=self),
            uicommand.Separator(),
            uicommand.SubMenu(
                _("&Dates"),
                uicommand.ViewColumns(
                    menu_text=_("&All date columns"),
                    help_text=_("Show/hide all date-related columns"),
                    setting=[
                        "plannedStartDateTime",
                        "dueDateTime",
                        "timeLeft",
                        "actualStartDateTime",
                        "completionDateTime",
                        "recurrence",
                        "status",
                        "statusIcon",
                        "statusIconText",
                        "creationDateTime",
                        "modificationDateTime",
                    ],
                    viewer=self,
                ),
                uicommand.Separator(),
                uicommand.ViewColumn(
                    menu_text=_("&Planned start date"),
                    help_text=_("Show/hide planned start date column"),
                    setting="plannedStartDateTime",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("&Due date"),
                    help_text=_("Show/hide due date column"),
                    setting="dueDateTime",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("&Actual start date"),
                    help_text=_("Show/hide actual start date column"),
                    setting="actualStartDateTime",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("&Completion date"),
                    help_text=_("Show/hide completion date column"),
                    setting="completionDateTime",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("&Time left"),
                    help_text=_("Show/hide time left column"),
                    setting="timeLeft",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("&Recurrence"),
                    help_text=_("Show/hide recurrence column"),
                    setting="recurrence",
                    viewer=self,
                ),
                uicommand.Separator(),
                uicommand.ViewColumn(
                    menu_text=_("&Status"),
                    help_text=_("Show/hide status text column"),
                    setting="status",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("Status &icon"),
                    help_text=_("Show/hide status icon column"),
                    setting="statusIcon",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("Status &combo"),
                    help_text=_(
                        "Show/hide status combo column (icon and text)"
                    ),
                    setting="statusIconText",
                    viewer=self,
                ),
                uicommand.Separator(),
                uicommand.ViewColumn(
                    menu_text=_("C&reation date"),
                    help_text=_("Show/hide creation date column"),
                    setting="creationDateTime",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("&Modification date"),
                    help_text=_("Show/hide last modification date column"),
                    setting="modificationDateTime",
                    viewer=self,
                ),
            ),
        ]
        commands.extend(
            [
                uicommand.SubMenu(
                    _("&Budget"),
                    uicommand.ViewColumns(
                        menu_text=_("&All budget columns"),
                        help_text=_("Show/hide all budget-related columns"),
                        setting=["budget", "timeSpent", "budgetLeft"],
                        viewer=self,
                    ),
                    uicommand.Separator(),
                    uicommand.ViewColumn(
                        menu_text=_("&Budget"),
                        help_text=_("Show/hide budget column"),
                        setting="budget",
                        viewer=self,
                    ),
                    uicommand.ViewColumn(
                        menu_text=_("&Time spent"),
                        help_text=_("Show/hide time spent column"),
                        setting="timeSpent",
                        viewer=self,
                    ),
                    uicommand.ViewColumn(
                        menu_text=_("&Budget left"),
                        help_text=_("Show/hide budget left column"),
                        setting="budgetLeft",
                        viewer=self,
                    ),
                ),
                uicommand.SubMenu(
                    _("&Financial"),
                    uicommand.ViewColumns(
                        menu_text=_("&All financial columns"),
                        help_text=_("Show/hide all finance-related columns"),
                        setting=["hourlyFee", "fixedFee", "revenue"],
                        viewer=self,
                    ),
                    uicommand.Separator(),
                    uicommand.ViewColumn(
                        menu_text=_("&Hourly fee"),
                        help_text=_("Show/hide hourly fee column"),
                        setting="hourlyFee",
                        viewer=self,
                    ),
                    uicommand.ViewColumn(
                        menu_text=_("&Fixed fee"),
                        help_text=_("Show/hide fixed fee column"),
                        setting="fixedFee",
                        viewer=self,
                    ),
                    uicommand.ViewColumn(
                        menu_text=_("&Revenue"),
                        help_text=_("Show/hide revenue column"),
                        setting="revenue",
                        viewer=self,
                    ),
                ),
            ]
        )
        commands.extend(
            [
                uicommand.ViewColumn(
                    menu_text=_("&Manual ordering"),
                    help_text=_("Show/hide the manual ordering column"),
                    setting="ordering",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("&Description"),
                    help_text=_("Show/hide description column"),
                    setting="description",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("&Prerequisites"),
                    help_text=_("Show/hide prerequisites column"),
                    setting="prerequisites",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("&Dependents"),
                    help_text=_("Show/hide dependents column"),
                    setting="dependencies",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("&Percentage complete"),
                    help_text=_("Show/hide percentage complete column"),
                    setting="percentageComplete",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("&Attachments"),
                    help_text=_("Show/hide attachment column"),
                    setting="attachments",
                    viewer=self,
                ),
            ]
        )
        commands.append(
            uicommand.ViewColumn(
                menu_text=_("&Notes"),
                help_text=_("Show/hide notes column"),
                setting="notes",
                viewer=self,
            )
        )
        commands.extend(
            [
                uicommand.ViewColumn(
                    menu_text=_("&Categories"),
                    help_text=_("Show/hide categories column"),
                    setting="categories",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("Category &icons"),
                    help_text=_("Show/hide category icons column"),
                    setting="categoryIcons",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("&Priority"),
                    help_text=_("Show/hide priority column"),
                    setting="priority",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("&Reminder"),
                    help_text=_("Show/hide reminder column"),
                    setting="reminder",
                    viewer=self,
                ),
                uicommand.ViewColumn(
                    menu_text=_("&ID"),
                    help_text=_("Show/hide ID column"),
                    setting="id",
                    viewer=self,
                ),
            ]
        )
        return commands

    def create_mode_toolbar_ui_commands(self):
        tree_or_list_ui_command = uicommand.TaskViewerTreeOrListChoice(
            viewer=self
        )
        return super().create_mode_toolbar_ui_commands() + (
            tree_or_list_ui_command,
        )

    def has_modes(self):
        return True

    def get_mode_ui_commands(self):
        return [
            uicommand.DisabledLabel(_("Show tasks as")),
            uicommand.Separator(),
        ] + [
            uicommand.TaskViewerTreeOrListOption(
                menu_text=menu_text,
                value=value,
                viewer=self,
            )
            for (menu_text, value) in zip(
                uicommand.TaskViewerTreeOrListChoice.choice_labels,
                uicommand.TaskViewerTreeOrListChoice.choice_data,
            )
        ]

    def create_column_popup_menu(self):
        return taskcoachlib.gui.menu.ColumnPopupMenu(self)

    def set_sort_by_task_status_first(self, *args, **kwargs):
        super().set_sort_by_task_status_first(*args, **kwargs)
        self.show_sort_order()

    def get_sort_order_image(self):
        if self.is_sort_order_ascending():
            if self.is_sort_by_task_status_first():
                return "taskcoach_actions_arrow_down_with_status_icon"
            return "nuvola_actions_go-down"
        else:
            if self.is_sort_by_task_status_first():
                return "taskcoach_actions_arrow_up_with_status_icon"
            return "nuvola_actions_go-up"

    def set_search_filter(self, search_string, *args, **kwargs):
        super().set_search_filter(search_string, *args, **kwargs)
        if search_string:
            self.expand_all()

    def set_tree_mode(self, value):
        self.options.treemode = value
        self.presentation().set_tree_mode(value)
        self.widget.show_expand_buttons(value)
        # Mode switch goes through Sorter.reset() which fires a sort
        # event (not add/remove), so onPresentationChanged doesn't fire.
        # The rebuild recomputes scrollbars only through
        # scroll_to_selection, which is gated on there being a selection
        # and runs synchronously. On Windows the range must be
        # recomputed unconditionally and after the layout settles, so
        # reuse the same deferred adjustment that fixes
        # expand/collapse/add/delete.
        if hasattr(self.widget, "_schedule_scrollbar_adjustment"):
            self.widget._schedule_scrollbar_adjustment()
        # Center on selected item explicitly (no-op if nothing is
        # selected).
        if hasattr(self.widget, "scroll_to_selection_centered"):
            self.widget.scroll_to_selection_centered()
        patterns.Event(self.view_settings_changed_event_type(), self).send()

    def render_subject(self, task):
        return task.subject(recursive=not self.is_tree_viewer())

    def render_planned_start_date_time(self, task, human_readable=True):
        return self.rendered_value(
            task,
            task.planned_start_date_time,
            lambda x: render.date_time(x, human_readable=human_readable),
        )

    def render_due_date_time(self, task, human_readable=True):
        return self.rendered_value(
            task,
            task.due_date_time,
            lambda x: render.date_time(x, human_readable=human_readable),
        )

    def render_actual_start_date_time(self, task, human_readable=True):
        return self.rendered_value(
            task,
            task.actual_start_date_time,
            lambda x: render.date_time(x, human_readable=human_readable),
        )

    def render_completion_date_time(self, task, human_readable=True):
        return self.rendered_value(
            task,
            task.completion_date_time,
            lambda x: render.date_time(x, human_readable=human_readable),
        )

    def render_recurrence(self, task):
        return self.rendered_value(task, task.recurrence, render.recurrence)

    def render_prerequisites(self, task):
        return self.render_subjects_of_related_items(task, task.prerequisites)

    def render_dependencies(self, task):
        return self.render_subjects_of_related_items(task, task.dependencies)

    def render_time_left(self, task):
        return self.rendered_value(
            task, task.time_left, render.time_left, task.completed()
        )

    def render_time_spent(self, task):
        return self.rendered_value(
            task, task.time_spent, self._render_time_spent
        )

    def render_budget(self, task):
        return self.rendered_value(task, task.budget, self._render_budget)

    def render_budget_left(self, task):
        return self.rendered_value(task, task.budget_left, self._render_budget)

    def render_revenue(self, task):
        return self.rendered_value(task, task.revenue, render.monetary_amount)

    def render_hourly_fee(self, task):
        # hourly_fee has no recursive value
        return render.monetary_amount(task.hourly_fee())

    def render_fixed_fee(self, task):
        return self.rendered_value(
            task, task.fixed_fee, render.monetary_amount
        )

    def render_percentage_complete(self, task):
        return self.rendered_value(
            task, task.percentage_complete, render.percentage
        )

    def render_priority(self, task):
        return self.rendered_value(task, task.priority, render.priority) + " "

    def render_reminder(self, task, human_readable=True):
        return self.rendered_value(
            task,
            task.reminder,
            lambda x: render.date_time(x, human_readable=human_readable),
        )

    def rendered_value(
        self, item, get_value, render_value, *extra_render_args
    ):
        value = get_value(recursive=False)
        template = "%s"
        if self.is_item_collapsed(item):
            recursive_value = get_value(recursive=True)
            if value != recursive_value:
                value = recursive_value
                template = "(%s)"
        return template % render_value(value, *extra_render_args)

    def status_image_indices(self, task):
        """Return image index for the task's current status icon."""
        icon_id = task.status_icon_id()
        index = image_list_cache.get_index(icon_id)
        return {wx.TreeItemIcon_Normal: index}

    def category_icons_image_indices(self, task):
        """Return list of image indices for the task's category icons,
        in the order the categories' styles apply."""
        return [
            image_list_cache.get_index(c.effective_icon())
            for c in by_style_priority(task.categories())
            if c.effective_icon()
        ]

    def on_edit_planned_start_date_time(self, item, new_value):
        command.EditPlannedStartDateTimeCommand(
            items=[item],
            new_value=new_value,
            keep_delta=self.__dates_tied(item, "startdue"),
        ).do()

    def on_edit_due_date_time(self, item, new_value):
        command.EditDueDateTimeCommand(
            items=[item],
            new_value=new_value,
            keep_delta=self.__dates_tied(item, "duestart"),
        ).do()

    def __dates_tied(self, item, tie):
        # The adjust modes decide what follows a date
        # (docs/DURATION_CALCULATIONS.md, Stored Duration)
        return (
            settings.view.datestied == tie
            and item.planned_duration_mode() == "implicit"
        )

    def on_edit_actual_start_date_time(self, item, new_value):
        command.EditActualStartDateTimeCommand(
            items=[item], new_value=new_value
        ).do()

    def on_edit_completion_date_time(self, item, new_value):
        command.EditCompletionDateTimeCommand(
            items=[item], new_value=new_value
        ).do()

    def on_edit_percentage_complete(self, item, new_value):
        command.EditPercentageCompleteCommand(
            items=[item], new_value=new_value
        ).do()

    def on_edit_budget(self, item, new_value):
        command.EditBudgetCommand(items=[item], new_value=new_value).do()

    def on_edit_priority(self, item, new_value):
        command.EditPriorityCommand(items=[item], new_value=new_value).do()

    def on_edit_reminder_date_time(self, item, new_value):
        command.EditReminderDateTimeCommand(
            items=[item], new_value=new_value
        ).do()

    def on_edit_hourly_fee(self, item, new_value):
        command.EditHourlyFeeCommand(items=[item], new_value=new_value).do()

    def on_edit_fixed_fee(self, item, new_value):
        command.EditFixedFeeCommand(items=[item], new_value=new_value).do()

    def needs_second_refresh(self):
        # Only these columns change every second while tracking
        return any(
            self.is_visible_column_by_name(column)
            for column in ("timeSpent", "budgetLeft", "revenue")
        )

    def get_root_items(self):
        """If the viewer is in tree mode, return the real root items. If
        the viewer is in list mode, return all items."""
        return (
            super().get_root_items()
            if self.is_tree_viewer()
            else self.presentation()
        )

    def get_item_parent(self, item):
        return super().get_item_parent(item) if self.is_tree_viewer() else None

    def children(self, item=None):
        return (
            super().children(item)
            if (self.is_tree_viewer() or item is None)
            else []
        )


class CheckableTaskViewer(TaskViewer):
    def create_widget(self):
        image_list = self.create_image_list()  # Has side-effects
        self._columns = self.ordered_columns(self._create_columns())
        item_popup_menu = self.create_task_popup_menu()
        column_popup_menu = self.create_column_popup_menu()
        self._popup_menus.extend([item_popup_menu, column_popup_menu])
        widget = widgets.CheckTreeCtrl(
            self,
            self.columns(),
            self.on_select,
            self.on_check,
            uicommand.Edit(viewer=self),
            uicommand.TaskDragAndDrop(
                task_list=self.presentation(), viewer=self
            ),
            item_popup_menu,
            column_popup_menu,
            **self.widget_creation_keyword_arguments()
        )
        widget.SetImageList(image_list)
        # As the task view: list mode has no expanders' room
        widget.show_expand_buttons(self.is_tree_viewer())
        return widget

    def on_check(self, event, final):
        pass

    def get_is_item_checked(self, task):
        return False

    def get_item_parent_has_exclusive_children(self, task):
        return False


class TaskStatsViewer(BaseTaskViewer):
    default_title = _("Task statistics")
    default_bitmap = "nuvola_apps_kchart"

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("settings_section", "taskstatsviewer")
        super().__init__(*args, **kwargs)
        self.register_observer(
            self.on_pie_chart_angle_changed,
            event_type="%s.piechartangle" % self.settings_section(),
        )
        # The pie counts the statuses; the clock changes them too, in
        # its passes, after which the pie is redrawn once
        self.register_observer(
            self.on_attribute_changed,
            event_type=task.Task.status_changed_event_type(),
        )

    def create_widget(self):
        widget = wx.lib.agw.piectrl.PieCtrl(self)
        widget.SetShowEdges(False)
        widget.SetHeight(20)
        self.init_legend(widget)
        for dummy in task.Task.possible_statuses():
            widget._series.append(wx.lib.agw.piectrl.PiePart(1))
        return widget

    def create_clipboard_toolbar_ui_commands(self):
        return ()

    def create_edit_toolbar_ui_commands(self):
        return ()

    def create_creation_toolbar_ui_commands(self):
        return (
            uicommand.TaskNew(task_list=self.presentation()),
            uicommand.TaskNewFromTemplateButton(
                task_list=self.presentation(),
                icon_id="taskcoach_actions_newtmpl",
            ),
        )

    def create_action_toolbar_ui_commands(self):
        return tuple(
            [
                uicommand.ViewerHideTasks(task_status=status, viewer=self)
                for status in task.Task.possible_statuses()
            ]
        ) + (uicommand.ViewerPieChartAngle(viewer=self),)

    def init_legend(self, widget):
        legend = widget.GetLegend()
        legend.SetTransparent(False)
        legend.SetBackColour(wx.WHITE)
        legend.SetLabelFont(wx.SystemSettings.GetFont(wx.SYS_SYSTEM_FONT))
        legend.Show()

    def refresh(self):
        self.widget.SetAngle(self.options.piechartangle / 180.0 * math.pi)
        self.refresh_parts()
        self.widget.Refresh()

    def refresh_parts(self):
        series = self.widget._series
        tasks = self.presentation()
        total = len(tasks)
        counts = tasks.nr_of_tasks_per_status()
        for part, status in zip(series, task.Task.possible_statuses()):
            nr_tasks = counts[status]
            percentage = round(100.0 * nr_tasks / total) if total else 0
            part.SetLabel(status.count_label % (nr_tasks, percentage))
            part.SetValue(nr_tasks)
            part.SetColour(self.get_fg_color(status))
        # PietCtrl can't handle empty pie charts:
        if total == 0:
            series[0].SetValue(1)

    def get_fg_color(self, status):
        try:
            section = (
                "fgcolor_dark" if settings.window.theme_is_dark else "fgcolor"
            )
        except Exception:
            section = "fgcolor"
        color = wx.Colour(*settings.get(section, "%stasks" % status))
        if status == task.status.active and color == wx.BLACK:
            color = wx.BLUE
        return color

    def refresh_items(self, *args, **kwargs):
        self.refresh()

    def select(self, *args):
        pass

    # Nothing in the pie can be selected

    has_selection = has_single_selection = False

    def curselection(self):
        return []

    def is_tree_viewer(self):
        return False

    def on_pie_chart_angle_changed(self, event):
        self.refresh()
