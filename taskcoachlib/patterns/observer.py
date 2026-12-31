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

from . import singleton
import contextlib
import functools
import weakref


class List(list):
    def __eq__(self, other):
        """Subclasses of List are always considered to be unequal, even
        when their contents are the same. This is because List
        subclasses are used as Collections of domain objects. When
        compared to other types, the contents are compared."""
        if isinstance(other, List):
            return self is other
        else:
            return list(self) == other

    def remove_items(self, items):
        """List.remove_items is the opposite of list.extend. Useful for
        ObservableList to be able to generate just one notification
        when removing multiple items."""
        for item in items:
            # No super() to prevent overridden remove method from being
            # invoked
            list.remove(self, item)


class Set(set):
    """The builtin set type does not like keyword arguments, so to keep
    it happy we don't pass these on."""

    def __new__(cls, iterable=None, *args, **kwargs):
        return set.__new__(cls, iterable)


class Event:
    """Event represents notification events. Events can notify about a
    single event type for a single source or for multiple event types
    and multiple sources at the same time. The Event methods try to make
    both uses easy.

    This creates an event for one type, one source and one value
    >>> event = Event('event type', 'event source', 'new value')

    To add more event sources with their own value:
    >>> event.add_source('another source', 'another value')

    To add a source with a different event type:
    >>> event.add_source(
    ...     'yet another source', 'its value', type='another type'
    ... )
    """

    def __init__(self, type=None, source=None, *values):
        self.__sources_and_values_by_type = (
            {}
            if type is None
            else {type: {} if source is None else {source: values}}
        )

    def __repr__(self):
        return "Event(%s)" % (self.__sources_and_values_by_type)

    def __eq__(self, other):
        """Events compare equal when all their data is equal."""
        return (
            self.sources_and_values_by_type()
            == other.sources_and_values_by_type()
        )

    def add_source(self, source, *values, **kwargs):
        """Add a source with optional values to the event. Optionally
        specify the type as keyword argument. If no type is specified,
        the source and values are added for a random type, i.e. only
        omit the type if the event has only one type."""
        event_type = kwargs.pop("type", self.type())
        current_values = set(
            self.__sources_and_values_by_type.setdefault(
                event_type, {}
            ).setdefault(source, tuple())
        )
        current_values |= set(values)
        self.__sources_and_values_by_type.setdefault(event_type, {})[
            source
        ] = tuple(current_values)

    def type(self):
        """Return the event type. If there are multiple event types,
        this method returns an arbitrary event type. This method is
        useful if the caller is sure this event instance has exactly one
        event type."""
        return list(self.types())[0] if self.types() else None

    def types(self):
        """Return the set of event types that this event is
        notifying."""
        return set(self.__sources_and_values_by_type.keys())

    def sources(self, *types):
        """Return the set of all sources of this event instance, or the
        sources for specific event types."""
        types = types or self.types()
        sources = set()
        for type in types:
            sources |= set(
                self.__sources_and_values_by_type.get(type, dict()).keys()
            )
        return sources

    def sources_and_values_by_type(self):
        """Return all data {type: {source: values}}."""
        return self.__sources_and_values_by_type

    def value(self, source=None, type=None):
        """Return the value that belongs to source. If there are
        multiple values, this method returns only the first one. So this
        method is useful if the caller is sure there is only one value
        associated with source. If source is None return the value of an
        arbitrary source. This latter option is useful if the caller is
        sure there is only one source."""
        return self.values(source, type)[0]

    def values(self, source=None, type=None):
        """Return the values that belong to source. If source is None
        return the values of an arbitrary source. This latter option is
        useful if the caller is sure there is only one source."""
        type = type or self.type()
        source = (
            source or list(self.__sources_and_values_by_type[type].keys())[0]
        )
        return self.__sources_and_values_by_type.get(type, {}).get(source, [])

    def sub_event(self, *types_and_sources):
        """Create a new event that contains a subset of the data of this
        event."""
        sub_event = self.__class__()
        for type, source in types_and_sources:
            sources_to_add = self.sources(type)
            if source is not None:
                # Make sure source is actually in self.sources(type):
                sources_to_add &= set([source])
            kwargs = dict(
                type=type
            )  # Python doesn't allow type=type after *values
            for each_source in sources_to_add:
                sub_event.add_source(
                    each_source, *self.values(each_source, type), **kwargs
                )
        return sub_event

    def send(self):
        """Send this event to observers of the type(s) of this event."""
        Publisher().notify_observers(self)


