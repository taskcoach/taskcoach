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

from taskcoachlib.config import settings


def start():
    """The time the working day of Preferences > Features starts."""
    return datetime.time(settings.view.efforthourstart)


def end():
    """The time it ends: the day's last second for "End of day"."""
    hour = settings.view.efforthourend
    # 24 is how older versions said "end of day" (Preferences migrates
    # it only when saved)
    if settings.view.efforthourend_endofday or hour >= 24:
        return datetime.time(23, 59, 59)
    return datetime.time(hour)
