#!/usr/bin/env python3
"""Install the Flatpak's metainfo file with the version being built.

    python3 tools/flatpak_metainfo.py <output file>

Software centres and "flatpak list" take the version from the file's
latest release. It is written here at build time, from
taskcoachlib/meta/data.py, so there is none to update by hand
(docs/FLATPAK.md, Version). The Flatpak manifest runs this.
"""

import datetime
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(
    _ROOT, "build.in/flatpak/io.github.taskcoach.TaskCoach.metainfo.xml"
)

RELEASES = """
  <releases>
    <release version="{version}" date="{date}">
      <url type="details">{url}/releases/tag/v{version}</url>
    </release>
  </releases>
</component>"""


def with_release(metainfo, version, date, url):
    """The metainfo with this release as its only one."""
    before, end, after = metainfo.rpartition("\n</component>")
    if not end or "<releases" in metainfo:
        raise ValueError("expected a <component> without <releases>")
    return (
        before + RELEASES.format(version=version, date=date, url=url) + after
    )


def main(output):
    sys.path.insert(0, _ROOT)
    from taskcoachlib.meta import data

    date = datetime.date(
        int(data.release_year),
        data.months.index(data.release_month) + 1,
        int(data.release_day),
    )
    with open(SOURCE, encoding="utf-8") as source:
        metainfo = source.read()
    os.makedirs(os.path.dirname(output), exist_ok=True)
    with open(output, "w", encoding="utf-8") as target:
        target.write(with_release(metainfo, data.version_full, date, data.url))


if __name__ == "__main__":
    main(sys.argv[1])
