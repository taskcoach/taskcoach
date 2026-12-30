"""Checks of single claims behind the incremental pass analysis (to do
45 in docs/MASTER_SCHEDULER_REFACTOR.md): (a) a leaf category's rename
with a member, (b) font and colour equality, (c) an owned note
and attachment ignore their owner's style, (d) default icons, (e) an
override changes the effective style at once, outside the pass.

Run from the repository root:

    PYTHONPATH=. xvfb-run -a .venv/bin/python \
        docs/scripts/scheduler_claims_probe.py
"""

import wx

# The modules below need the wx.App and the settings first
app = wx.App(False)
from taskcoachlib import config, persistence  # noqa: E402
from taskcoachlib.tools import wxhelper  # noqa: E402

s = config.Settings(load=False)
config.settings.use(s)
from taskcoachlib.domain import (  # noqa: E402
    task,
    attachment,
    category,
    note,
    date,
)

from taskcoachlib.gui import scheduler  # noqa: E402

tf = persistence.TaskFile()
sched = scheduler.MasterScheduler(tf)
ts = date.Now()
# (a) a leaf category with a member, renamed: does the scheduler push?
c = category.Category("Alpha")
c.set_foreground_color(wx.Colour(200, 0, 0))
tf.categories().extend([c])
t = task.Task("T")
tf.tasks().extend([t])
t.add_category(c)
sched._run_full(ts)
sched._marks = {}
print(
    "(a) T fg source before rename:",
    t.effective_fg_color_source(),
    "; C.members:",
    c.members(),
)
sched._last_tick = ts
c.set_subject("Beta")
print("(a) objects marked by the rename:", len(sched._marks))
# (b) font equality
f1 = wxhelper.font_from_native_info("0;Sans 10")
f2 = wxhelper.font_from_native_info("0;Sans 10")
print(
    "(b) fonts from one string equal:",
    f1 == f2,
    "colours equal:",
    wx.Colour(1, 2, 3) == wx.Colour(1, 2, 3),
)
# (c) owned note ignores owner style
t2 = task.Task("Owner")
n = note.Note(subject="owned")
t2.add_note(n)
a = attachment.FileAttachment("f.txt")
t2.add_attachment(a)
tf.tasks().extend([t2])
t2.set_foreground_color(wx.Colour(0, 0, 200))
sched._run_full(ts)
print(
    "(c) owner fg",
    t2.effective_fg_color(),
    t2.effective_fg_color_source(),
    "| owned note fg",
    n.effective_fg_color(),
    n.effective_fg_color_source(),
    "| attachment fg",
    a.effective_fg_color(),
    a.effective_fg_color_source(),
    a.effective_icon(),
)
# (d) category icon default and note icon default
print(
    "(d) category icon:",
    repr(c.effective_icon()),
    c.effective_icon_source(),
    "| note icon:",
    n.effective_icon(),
    n.effective_icon_source(),
)
# (e) override outside pass: effective at once, children stale
p = task.Task("P")
ch = task.Task("Ch", parent=p)
p.add_child(ch)
tf.tasks().extend([p])
sched._run_full(ts)
p.set_background_color(wx.Colour(9, 9, 9))
print(
    "(e) parent bg at once:",
    p.effective_bg_color(),
    p.effective_bg_color_source(),
    "| child bg before pass:",
    ch.effective_bg_color(),
)