def event_source(f):
    """Decorate methods that send events with code to optionally create
    the event and optionally send it. This allows for sending just one
    event for chains of multiple methods that each need to send an
    event."""

    @functools.wraps(f)
    def decorator(*args, **kwargs):
        event = kwargs.pop("event", None)
        notify = event is None  # We only notify if we're the event creator
        kwargs["event"] = event = event if event else Event()
        result = f(*args, **kwargs)
        if notify:
            event.send()
        return result

    return decorator


class _Unsent:
    """The event of a computed value set quietly: takes its sources and
    builds and sends nothing."""

    def add_source(self, *args, **kwargs):
        pass

    def send(self):
        pass


_UNSENT = _Unsent()
_quiet = 0


@contextlib.contextmanager
def computed_values_quietly():
    """Computed values (statuses, styles) set within send no event:
    while a file is read, every view and listener is frozen and takes
    every value anew once it is read (docs/WINDOW_GEOMETRY.md, Opening
    the File). Stored values still send theirs."""
    global _quiet
    _quiet += 1
    try:
        yield
    finally:
        _quiet -= 1


def computed_values_quiet():
    return _quiet > 0


def computed_event_source(f):
    """event_source for a computed value's setter: within
    computed_values_quietly() it builds and sends no event."""
    loud = event_source(f)

    @functools.wraps(f)
    def decorator(*args, **kwargs):
        if _quiet and kwargs.get("event") is None:
            kwargs["event"] = _UNSENT
            return f(*args, **kwargs)
        return loud(*args, **kwargs)

    return decorator


class WeakMethodProxy:
    """Weak-reference wrapper for bound methods registered as observers.

    Uses weakref.WeakMethod so Publisher does not prevent GC of the
    subscriber's owning object.  When the owner is collected, alive()
    returns False and __call__ is a silent no-op.

    Replaces the legacy MethodProxy which held strong references (a
    workaround for a Python 2.5 bound-method comparison bug that does
    not exist in Python 3).
    """

    __slots__ = ("_ref", "_hash", "_on_freed", "_subscription")

    def __init__(self, method):
        self._ref = weakref.WeakMethod(method, self._freed)
        # Set by the Publisher once registered: told when the
        # subscriber is freed, and the (type, source) it is in
        self._on_freed = None
        self._subscription = None
        # Cache hash - must survive after referent dies, because
        # set.discard() needs it during cleanup.
        self._hash = hash(
            (
                method.__self__.__class__,
                id(method.__self__),
                method.__func__,
            )
        )

    def alive(self):
        return self._ref() is not None

    def _freed(self, ref):
        if self._on_freed is not None:
            self._on_freed(self)

    def __call__(self, *args, **kwargs):
        method = self._ref()
        if method is not None:
            return method(*args, **kwargs)

    def __eq__(self, other):
        if not isinstance(other, WeakMethodProxy):
            return NotImplemented
        ref_self = self._ref()
        ref_other = other._ref()
        if ref_self is None or ref_other is None:
            return self is other  # dead proxies only equal themselves
        return (
            ref_self.__self__.__class__ is ref_other.__self__.__class__
            and ref_self.__self__ is ref_other.__self__
            and ref_self.__func__ is ref_other.__func__
        )

    def __ne__(self, other):
        return not (self == other)

    def __hash__(self):
        return self._hash

    def __repr__(self):
        method = self._ref()
        if method is not None:
            return "WeakMethodProxy(%s)" % method
        return "WeakMethodProxy(<dead>)"

    @property
    def __self__(self):
        method = self._ref()
        return method.__self__ if method is not None else None


def _is_dead_observer(observer, exc):
    """Whether the observer failed because its wx object is gone."""
    import wx
    from wx import siplib

    owner = observer.__self__
    if isinstance(owner, wx.Object) and siplib.isdeleted(owner):
        return True
    if not (isinstance(exc, RuntimeError) and "has been deleted" in str(exc)):
        return False
    # Count a deleted C++ object only when the observer's own code
    # touched it, not a listener it called (e.g. MasterScheduler sending
    # a message that a closed viewer receives).
    tb = exc.__traceback__
    while tb.tb_next is not None:
        tb = tb.tb_next
    return tb.tb_frame.f_locals.get("self") is owner


