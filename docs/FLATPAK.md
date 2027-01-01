# Flatpak Packaging

This document covers the Flatpak build for Task Coach: the design decisions,
how to build locally, the CI workflow, distribution options, and the known
open items. It complements the high-level entry in [PACKAGING.md](PACKAGING.md).

Flatpak is offered **in addition to** the AppImage, not as a replacement. The
two solve different problems:

- **AppImage**: one self-contained file, no install, no prerequisites; you own
  the library-bundling fragility (see [APPIMAGE.md](APPIMAGE.md)).
- **Flatpak**: runs against a shared, versioned **runtime**, so the GTK / glib /
  PyGObject / gobject-introspection stack is one consistent set provided by the
  platform. The AppImage's ABI/bundling problems do not exist here, at the cost
  of needing `flatpak` installed and (on first install) fetching the runtime.

## Project files

| File | Purpose |
|------|---------|
| [`build.in/flatpak/io.github.taskcoach.TaskCoach.yaml`](../build.in/flatpak/io.github.taskcoach.TaskCoach.yaml) | Manifest |
| [`build.in/flatpak/io.github.taskcoach.TaskCoach.metainfo.xml`](../build.in/flatpak/io.github.taskcoach.TaskCoach.metainfo.xml) | AppStream metadata (required by Flathub) |
| [`build.in/flatpak/io.github.taskcoach.TaskCoach.desktop`](../build.in/flatpak/io.github.taskcoach.TaskCoach.desktop) | Desktop entry, named by app ID |
| [`build.in/flatpak/generate-pip-sources.sh`](../build.in/flatpak/generate-pip-sources.sh) | Generates the pinned pip sources the manifest includes (ABI-correct via the runtime): runtime deps + wxPython's build backends |
| [`build.in/flatpak/io.github.taskcoach.TaskCoach.mime.xml`](../build.in/flatpak/io.github.taskcoach.TaskCoach.mime.xml) | MIME definition so `.tsk` files open Task Coach |
| `build.in/flatpak/shared-modules/` | Git submodule: Flathub's maintained libappindicator (tray) chain |
| [`scripts/build-flatpak.sh`](../scripts/build-flatpak.sh) | Local build + bundle (generates sources, then builds offline) |
| [`.github/workflows/build-flatpak.yml`](../.github/workflows/build-flatpak.yml) | CI: generate sources, offline build, lint, release upload |

## Design decisions

### Runtime: GNOME, not freedesktop

The manifest uses `org.gnome.Platform` rather than `org.freedesktop.Platform`
because the GNOME runtime bundles **GTK3, PyGObject, and gobject-introspection**.
Task Coach needs all three: wxPython is the gtk3 build, and the system-tray
backend in `taskcoachlib/gui/appindicator.py` is written against PyGObject. With
the GNOME runtime everything in the process shares a single GTK/glib/GObject
type system, which is exactly the property the AppImage cannot guarantee.

Bump `runtime-version` as runtimes reach end of life; Flathub will flag an EOL
runtime.

### Permissions (finish-args)

Each grant in the manifest is there for a reason; keep the set minimal for
Flathub review:

