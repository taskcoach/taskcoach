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

import re
from taskcoachlib import patterns


class Filter(patterns.SetDecorator):
    """Base class for filters that can operate in tree or list mode.

    In tree mode, when an item matches the filter criteria, its
    ancestors are automatically included to maintain the tree hierarchy.
    These ancestor items are tracked as "filter_forced" - they were
    added to preserve structure, not because they matched the filter
    criteria themselves.

    This tracking is important for filter chains (e.g., CategoryFilter
    -> ViewFilter). When an outer filter removes items, it can use
    get_accumulated_filter_forced() to identify ancestors that may have
    become orphans (no visible children) and should also be removed. See
    ViewFilter.reset() for the cleanup implementation."""

    def __init__(self, *args, **kwargs):
        self.__tree_mode = kwargs.pop("tree_mode", False)
        # Track items added as ancestors to maintain tree hierarchy, not
        # because they matched filter criteria. Used by outer filters
        # for orphan cleanup.
        self.__filter_forced = set()
        super().__init__(*args, **kwargs)
        self.reset()

    def thaw(self):
        super().thaw()
        if not self.is_frozen():
            self.reset()

    def set_tree_mode(self, tree_mode):
        self.__tree_mode = tree_mode
        observable = self.observable()
        if isinstance(observable, Filter):
            observable.set_tree_mode(tree_mode)
        elif not isinstance(observable, patterns.ObservableCollection):
            from taskcoachlib.meta.debug import log_step

            log_step(
                "set_tree_mode: unexpected observable type %s"
                % type(observable).__name__,
                prefix="FILTER",
            )
        self.reset()

    def tree_mode(self):
        return self.__tree_mode

    @classmethod
    def filter_change_event_type(cls):
        return "filter.change"

    @patterns.event_source
    def reset(self, event=None):
        """Recompute the filtered set based on current filter criteria.

        In tree mode, ancestors of matching items are included to
        maintain hierarchy. These ancestors are tracked in
        __filter_forced so that outer filters can identify and remove
        them if they become orphans (i.e., all their matching
        descendants are later filtered out)."""
        if self.is_frozen():
            return

        # Get items that directly match this filter's criteria
        direct_matches = set(self.filter_items(self.observable()))
        filtered_items = direct_matches.copy()

        # Reset and rebuild filter_forced tracking
        self.__filter_forced = set()
        if self.tree_mode():
            # In tree mode, include ancestors of matching items to
            # maintain tree structure. Track these as "filter_forced"
            # since they don't match criteria themselves - they're only
            # included for hierarchy.
            for item in direct_matches:
                for ancestor in item.ancestors():
                    if ancestor not in direct_matches:
                        self.__filter_forced.add(ancestor)
                        filtered_items.add(ancestor)

        self.remove_items_from_self(
            [item for item in self if item not in filtered_items], event=event
        )
        self.extend_self(
            [item for item in filtered_items if item not in self], event=event
        )
        patterns.Event(self.filter_change_event_type(), self).send()

    def get_accumulated_filter_forced(self):
        """Return filter_forced items accumulated from the entire filter
        chain.

        Walks up the filter chain (via observable()) to collect all
        items that were added as ancestors by any filter in the chain.
        This is used by the outermost filter (typically ViewFilter) to
        identify items that may need cleanup if they've become orphans.

        Example: CategoryFilter adds a parent as ancestor of a
        categorized child. ViewFilter later hides the child (completed).
        ViewFilter uses this method to find that the parent was
        filter_forced, and removes it since it has no visible children.
        """
        accumulated = self.__filter_forced.copy()
        try:
            inner = self.observable()
            if hasattr(inner, "get_accumulated_filter_forced"):
                accumulated |= inner.get_accumulated_filter_forced()
        except AttributeError:
            from taskcoachlib.meta.debug import log_step

            log_step(
                "get_accumulated_filter_forced: AttributeError on observable",
                prefix="FILTER",
            )
        return accumulated

    def filter_items(self, items):
        """filter returns the items that pass the filter."""
        raise NotImplementedError

    def root_items(self):
        return [item for item in self if item.parent() is None]

    def on_add_item(self, event):
        self.reset()

    def on_remove_item(self, event):
        self.reset()


class SelectedItemsFilter(Filter):
    def __init__(self, *args, **kwargs):
        self.__selected_items = set(kwargs.pop("selected_items", []))
        self.__include_sub_items = kwargs.pop("include_sub_items", True)
        super().__init__(*args, **kwargs)

    @patterns.event_source
    def remove_items_from_self(self, items, event=None):
        super().remove_items_from_self(items, event)
        self.__selected_items.difference_update(set(items))
        if not self.__selected_items:
            self.extend_self(self.observable(), event)

    def filter_items(self, items):
        if self.__selected_items:
            result = [
                item
                for item in items
                if self.item_or_ancestor_in_selected_items(item)
            ]
            if self.__include_sub_items:
                for item in result[:]:
                    result.extend(item.children(recursive=True))
            return result
        else:
            return [item for item in items if item not in self]

    def item_or_ancestor_in_selected_items(self, item):
        if item in self.__selected_items:
            return True
        elif item.parent():
            return self.item_or_ancestor_in_selected_items(item.parent())
        else:
            return False


class SearchFilter(Filter):
    def __init__(self, *args, **kwargs):
        search_string = kwargs.pop("search_string", "")
        match_case = kwargs.pop("match_case", False)
        include_sub_items = kwargs.pop("include_sub_items", False)
        search_description = kwargs.pop("search_description", False)
        regular_expression = kwargs.pop("regular_expression", False)

        self.set_search_filter(
            search_string,
            match_case=match_case,
            include_sub_items=include_sub_items,
            search_description=search_description,
            regular_expression=regular_expression,
            do_reset=False,
        )

        super().__init__(*args, **kwargs)

    def set_search_filter(
        self,
        search_string,
        match_case=False,
        include_sub_items=False,
        search_description=False,
        regular_expression=False,
        do_reset=True,
    ):
        self.__include_sub_items = include_sub_items
        self.__search_description = search_description
        self.__search_predicate = self.__compile_search_predicate(
            search_string, match_case, regular_expression
        )
        if do_reset:
            self.reset()

    @staticmethod
    def __compile_search_predicate(
        search_string, match_case, regular_expression
    ):
        if not search_string:
            return ""
        flag = 0 if match_case else re.IGNORECASE | re.UNICODE
        if regular_expression:
            try:
                rx = re.compile(search_string, flag)
            except re.error:
                if match_case:
                    return lambda x: x.find(search_string) != -1
                else:
                    return (
                        lambda x: x.lower().find(search_string.lower()) != -1
                    )
            else:
                return rx.search
        elif match_case:
            return lambda x: x.find(search_string) != -1
        else:
            return lambda x: x.lower().find(search_string.lower()) != -1

    def filter_items(self, items):
        return (
            [
                item
                for item in items
                if self.__search_predicate(self.__item_text(item))
            ]
            if self.__search_predicate
            else items
        )

    def __item_text(self, item):
        text = self.__item_own_text(item)
        if self.__include_sub_items:
            parent = item.parent()
            while parent:
                text += self.__item_own_text(parent)
                parent = parent.parent()
        if self.tree_mode():
            text += " ".join(
                [
                    self.__item_own_text(child)
                    for child in item.children(recursive=True)
                    if child in self.observable()
                ]
            )
        return text

    def __item_own_text(self, item):
        text = item.subject()
        if self.__search_description:
            text += item.description()
        return text