def failure_site(exc):
    """The type of exc and the line that raised it: the same for each
    repeat of a failure, unlike its message (values, addresses)."""
    tb = exc.__traceback__
    if tb is None:
        return (type(exc),)
    while tb.tb_next is not None:
        tb = tb.tb_next
    return type(exc), tb.tb_frame.f_code.co_filename, tb.tb_lineno


# An observer that fails on every event (e.g. every tick) logs its
# traceback the first time, then only a count every _REPEAT_LOG_EVERY.
_REPEAT_LOG_EVERY = 100
_failure_counts = {}


def _log_observer_failure(observer, types, exc, dead):
    from taskcoachlib.meta.debug import log_step

    key = (id(observer.__self__), observer, failure_site(exc))
    count = _failure_counts.get(key, 0) + 1
    _failure_counts[key] = count
    outcome = "removing" if dead else "kept"
    if count == 1 or dead:
        log_step(
            "Observer exception: %s on %s - %s" % (observer, types, outcome),
            prefix="OBSERVER",
            exc=True,
        )
    elif count % _REPEAT_LOG_EVERY == 0:
        log_step(
            "Observer exception repeated %d times: %s on %s: %r - %s"
            % (count, observer, types, exc, outcome),
            prefix="OBSERVER",
        )


def _unsubscribe_on_destroy(window):
    """End all the window's subscriptions when it is destroyed, however
    that happens, so no event reaches a deleted window
    (docs/PUBLISHER_OBSERVER.md, Signaling System Cleanup)."""
    import wx

    if getattr(window, "_unsubscribes_on_destroy", False):
        return
    window._unsubscribes_on_destroy = True
    window_ref = weakref.ref(window)

    def on_destroy(event):
        event.Skip()
        # Child windows' destroy events reach this handler too
        if event.GetEventObject() is window_ref():
            Publisher().remove_observers_of(window_ref())

    wx.EvtHandler.Bind(window, wx.EVT_WINDOW_DESTROY, on_destroy)


def wrap_observer(decorated_method):
    """Wrap the observer argument (assumed to be the first after self)
    in a WeakMethodProxy."""

    def decorator(self, observer, *args, **kwargs):
        assert hasattr(observer, "__self__")
        observer = WeakMethodProxy(observer)
        return decorated_method(self, observer, *args, **kwargs)

    return decorator


def unwrap_observers(decorated_method):
    """Unwrap returned observers, filtering out dead weak references."""

    def decorator(*args, **kwargs):
        observers = decorated_method(*args, **kwargs)
        return [proxy._ref() for proxy in observers if proxy.alive()]

    return decorator


class _Value:
    """Holds a source that cannot be held weakly, such as a str: a
    value, never freed. Called, it returns it, as a weak reference."""

    __slots__ = ("_value",)

    def __init__(self, value):
        self._value = value

    def __call__(self):
        return self._value

    def __hash__(self):
        return hash(self._value)

    def __eq__(self, other):
        return isinstance(other, _Value) and self._value == other._value


def _reference(source, callback=None):
    try:
        return weakref.ref(source, callback)
    except TypeError:
        return _Value(source)


class _Source:
    """An event source of subscriptions, held weakly. Objects that
    compare equal share one, as they always matched each other's
    subscriptions."""

    __slots__ = ("ref", "holders", "keys")

    def __init__(self, ref):
        self.ref = ref  # Part of its subscriptions' keys
        self.holders = []  # Each object subscribed as it, weakly
        self.keys = set()


