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

Names the settings and the task files hold
(docs/PEP8_MIGRATION.md, Finishing the Migration).
"""

import functools
import re

_WORD_START = re.compile(r"(?<=[a-z0-9])([A-Z])")
_WORD_AFTER_CAPITALS = re.compile(r"(?<=[A-Z])([A-Z][a-z])")


@functools.lru_cache(maxsize=None)
def snake_case(name):
    """The snake_case form of a stored mixedCase name: a column name, a
    sort key or a choice written by any release names a method by this
    form ("timeSpent": time_spent())."""
    name = _WORD_START.sub(r"_\1", name)
    return _WORD_AFTER_CAPITALS.sub(r"_\1", name).lower()