| Grant | Why |
|-------|-----|
| `--socket=x11`, `--share=ipc`, `--device=dri`, `--env=GDK_BACKEND=x11` | Display and rendering. X11-only: wxPython's AUI docking is unusable on native Wayland ([WAYLAND_ISSUES.md](WAYLAND_ISSUES.md#aui-docking)), so Task Coach declares as an X11 app and runs via XWayland on Wayland sessions. Per Flathub, an app without native Wayland support uses `--socket=x11`; also granting `--socket=wayland` is a lint error (`finish-args-contains-both-x11-and-wayland`) and would not provide X11 on Wayland anyway. |
| `--filesystem=home` | Read/write `.tsk` files (plus attachments and HTML/CSV/iCal exports) at arbitrary paths. The file dialogs already open through the XDG portal (wxWidgets 3.3); dropping the grant is **postponed**, see [File access and the file-chooser portal](#file-access-and-the-file-chooser-portal). |
| `--talk-name=org.kde.StatusNotifierWatcher` | System-tray icon |
| `--talk-name=org.gnome.Mutter.IdleMonitor` | Optional idle detection on GNOME ([IDLE.md](IDLE.md)) |
| `--share=network` | The start-up version check ([PACKAGING.md](PACKAGING.md#version-check)), Task Coach's only network use: a bundle installed from the releases has no update channel, so this notice is how its users learn of a new version. **Ruled by designer 2026-10-06** (P110 in [MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#pre-existing-issues)). |

**Not granted: `--talk-name=org.freedesktop.secrets`.** Its only consumer,
the Thunderbird IMAP reader, was removed 2026-10-04: mail stays local
([EMAIL_ATTACHMENTS.md](EMAIL_ATTACHMENTS.md#decisions) 8).

There is intentionally **no** `org.freedesktop.Notifications` grant: reminders
and idle alerts are in-app `wx` popups, so the app never calls the host
notification service. If real desktop notifications are added later, route them
through the freedesktop **notification portal** (which needs no `talk-name`),
not a direct grant.

### File access and the file-chooser portal

> **Status: postponed.** The Flatpak build retains `--filesystem=home`. The
> portal migration described here is a future Flathub-cleanup TODO — a prototype
> was implemented and then **reverted**. The Flatpak now builds wxPython 4.3.1
> (wxWidgets 3.3), which provides the portal automatically; dropping the
> grant is deferred with Flathub (see the end of this section).

Task Coach asks for files in **three** places. Most go through
`__ask_user_for_file()` in `taskcoachlib/gui/iocontroller.py`, which calls
`wx.FileSelector` (a thin wrapper over `wxFileDialog`): open, merge, save-as,
save-selection, the CSV and template imports, and **all** exports
(`export_as_html` / `export_as_csv` / `export_as_icalendar` all call
`export()` -> `__ask_user_for_file`). The others are `attachment_selector()`
in `taskcoachlib/widgets/dialog.py`, also a `wx.FileSelector` (Add attachment,
an attachment editor's Browse), and the Backup Manager's own `wx.FileDialog`
in `taskcoachlib/gui/dialog/backupmanager.py`.

**Why the portal is needed.** On GTK, `wxFileDialog` in wxWidgets **3.2.x**
(what wxPython 4.2.x bundles, e.g. 4.2.5 with wxWidgets **3.2.9**) is built with
`gtk_file_chooser_dialog_new()` — the legacy **`GtkFileChooserDialog`**, which does
**not** route through the XDG file-chooser portal. With no filesystem grant it can
only browse the app's private `~/.var/app/<id>/` tree, so a `.tsk` (or an export
target) anywhere else is unreachable. Without the portal, that is the only reason
a broad `--filesystem` grant would be needed — to give wx's own dialog something
real to browse. `GTK_USE_PORTAL=1` does **not** help — that env var is honoured
only by `GtkFileChooserNative`, which wx 3.2.x never instantiates.

**This is a 20-year-old code path, not a portal decision.** The `wx.FileSelector`
pattern dates to the project's earliest recorded commit (a 2005 `cvs2svn`
migration; export-to-CSV was added 2006) — roughly **11 years before**
`xdg-desktop-portal` and `GtkFileChooserNative` existed (GTK 3.20, 2016). wx
simply predates the sandbox/portal layer and the call was carried forward.

**wxWidgets 3.3 fixes it upstream, and the Flatpak now bundles it.**
wxWidgets **3.3.0** instantiates `GtkFileChooserNative` (when GTK >= 3.20 and
`wxFD_PREVIEW` is not requested), which **auto-routes through the portal** in a
sandbox. Task Coach's dialogs request no preview, so on a 3.3-based build
`wx.FileSelector` would become a real portal picker with **zero app changes** and
the grant could be dropped. wxPython 4.3.0 (July 2026) was the first release
built on wxWidgets 3.3, and the Flatpak manifest builds 4.3.1 from its sdist.

**TODO (postponed): migrate file access to the portal.** The fix for a future
Flathub effort is to call the portal ourselves at the three places, as GTK
apps did directly years ago (e.g. Pinta, revolt). A helper (e.g.
`taskcoachlib/gui/filechooser.py`) wired into `iocontroller.__ask_user_for_file`,
`attachment_selector` and `backupmanager._on_restore` would:

- In a sandbox (detected via `os.path.exists('/.flatpak-info')`), invoke
  **`org.freedesktop.portal.FileChooser`** over D-Bus (via PyGObject / `Gio` —
  already a dependency for the tray, so no new runtime dep) and return the chosen
  path (a `/run/user/<uid>/doc/...` document-portal path).
- Otherwise (Windows, macOS, or Linux outside a sandbox), fall back to
  **`wx.FileSelector`** — wx's native dialogs are correct there.

That would let the manifest drop `--filesystem=home` (the portal grants access
per file the user picks) and clear the `finish-args-home-filesystem-access` lint,
without making any `.tsk` unopenable.

**Why it is postponed.** This shim was prototyped and then **reverted** (2026): it
changes the single file-dialog code path that *every* user goes through on
*every* OS — real regression risk — for a benefit that only matters inside the
Flatpak sandbox. With the Flathub release postponed, that risk isn't worth it.

**The free fix: wxWidgets 3.3.** On wxWidgets 3.3, `wx.FileSelector` routes
through the portal **on its own** (no app code), because 3.3 uses
`GtkFileChooserNative` (GTK >= 3.20, no `wxFD_PREVIEW`, which Task Coach's
dialogs never set). The Flatpak now builds wxPython 4.3.1 (wxWidgets 3.3), so
the open/save dialogs are the desktop's portal picker even though
`--filesystem=home` is still granted. Dropping the grant is **deferred**
while Flathub is postponed (D21 in
[REFINEMENT_REFACTOR.md](REFINEMENT_REFACTOR.md#low-priority-deferred), with
what it would change: the lock file, dropped files, attachments).

Sources: wxWidgets `src/gtk/filedlg.cpp` —
[v3.2.6 (dialog only)](https://github.com/wxWidgets/wxWidgets/blob/v3.2.6/src/gtk/filedlg.cpp)
vs [v3.3.0 (native chooser)](https://github.com/wxWidgets/wxWidgets/blob/v3.3.0/src/gtk/filedlg.cpp);
[GtkFileChooserNative](https://docs.gtk.org/gtk3/class.FileChooserNative.html);
[Portal support in GTK](https://docs.flatpak.org/en/latest/portals.html);
[FileChooser portal](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.FileChooser.html);
[wxPython tracking wxWidgets 3.3](https://discuss.wxpython.org/t/wxpython-master-branch-now-tracking-wxwidgets-3-3/40403).

### System tray (via Flathub shared-modules)

System-tray support comes from **Flathub's maintained
[`shared-modules`](https://github.com/flathub/shared-modules)**, referenced as a
git submodule at `build.in/flatpak/shared-modules`. The manifest pulls in one
file:

```
- shared-modules/libappindicator/libappindicator-gtk3-introspection-12.10.json
```

That single file bundles the whole `intltool` -> `dbus-glib` -> `libdbusmenu` ->
`libindicator` -> `libappindicator` chain, **with Flathub's patches** for the
exact build breakages a hand-rolled chain hits (e.g. libdbusmenu's
`HAVE_VALGRIND`/automake and `-Werror` issues). Flathub CI guarantees it builds
against current and oldstable Freedesktop/GNOME SDKs, so this is the robust,
maintained path rather than pinning fragile upstream tarballs ourselves.

The `-introspection-` variant ships the `AppIndicator3-0.1` typelib. The
PyGObject backend in `taskcoachlib/gui/appindicator.py` tries
`AyatanaAppIndicator3` first and then falls back to `AppIndicator3`, so it picks
this up with no app-code change (Flatpak puts `/app/lib/girepository-1.0` on the
GI path; PyGObject itself comes from the GNOME runtime).

CI checks out the submodule (`submodules: recursive`) and
`scripts/build-flatpak.sh` runs `git submodule update --init`. To update the
chain later, bump the submodule: `git -C build.in/flatpak/shared-modules pull`.

The desktop still needs an SNI host (e.g. the GNOME AppIndicator extension) for
the icon to actually appear; that is outside any package's control. Per the
[Flatpak docs](https://docs.flatpak.org/en/latest/desktop-integration.html) the
`--talk-name=org.kde.StatusNotifierWatcher` grant (present in `finish-args`) is
required, and libappindicator also provides an XEmbed fallback for shells
without SNI.

### wxPython: build from source, let it build its own wxWidgets

The first instinct is to install a prebuilt wheel, but **there is no usable
prebuilt wxPython for the runtime**. wxPython does not publish manylinux wheels
on PyPI (manylinux ships a GTK too old for wxWidgets), and the distro-specific
wheels at extras.wxpython.org are built against a given distro's libraries and
break under the GNOME runtime from ABI skew (the classic `libSDL2`/`libffi`
import failures). So PyPI serves only the sdist for Linux, and we compile.

The second instinct (used by some Flathub apps like KiCad) is `--use_syswx`:
build wxWidgets as a separate module and link it. That only works when the
system wxWidgets is the **exact** version wxPython's pre-generated bindings
expect; building wxPython 4.2.5 against wxWidgets 3.2.6 fails with errors like
`wxWARN_UNUSED was not declared`, and pinning the precise snapshot per wxPython
release is fragile.

So we do **not** use `--use_syswx`. The wxPython sdist ships the matching
wxWidgets source (it is ~56MB for this reason), and we let `build.py` compile
that bundled wxWidgets and then Phoenix against it. The versions are guaranteed
to match. Offline, pip cannot fetch wxPython's PEP 518 build backends
(setuptools/cython/sip/requests), so they are pinned in
`python3-build-deps.json` (installed before wxPython) and the module
builds with `--no-build-isolation`.

The cost is a long build (wxWidgets + wxPython compile, about 40 minutes). To
avoid repeating it, CI caches the `.flatpak-builder` state-dir with
`actions/cache/restore` before the build and `actions/cache/save` after it,
the save running after a failed build too (`if: !cancelled()`). Both the
builder action's own caching and plain `actions/cache` save only **on
success** (`post-if: success()` in its `action.yml`), so a build that failed
after wxPython lost it and the next run compiled it again. The key is per run
attempt (so a fresh cache is always saved) with a `flatpak-builder-x86_64-`
prefix restore-key (so the latest prior cache is restored). Build directories
(`.flatpak-builder/build`) are left out: flatpak-builder never reuses them.
The builder action's own `cache` / `restore-cache` are disabled to avoid
double-managing the same directory.

Any change in `python3-build-deps.json` (a new `certifi` or `requests`, which
the generator resolves to PyPI's latest) changes every later module's cache
key, so wxPython is compiled again.

A small **`glu`** module is built first because the GNOME SDK ships `libGL` but
not the legacy `GLU` (`glu.h`) that wxWidgets' OpenGL (glcanvas) support needs.
Checksums in the manifest are real (verified against the GLU and PyPI artifacts).

### `--ignore-installed` for the Python deps

The generated runtime-deps module (`python3-sources.json`) installs with
`pip3 ... --ignore-installed` (injected by `generate-pip-sources.sh`). The build
runs against `org.gnome.Sdk`, which ships some Python modules. Without
`--ignore-installed`, pip treats them as already satisfied (from the SDK) and
skips installing them into `/app`, so they are **missing at runtime** against
`org.gnome.Platform` (which does not include them). This showed as
`ModuleNotFoundError: No module named 'lxml'` on first launch, when Task Coach
still used lxml, even though the build succeeded.

`--ignore-installed` also reinstalls a package's dependencies, so no generated
package may require wxPython. squaremap does (`install_requires=['six',
'wxPython']`), so it is its own manifest module, `python3-squaremap`, pinned
by `sha256` and installed with `--no-deps` (as the Arch package does). From
the generator, its module carried PyPI's latest wxPython sdist and built it
over the pinned one: every full build compiled wxPython twice, and from
wxPython 4.3.2 on, which requires `numpy`, it failed offline on numpy's sdist
(`Cannot import 'mesonpy'`). squaremap never imports `six`.

The optional idle-time detection asks GNOME's idle monitor through the
runtime's PyGObject (Gio), with the `org.gnome.Mutter.IdleMonitor` talk-name
grant in `finish-args`; `dbus-python` was built here until 2026-10-06.

### One offline build, the way Flathub builds

There is a **single** manifest and it builds **offline**: no `--share=network`
in any module, exactly as Flathub requires. Every Python dependency is a pinned
source. `generate-pip-sources.sh` produces the two generated sub-manifests the
manifest includes -- `python3-sources.json` (runtime deps) and
`python3-build-deps.json` (wxPython's build backends) -- using
`flatpak-pip-generator` with `--runtime` so wheels pin the runtime's exact ABI.
Both JSON files are git-ignored: CI and `scripts/build-flatpak.sh` regenerate
them before each build. (Declared sources are still *downloaded* in the
source-prep phase; what is forbidden, and absent here, is network during the
build/compile phase.)

For the Flathub repo, generate the two JSON files and **commit** them (Flathub
does not generate at build time), and swap the app source as in step 1 below.

### Version

Software centres and `flatpak list` take an app's version from the
latest `<release>` of its metainfo. `tools/flatpak_metainfo.py` writes
it while the `taskcoach` module is built, with the version and date of
`taskcoachlib/meta/data.py` and a link to the release page: written by
hand, it stayed at 2.0.2.18 from June to December 2026.

## Building locally

```bash
# 1. Runtime + SDK.
flatpak remote-add --user --if-not-exists flathub \
    https://flathub.org/repo/flathub.flatpakrepo
flatpak install --user -y flathub org.gnome.Platform//50 org.gnome.Sdk//50

# 2. Generate the pinned pip sources the manifest includes (needs the SDK above
#    for --runtime ABI detection). This is the only step that uses the network.
build.in/flatpak/generate-pip-sources.sh

# 3. Build, install, run -- the build itself is offline.
flatpak-builder --user --install --force-clean \
    build/flatpak build.in/flatpak/io.github.taskcoach.TaskCoach.yaml
flatpak run io.github.taskcoach.TaskCoach
```

`scripts/build-flatpak.sh` wraps all of this (including step 2) and also exports
a single-file `.flatpak` bundle.

## CI

`.github/workflows/build-flatpak.yml` runs inside the
`flathub-infra/flatpak-github-actions:gnome-50` container (flatpak +
flatpak-builder + flatpak-builder-lint + SDK preinstalled). It generates the
pinned pip sources, builds the offline manifest with the official
`flatpak/flatpak-github-actions/flatpak-builder` action, runs
`flatpak-builder-lint` (manifest / appstream / repo), uploads the `.flatpak`
bundle plus the generated sources as artifacts, tests the bundle in a second
job, and attaches it to the GitHub Release on a release tag (`vX.Y.Z.P`). The build cache is restored and
saved around the build, so the slow wxPython compile is reused across commits
(see the wxPython section).

The test, `scripts/test-flatpak.sh`, installs the bundle on a clean Debian,
checks that it has the name of the install instructions
(`TaskCoach-<version>-x86_64.flatpak`) and shows its own version, starts it,
opens every editor and removes it. A bundle that fails is not released. It
does not run in the build's container, which has no `flatpak-portal` service:
the GNOME runtime loads icons through it, and without it Task Coach stops at
its first window. The `flatpak` package brings the service on every
distribution. By hand:

```bash
podman run --rm --privileged -v "$PWD:/source:ro" docker.io/library/debian:trixie \
    /source/scripts/test-flatpak.sh /source/TaskCoach-<version>-x86_64.flatpak
```

## Distribution

### Direct bundle (from a GitHub release)

The `.flatpak` bundle can be installed directly, no Flathub needed:

```bash
flatpak install ./TaskCoach-X.Y.Z.W-x86_64.flatpak
flatpak run io.github.taskcoach.TaskCoach
```

Caveats: the user needs `flatpak` installed; the bundle contains the app but
not the runtime, so the first install fetches `org.gnome.Platform` from Flathub
(the bundle records this via `--runtime-repo`), about 2 GB on disk that stay
until `flatpak uninstall --unused`; and a directly-installed bundle
does not auto-update (re-download to update).

### Flathub (managed, auto-updating)

Flathub builds, signs, and auto-updates the app for users. Publishing is a PR to
the [`flathub/flathub`](https://github.com/flathub/flathub) repo against the
`new-pr` branch; after merge, Flathub's buildbot builds and publishes and pushes
updates to the per-app repo. The concrete prerequisites are in
[Before submitting to Flathub](#before-submitting-to-flathub) below.

### Self-hosted remote

Because Flatpak is decentralized, you can instead host your own OSTree repo
(static, or via `flat-manager`) and have users `flatpak remote-add` it. This
keeps auto-updates without Flathub.

## Before submitting to Flathub

Submission is a pull request to
[`flathub/flathub`](https://github.com/flathub/flathub) against the **`new-pr`**
branch (PR title `Add io.github.taskcoach.TaskCoach`); a bot builds it and
volunteer reviewers check the build, permissions, metadata, and licensing. See
the Flathub
[submission](https://docs.flathub.org/docs/for-app-authors/submission) and
[requirements](https://docs.flathub.org/docs/for-app-authors/requirements) docs.

> **Flathub release postponed (2026)** — two independent reasons:
>
> 1. **Flathub rejected the submission.** Flathub has been blanket-rejecting
>    submissions it deems "AI slop," and rejected this one (prior review notes:
>    <https://github.com/flathub/flathub/pull/8938>). So adapting the code to
>    Flathub's required changes is **no longer relevant**.
> 2. **We didn't want Flathub's main ask anyway.** Dropping `--filesystem=home`
>    for the portal changes the file-dialog code path for every user on every OS
>    (too risky), and wxWidgets 3.3, now bundled through wxPython 4.3.1, delivers
>    the portal for free (see
>    [File access](#file-access-and-the-file-chooser-portal)).
>
> Users can install the `.flatpak` **directly from this project's GitHub
> releases** — Flathub is not required. The prerequisites below are retained only
> for if/when Flathub is revisited.

### Already satisfied

- **App ID** `io.github.taskcoach.TaskCoach`: valid `io.github.` code-hosting
  prefix with 4 components; matches the metainfo `<id>` and the desktop filename.
- **Offline, pinned build (no network).** The single manifest builds offline:
  no `--share=network` in any module. Runtime deps and wxPython's build backends
  are pinned (`generate-pip-sources.sh`), wxPython builds `--no-build-isolation`,
  and every other source carries a real `sha256`. CI builds it this way and runs
  `flatpak-builder-lint`.
- **Icon**: scalable SVG plus a real 256 PNG, installed under the app-id
  namespace in a proper `hicolor` theme dir.
- **Desktop file**: present, named by app ID, `StartupWMClass` matches wx's
  class; the `application/x-taskcoach` MIME type it declares is registered
  (`.mime.xml` + metainfo `<provides>`), so `.tsk` files open the app.
- **Metainfo**: id, license, developer, `content_rating`, `url`s, current 2.x
  screenshots, and a `<releases>` entry for the version built
  ([Version](#version)).
- **Permissions**: no notification grant; tray and idle talk-names, and the
  network for the start-up version check (no secrets: mail stays local,
  [EMAIL_ATTACHMENTS.md](EMAIL_ATTACHMENTS.md#decisions) 8). File access
  uses **`--filesystem=home`** (the portal migration that would drop it is a
  postponed TODO — see [File access](#file-access-and-the-file-chooser-portal)).
  Display is **X11-only** (`--socket=x11`, no wayland socket) so the
  `finish-args-contains-both-x11-and-wayland` lint error does not apply; see the
  finish-args table above.
- **shared-modules**: pinned as a git submodule, as Flathub expects for deps.

### Required before submission

1. **Pin the app source.** In the Flathub repo's manifest, replace the
   `taskcoach` module's `type: dir` (local tree, used by our own CI) with a
   pinned `type: git` (tag plus commit) or `type: archive` (release tarball plus
   `sha256`) from `github.com/taskcoach/taskcoach`. Also commit the two generated
   `python3-*.json` files there (Flathub does not generate at build time).
2. **Remaining lint is understood.** CI runs the `manifest`, `appstream`, and
   `repo` checks (the same ones Flathub runs). After the X11-only change one open
   item is `finish-args-home-filesystem-access` (the intentional
   `--filesystem=home` grant: not an auto-reject; it triggers reviewer
   discussion, and dropping it is postponed, see
   [File access](#file-access-and-the-file-chooser-portal)). Reproduce locally
   with:
   ```bash
   flatpak install -y flathub org.flatpak.Builder
   flatpak run --command=flatpak-builder-lint org.flatpak.Builder \
       manifest build.in/flatpak/io.github.taskcoach.TaskCoach.yaml
   flatpak run --command=flatpak-builder-lint org.flatpak.Builder \
       repo build/flatpak/repo   # made by scripts/build-flatpak.sh
   ```
3. **Verify ID ownership.** Ownership of `io.github.taskcoach.*` is proven by
   signing into Flathub with the GitHub account that controls
   `github.com/taskcoach`. That account needs **2FA** enabled (required to accept
   write access to the per-app repo after merge).

### Troubleshooting notes

- **wxPython** is the slow module (wxWidgets + Phoenix compile, tens of minutes).
  A cold CI cache pays that once; later runs reuse the cached stage. If it fails
  fetching build backends, confirm `python3-build-deps.json` was
  generated and is included before the wxPython module.
- **System tray**: if the app reports a missing `AppIndicator3` typelib at
  runtime, confirm the submodule was checked out and the `-introspection-`
  variant is referenced. If the tray shows a generic icon, confirm the icons
  landed under `/app/share/icons/hicolor/<size>/apps/` (a valid theme dir), not
  `/app/share/icons/<size>/`.

Sources: [Flathub submission](https://docs.flathub.org/docs/for-app-authors/submission),
[Flathub requirements](https://docs.flathub.org/docs/for-app-authors/requirements),
[flatpak-builder-lint](https://github.com/flathub-infra/flatpak-builder-lint).