class Publisher(metaclass=singleton.Singleton):
    """Publisher is used to register for event notifications. It
    supports the publisher/subscribe pattern, also known as the observer
    pattern. Objects (Observers) interested in change notifications
    register a callback method via Publisher.register_observer. The
    callback should expect one argument; an instance of the Event class.
    Observers can register their interest in specific event types
    (topics), and optionally specific event sources, when registering.

    Implementation note:
    - Publisher is a Singleton class since all observables and all
    observers have to use exactly one registry to be sure that all
    observables can reach all observers."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.clear()

    def clear(self):
        """Clear the registry of observers. Mainly for testing
        purposes."""
        # {(event_type, source ref or None): set of WeakMethodProxy}
        self.__observers = {}
        # {source ref: _Source}: a source is held weakly, so its
        # subscriptions go when it is freed
        self.__sources = {}
        # Subscribers and sources freed since the last call, dropped at
        # the next: never while a dispatch walks the registry
        self.__freed = []

    def __purge(self):
        while self.__freed:
            freed = self.__freed.pop()
            if isinstance(freed, WeakMethodProxy):
                event_type, source = freed._subscription
                self.__remove(
                    (event_type, None if source is None else source.ref),
                    freed,
                )
            else:
                self.__source_freed(freed)

    def __source_freed(self, ref):
        source = self.__sources.pop(ref, None)
        if source is None:
            return
        live = None
        for holder in source.holders:
            live = holder()
            if live is not None:
                break
        keys, source.keys = source.keys, set()
        if live is not None:
            # An equal object subscribed too: its subscriptions stay
            source.ref = _reference(live, self.__freed.append)
            source.holders = [
                each for each in source.holders if each() is not None
            ]
            self.__sources[source.ref] = source
        for key in keys:
            observers = self.__observers.pop(key, None)
            if observers and live is not None:
                new_key = (key[0], source.ref)
                self.__observers.setdefault(new_key, set()).update(observers)
                source.keys.add(new_key)

    def __known(self, source):
        """The _Source an object is subscribed as, or None."""
        try:
            return self.__sources.get(_reference(source))
        except TypeError:
            return None  # Not hashable: never a subscription's source

    def __remove(self, key, observer):
        observers = self.__observers.get(key)
        if observers is None:
            return
        observers.discard(observer)
        if observers:
            return
        del self.__observers[key]
        source = self.__sources.get(key[1]) if key[1] is not None else None
        if source is not None:
            source.keys.discard(key)
            if not source.keys:
                self.__sources.pop(source.ref, None)

    @wrap_observer
    def register_observer(self, observer, event_type, event_source=None):
        """Register an observer for an event type. The observer is a
        callback method that should expect one argument, an instance of
        Event. The event_type can be anything hashable, typically a
        string. When passing a specific event_source, the observer is
        only called when the event originates from the specified
        event_source."""

        self.__purge()
        source = None
        if event_source is not None:
            source = self.__known(event_source)
            if source is None:
                source = _Source(_reference(event_source, self.__freed.append))
                self.__sources[source.ref] = source
            if not any(each() is event_source for each in source.holders):
                source.holders = [
                    each for each in source.holders if each() is not None
                ]
                source.holders.append(_reference(event_source))
        key = (event_type, None if source is None else source.ref)
        observers = self.__observers.setdefault(key, set())
        if source is not None:
            source.keys.add(key)
        if observer not in observers:
            observer._subscription = (event_type, source)
            observer._on_freed = self.__freed.append
            observers.add(observer)
        import wx

        if isinstance(observer.__self__, wx.Window):
            _unsubscribe_on_destroy(observer.__self__)

    def remove_observers_of(self, owner):
        """Remove every subscription of the owner's methods, however
        they were registered."""
        self.__purge()
        for key in list(self.__observers):
            for each in list(self.__observers.get(key, ())):
                if each.__self__ is owner:
                    self.__remove(key, each)

    @wrap_observer
    def remove_observer(self, observer, event_type=None, event_source=None):
        """Remove an observer. If no event type is specified, the
        observer is removed for all event types. If an event type is
        specified the observer is removed for that event type only. If
        no event source is specified, the observer is removed for all
        event sources. If an event source is specified, the observer is
        removed for that event source only. If both an event type and an
        event source are specified, the observer is removed for the
        combination of that specific event type and event source
        only."""

        self.__purge()
        # First, create a match function that will select the
        # combination of event source and event type we're looking for:

        # None means any: an empty collection is a source, not "any"
        source_ref = None
        if event_source is not None:
            source = self.__known(event_source)
            if source is None:
                return  # Never subscribed to as a source
            source_ref = source.ref

        def match(key):
            return (event_type is None or key[0] == event_type) and (
                event_source is None or key[1] is source_ref
            )

        # Next, remove observers that are registered for the event
        # source and event type we're looking for, i.e. that match:
        for key in [key for key in list(self.__observers) if match(key)]:
            self.__remove(key, observer)

    def notify_observers(self, event):
        """Notify observers of the event. The event type and sources are
        extracted from the event."""
        if not event.sources():
            return
        self.__purge()
        # Collect observers *and* the types and sources they are
        # registered for: {observer: {(type, source): its key, ...}}
        observers = dict()
        types = event.types()
        # Include observers not registered for a specific event source:
        for source in event.sources() | set([None]):
            source_ref = None
            if source is not None:
                known = self.__known(source)
                if known is None:
                    continue  # No subscription to this source
                source_ref = known.ref
            for type in types:
                key = (type, source_ref)
                for observer in tuple(self.__observers.get(key, ())):
                    if observer.alive():
                        observers.setdefault(observer, {})[
                            (type, source)
                        ] = key
        import wx

        if wx.GetApp() and getattr(wx.GetApp(), "quitting", False):
            return
        failed_entries = []
        for observer, types_and_sources in observers.items():
            sub_event = event.sub_event(*types_and_sources.keys())
            if sub_event.types():
                try:
                    observer(sub_event)
                except Exception as exc:
                    dead = _is_dead_observer(observer, exc)
                    _log_observer_failure(
                        observer, sub_event.types(), exc, dead
                    )
                    if dead:
                        for key in types_and_sources.values():
                            failed_entries.append((key, observer))
        # Prune observers whose wx object was destroyed. Any other
        # failure keeps the observer, so one bad tick cannot silently
        # stop, e.g., the per-second scheduler.
        for key, failed_proxy in failed_entries:
            self.__remove(key, failed_proxy)

    @unwrap_observers
    def observers(self, event_type=None):
        """Get the currently registered observers. Optionally specify
        a specific event type to get observers for that event type
        only."""
        self.__purge()
        if event_type:
            return self.__observers.get((event_type, None), set())
        else:
            result = set()
            for observers in self.__observers.values():
                result |= observers
            return result


class Observer:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.__observers = set()

    def register_observer(self, observer, *args, **kwargs):
        self.__observers.add(observer)
        Publisher().register_observer(observer, *args, **kwargs)

    def remove_observer(self, observer, *args, **kwargs):
        self.__observers.discard(observer)
        Publisher().remove_observer(observer, *args, **kwargs)

    def remove_instance(self):
        for observer in self.__observers.copy():
            self.remove_observer(observer)


class Decorator(Observer):
    def __init__(self, observable, *args, **kwargs):
        self.__observable = observable
        super().__init__(*args, **kwargs)

    def observable(self, recursive=False):
        if recursive:
            try:
                return self.__observable.observable(recursive=True)
            except AttributeError:
                pass
        return self.__observable

    def __getattr__(self, attribute):
        return getattr(self.observable(), attribute)


class ObservableCollection:
    def __hash__(self):
        """Make ObservableCollections suitable as keys in
        dictionaries."""
        return hash(id(self))

    def detach(self):
        """Break cycles"""

    @classmethod
    def add_item_event_type(cls):
        """The event type used to notify observers that one or more
        items have been added to the collection."""
        return "%s.add" % cls

    @classmethod
    def remove_item_event_type(cls):
        """The event type used to notify observers that one or more
        items have been removed from the collection."""
        return "%s.remove" % cls

    @classmethod
    def modification_event_types(cls):
        try:
            event_types = super().modification_event_types()
        except AttributeError:
            event_types = []
        return event_types + [
            cls.add_item_event_type(),
            cls.remove_item_event_type(),
        ]


class ObservableSet(ObservableCollection, Set):
    def __eq__(self, other):
        if isinstance(other, self.__class__):
            result = self is other
        else:
            result = set(self) == set(other)
        return result

    # Python drops the hash of a class that defines __eq__()
    def __hash__(self):
        return hash(id(self))

    @event_source
    def append(self, item, event=None):
        self.add(item)
        event.add_source(self, item, type=self.add_item_event_type())

    @event_source
    def extend(self, items, event=None):
        if not items:
            return
        self.update(items)
        event.add_source(self, *items, **dict(type=self.add_item_event_type()))

    @event_source
    def remove(self, item, event=None):
        super().remove(item)
        event.add_source(self, item, type=self.remove_item_event_type())

    @event_source
    def remove_items(self, items, event=None):
        if not items:
            return
        self.difference_update(items)
        event.add_source(
            self, *items, **dict(type=self.remove_item_event_type())
        )

    @event_source
    def clear(self, event=None):
        if not self:
            return
        items = tuple(self)
        super().clear()
        event.add_source(
            self, *items, **dict(type=self.remove_item_event_type())
        )


class ObservableList(ObservableCollection, List):
    """ObservableList is a list that notifies observers
    when items are added to or removed from the list."""

    @event_source
    def append(self, item, event=None):
        super().append(item)
        event.add_source(self, item, type=self.add_item_event_type())

    @event_source
    def extend(self, items, event=None):
        if not items:
            return
        super().extend(items)
        event.add_source(self, *items, **dict(type=self.add_item_event_type()))

    @event_source
    def remove(self, item, event=None):
        super().remove(item)
        event.add_source(self, item, type=self.remove_item_event_type())

    @event_source
    def remove_items(self, items, event=None):
        if not items:
            return
        super().remove_items(items)
        event.add_source(
            self, *items, **dict(type=self.remove_item_event_type())
        )

    @event_source
    def clear(self, event=None):
        if not self:
            return
        items = tuple(self)
        del self[:]
        event.add_source(
            self, *items, **dict(type=self.remove_item_event_type())
        )


class CollectionDecorator(Decorator, ObservableCollection):
    """CollectionDecorator observes an ObservableCollection and is an
    ObservableCollection itself too. Its purpose is to decorate another
    collection and add some behaviour, such as sorting or filtering.
    Users of this class shouldn't see a difference between using the
    original collection or a decorated version."""

    def __init__(self, observed_collection, *args, **kwargs):
        super().__init__(observed_collection, *args, **kwargs)
        self.__freeze_count = 0
        observable = self.observable()
        self.register_observer(
            self.on_add_item,
            event_type=observable.add_item_event_type(),
            event_source=observable,
        )
        self.register_observer(
            self.on_remove_item,
            event_type=observable.remove_item_event_type(),
            event_source=observable,
        )
        self.extend_self(observable)

    def __repr__(self):
        return "%s(%s)" % (
            self.__class__,
            super().__repr__(),
        )

    def freeze(self):
        if isinstance(self.observable(), CollectionDecorator):
            self.observable().freeze()
        self.__freeze_count += 1

    def thaw(self):
        self.__freeze_count -= 1
        if isinstance(self.observable(), CollectionDecorator):
            self.observable().thaw()

    def is_frozen(self):
        return self.__freeze_count != 0

    def detach(self):
        self.remove_observer(self.on_add_item)
        self.remove_observer(self.on_remove_item)
        self.observable().detach()
        super().detach()

    def on_add_item(self, event):
        """The default behaviour is to simply add the items that are
        added to the original collection to this collection too.
        Extend to add behaviour."""
        self.extend_self(event.values())

    def on_remove_item(self, event):
        """The default behaviour is to simply remove the items that are
        removed from the original collection from this collection too.
        Extend to add behaviour."""
        self.remove_items_from_self(event.values())

    def extend_self(self, items, event=None):
        """Provide a method to extend this collection without delegating
        to the observed collection."""
        return super().extend(items, event=event)

    def remove_items_from_self(self, items, event=None):
        """Provide a method to remove items from this collection without
        delegating to the observed collection."""
        return super().remove_items(items, event=event)

    # Delegate changes to the observed collection

    def append(self, *args, **kwargs):
        return self.observable().append(*args, **kwargs)

    def extend(self, *args, **kwargs):
        return self.observable().extend(*args, **kwargs)

    def remove(self, *args, **kwargs):
        return self.observable().remove(*args, **kwargs)

    def remove_items(self, *args, **kwargs):
        return self.observable().remove_items(*args, **kwargs)


class ListDecorator(CollectionDecorator, ObservableList):
    pass


class SetDecorator(CollectionDecorator, ObservableSet):
    pass
