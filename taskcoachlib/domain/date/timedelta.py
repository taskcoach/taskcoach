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

import datetime
import math
from typing import Tuple
from .fix import round_fix


class TimeDelta(datetime.timedelta):
    """A duration in whole seconds, as DateTime: every way of making one
    drops the microseconds (docs/MASTER_SCHEDULER_REFACTOR.md, Time
    Resolution)."""

    milliseconds_per_second = 1000
    milliseconds_per_day = 24 * 60 * 60 * milliseconds_per_second

    def __new__(cls, *args, **kwargs):
        value = datetime.timedelta(*args, **kwargs)
        return datetime.timedelta.__new__(cls, value.days, value.seconds)

    def hoursMinutesSeconds(self) -> Tuple[int, int, int]:
        """Return a tuple (hours, minutes, seconds). Note that the
        caller is responsible for checking whether the TimeDelta
        instance is positive or negative."""
        if self < TimeDelta():
            seconds = 3600 * 24 - self.seconds
            days = abs(self.days) - 1
        else:
            seconds = self.seconds
            days = self.days
        hours, seconds = seconds // 3600, seconds % 3600
        minutes, seconds = seconds // 60, seconds % 60
        hours += days * 24
        return hours, minutes, seconds

    def sign(self):
        return -1 if self < TimeDelta() else 1

    def hours(self):
        """Timedelta expressed in number of hours."""
        hours, minutes, seconds = self.hoursMinutesSeconds()
        return self.sign() * (hours + (minutes / 60.0) + (seconds / 3600.0))

    def minutes(self):
        """Timedelta expressed in number of minutes."""
        hours, minutes, seconds = self.hoursMinutesSeconds()
        return self.sign() * (hours * 60 + minutes + (seconds / 60.0))

    def totalSeconds(self):
        """Timedelta expressed in number of seconds."""
        hours, minutes, seconds = self.hoursMinutesSeconds()
        return self.sign() * (hours * 3600 + minutes * 60 + seconds)

    def milliseconds(self):
        """Timedelta expressed in number of milliseconds."""
        # No need to use self.sign() since self.days is negative for
        # negative values
        return round_fix(
            (self.days * self.milliseconds_per_day)
            + (self.seconds * self.milliseconds_per_second)
        )

    def round(self, hours=0, minutes=0, seconds=0, always_up=False):
        """Round the timedelta to the nearest x units."""
        assert [hours, minutes, seconds].count(0) >= 2
        rounding_unit = hours * 3600 + minutes * 60 + seconds
        if rounding_unit:
            round_ = math.ceil if always_up else round_fix
            rounded_seconds = (
                round_(self.totalSeconds() / float(rounding_unit))
                * rounding_unit
            )
            return self.__class__(0, rounded_seconds)
        else:
            return self

    def __add__(self, other):
        """Make sure we return a TimeDelta instance and not a
        datetime.timedelta instance"""
        time_delta = super().__add__(other)
        return self.__class__(time_delta.days, time_delta.seconds)

    def __sub__(self, other):
        time_delta = super().__sub__(other)
        return self.__class__(time_delta.days, time_delta.seconds)

    def __neg__(self):
        time_delta = super().__neg__()
        return self.__class__(time_delta.days, time_delta.seconds)


TimeDelta.max = TimeDelta(
    datetime.timedelta.max.days, datetime.timedelta.max.seconds
)
TimeDelta.min = TimeDelta(
    datetime.timedelta.min.days, datetime.timedelta.min.seconds
)

ONE_SECOND = TimeDelta(seconds=1)
ONE_MINUTE = TimeDelta(minutes=1)
ONE_HOUR = TimeDelta(hours=1)
TWO_HOURS = TimeDelta(hours=2)
ONE_DAY = TimeDelta(days=1)
ONE_WEEK = TimeDelta(days=7)
ONE_YEAR = TimeDelta(days=365)


def parse_time_delta(string):
    try:
        hours, minutes, seconds = [int(x) for x in string.split(":")]
    except ValueError:
        hours, minutes, seconds = 0, 0, 0
    return TimeDelta(hours=hours, minutes=minutes, seconds=seconds)
