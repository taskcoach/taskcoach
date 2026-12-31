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

import calendar
from . import timedelta
from . import dateandtime as date


class Recurrence:
    """Class representing a recurring date."""

    units = ("daily", "weekly", "monthly", "yearly", "")

    def __init__(
        self,
        unit="",
        amount=1,
        same_weekday=False,
        maximum=0,
        count=0,
        stop_datetime=None,
        recur_based_on_completion=False,
        weekdays=None,
    ):
        assert unit in self.units
        assert amount >= 1
        self.unit = unit
        self.amount = amount
        self.stop_datetime = stop_datetime or date.DateTime()
        self.same_weekday = same_weekday
        # Maximum number of recurrences we give out, 0 == infinite:
        self.max = maximum
        self.count = count  # Actual number of recurrences given out so far
        self.recur_based_on_completion = recur_based_on_completion
        # Weekdays for weekly recurrence (list of 0-6, where 0=Monday)
        self.weekdays = weekdays if weekdays is not None else []

    def __call__(self, *date_times, **kwargs):
        result = [self._next_date_time(date_time) for date_time in date_times]
        if kwargs.get("next", True):
            # By default we expect our clients to call us once, but we
            # allow the client to tell us to expect more calls
            self.count += 1
            if self.__finished_recurring():
                self.unit = ""  # We're done with recurring
                return
        if len(result) > 1:
            return tuple(result)
        elif len(result) == 1:
            return result[0]
        else:
            return

    def __finished_recurring(self):
        """Return whether this recurrence is finished, either because
        the maximum number of recurrences has happened or because the
        end date for the reccurences has passed."""
        return (
            self.max != 0
            and self.count >= self.max
            or date.Now() > self.stop_datetime
        )

    def _next_date_time(self, date_time, amount=0):
        if date.DateTime() == date_time or not self.unit:
            return date_time
        amount = amount or self.amount
        if amount > 1:
            date_time = self._next_date_time(date_time, amount - 1)
        if self.unit == "yearly":
            return self._add_year(date_time)
        elif self.unit == "monthly":
            return self._add_month(date_time)
        else:
            return self._add_days(date_time)

    def _add_days(self, date_time):
        if self.unit == "weekly" and self.weekdays:
            # DateTime.weekday() returns isoweekday (1-7, Mon=1, Sun=7)
            # self.weekdays uses Python convention (0-6, Mon=0, Sun=6)
            # Convert stored weekdays to ISO: iso = python + 1
            current_iso = date_time.weekday()
            iso_weekdays = sorted([wd + 1 for wd in self.weekdays])
            # Find the next weekday in the list after current
            for wd in iso_weekdays:
                if wd > current_iso:
                    days_ahead = wd - current_iso
                    return date_time + timedelta.TimeDelta(days=days_ahead)
            # No weekday found this week, go to first selected day next
            # week
            first_iso = iso_weekdays[0]
            days_ahead = 7 - current_iso + first_iso
            return date_time + timedelta.TimeDelta(days=days_ahead)
        nr_of_days = dict(daily=1, weekly=7)[self.unit]
        return date_time + timedelta.TimeDelta(days=nr_of_days)

    def _add_month(self, date_time):
        year, month, day = date_time.year, date_time.month, date_time.day
        details = (date_time.hour, date_time.minute, date_time.second)
        if month == 12:  # If December, move to January next year
            year += 1
            month = 1
        else:
            month += 1
        if self.same_weekday:
            weekday = date_time.weekday()
            week_nr = min(
                3, (day - 1) // 7
            )  # In what week of the month falls aDate, allowable range 0-3
            day = (
                week_nr * 7 + 1
            )  # The earliest possible day that is on the same weekday as aDate
            result = date.DateTime(year, month, day, *details)
            while result.weekday() != weekday:
                day += 1
                result = date.DateTime(year, month, day, *details)
            return result
        else:
            while True:  # Find a valid date in the next month
                try:
                    return date.DateTime(year, month, day, *details)
                except ValueError:
                    day -= 1

    def _add_year(self, date_time):
        if (
            calendar.isleap(date_time.year)
            and date_time.month <= 2
            and date_time.day <= 28
        ) or (calendar.isleap(date_time.year + 1) and date_time.month >= 3):
            days = 366
        else:
            days = 365
        new_dt = date_time + timedelta.TimeDelta(days=days)
        if self.same_weekday:
            # Find the nearest date in new_dt's year that is on the
            # right
            # weekday:
            weekday, year = date_time.weekday(), new_dt.year
            new_earlier = new_later = new_dt
            while new_earlier.weekday() != weekday:
                new_earlier = new_earlier - timedelta.ONE_DAY
            while new_later.weekday() != weekday:
                new_later = new_later + timedelta.ONE_DAY
            if new_earlier.year != year:
                new_dt = new_later
            else:
                new_dt = new_earlier
        return new_dt

    def copy(self):
        return self.__class__(
            self.unit,
            self.amount,
            self.same_weekday,
            self.max,
            count=self.count,
            stop_datetime=self.stop_datetime,
            recur_based_on_completion=self.recur_based_on_completion,
            weekdays=list(self.weekdays),
        )

    def __eq__(self, other):
        try:
            return (
                self.unit == other.unit
                and self.amount == other.amount
                and self.same_weekday == other.same_weekday
                and self.max == other.max
                and self.count == other.count
                and self.stop_datetime == other.stop_datetime
                and self.recur_based_on_completion
                == other.recur_based_on_completion
                and self.weekdays == other.weekdays
            )
        except AttributeError:
            from taskcoachlib.meta.debug import log_step

            log_step(
                "__eq__ AttributeError: self=%r other=%r" % (self, other),
                prefix="RECUR",
            )
            return False

    def __lt__(self, other):
        try:
            return self.units.index(self.unit) < self.units.index(
                other.unit
            ) or (
                self.units.index(self.unit) == self.units.index(other.unit)
                and self.amount < other.amount
            )
        except AttributeError:
            from taskcoachlib.meta.debug import log_step

            log_step(
                "__lt__ AttributeError: self=%r other=%r" % (self, other),
                prefix="RECUR",
            )
            return True

    def __bool__(self):
        return bool(self.unit)
