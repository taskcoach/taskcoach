# Packaging Guide for Task Coach

This document describes the packaging setup for Task Coach on Linux (Debian, Ubuntu, Linux Mint, Arch Linux, Manjaro, Fedora, AppImage, Flatpak), Windows, and macOS.

## Table of Contents

**Quick Reference**
- [Minimum Version Requirements](#minimum-version-requirements)
- [Install Overview by Build Target](#install-overview-by-build-target)
- [Build Scripts and Workflows](#build-scripts-and-workflows)
  - [One Package per Release](#one-package-per-release)
  - [Linux Menu Entries](#linux-menu-entries)
  - [Workflow Triggers](#workflow-triggers)

**Packaging by Platform**
- [Debian/Ubuntu Packaging](#debianubuntu-packaging)
- [Arch Linux / Manjaro Packaging](#arch-linux--manjaro-packaging)
- [Fedora Packaging](#fedora-packaging)
- [AppImage Packaging](#appimage-packaging)
- [Flatpak Packaging](#flatpak-packaging)
- [Windows Packaging](#windows-packaging)
- [macOS Packaging](#macos-packaging)

**Appendix**
- [Dependency Installation Strategy](#dependency-installation-strategy)
- [Creating a Release](#creating-a-release)
- [Release Notes](#release-notes)
- [Version Check](#version-check)
- [Checking a Package Locally](#checking-a-package-locally)
- [Release Versions and Support Dates](#release-versions-and-support-dates)

## Minimum Version Requirements

| Package | Min Version | Why Required | Distros with Old Versions |
|---------|-------------|--------------|---------------------------|
| Python | >=3.10 | The oldest supported distribution's, Ubuntu 22.04 (the code itself needs 3.9) | n/a |
| wxPython | >=4.0.7 | The oldest supported distribution's, Ubuntu 22.04 | n/a |
| wxPython | >=4.3.0 | Native dark mode on Windows (optional, see [WINDOWS.md](WINDOWS.md#dark-mode)) | Windows builds pin 4.3.1 |

**Note**: the tree views run on Task Coach's own copy of wxPython's tree widget (`taskcoachlib/patches/`) on every wxPython version, so the installed wxPython's (4.0.7 to 4.3.1 across the builds) does not matter for them ([BUNDLED_TREE_WIDGET.md](BUNDLED_TREE_WIDGET.md)).

## Install Overview by Build Target

This table shows how the **built packages** get each dependency.

| Package | debian12 | ubuntu22 | debian13 | ubuntu24 | ubuntu2604 | ubuntu2610 | arch | fedora | appimage | ~~flatpak~~ | windows | macos |
|---------|:--------:|:--------:|:--------:|:--------:|:--------:|:--------:|:----:|:------:|:--------:|:-------:|:-------:|:-----:|
| wxpython | distro | distro | distro | distro | distro | distro | distro | distro | bundled | bundled | pip | pip |
| squaremap | optional | optional | optional | optional | optional | optional | **pip** | **pip** | bundled | bundled | pip | pip |
| chardet | distro | distro | distro | distro | distro | distro | distro | distro | bundled | bundled | pip | pip |
| python-dateutil | distro | distro | distro | distro | distro | distro | distro | distro | bundled | bundled | pip | pip |
| pyenchant | distro | distro | distro | distro | distro | distro | distro | distro | bundled | bundled | pip | pip |
| hunspell-en-us | optional | optional | optional | optional | optional | optional | optional | optional | optional | optional | n/a | n/a |
| ayatana-appindicator | distro | distro | distro | distro | distro | distro | distro | distro | n/a | bundled | n/a | n/a |
| hypertreelist, customtreectrl | **patch** | **patch** | **patch** | **patch** | **patch** | **patch** | **patch** | **patch** | **patch** | **patch** | **patch** | **patch** |
| pywin32 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | pip | n/a |
| python3-pywayland | n/a | n/a | optional | n/a | n/a | n/a | optional | optional | n/a | n/a | n/a | n/a |

**Key:**
- `distro` = Installed from distribution repos (required dependency)
- `optional` = Optional feature support, exactly like the spell-check dictionaries: `Recommends:` on deb/rpm, `optdepends` on Arch. Never a hard dependency, never bundled, never pip-installed. Pulled in where the distro packages it, silently skipped (install still succeeds) where it does not.
- `pip` = Bundled via pip in package build (version too old or not in repos)
- `patch` = Task Coach's copy of wxPython's tree widget in `taskcoachlib/patches/` ([BUNDLED_TREE_WIDGET.md](BUNDLED_TREE_WIDGET.md))
- `bundled` = Bundled in package (thirdparty/ for .deb/.rpm, inside the AppImage, or built into the Flatpak). For Flatpak this means pip-installed or built as a manifest module at build time; the base Python, GTK and PyGObject come from the GNOME runtime, not from these rows.
- ~~`flatpak`~~ (struck through) = **Flathub release postponed** (2026); each release has the `.flatpak` for a direct install, see [Flatpak Packaging](#flatpak-packaging).
- `AUR` = Arch User Repository (rolling release)
- `n/a` = Not applicable for this platform

**Note: `python3-pywayland` is an optional binding** (guarded
import, degrades silently) for the tray's hide and restore on KDE
Plasma Wayland ([DEPENDENCIES.md](DEPENDENCIES.md#pywayland-to-do-88)).
The "Idle time notice" needs no binding: on Wayland it calls
`libwayland-client`, which GTK requires, since 2026-10-25
([IDLE.md](IDLE.md#libraries)). The notice's GNOME reading and the
start-up report's tray check use PyGObject's Gio; `python3-dbus` is no
longer used (2026-10-06,
[DEPENDENCIES.md](DEPENDENCIES.md#dbus-python-to-do-92)). Only
**core** `python3-pywayland` is needed: distro packages ship just the
core `wayland` protocol, so the KDE protocol's binding is vendored
in-tree (`taskcoachlib/thirdparty/plasma_window_management`). It
is **never** a hard dependency and never committed as a blanket line
in the shared `debian/control`. Fedora `.spec` and Arch `PKGBUILD`
are per-distro files and declare it directly. For the six
Debian/Ubuntu targets it is injected into `Recommends:` **per
codename by the `build-deb.yml` CI step** (a `case "$CODENAME"`),
on `trixie` and on any codename whose KWin
is 6.8 or later: an earlier KWin does not offer the protocol to Task
Coach ([DEPENDENCIES.md](DEPENDENCIES.md#pywayland-to-do-88)), so
Resolute and Stonking omit it. It is deliberately omitted on
Bookworm/Jammy/Noble (hence `n/a`): they ship Plasma 5 / GNOME. `n/a` for AppImage/Windows/macOS: the AppImage
bundles its own Python; Windows/macOS use the native `win32`/`iokit`
backends.

## Build Scripts and Workflows

| Target | ID | Python | wxPython | Setup Script | GitHub Workflow | Notes |
|--------|:--:|:------:|:--------:|--------------|-----------------|-------|
| [Debian 12 Bookworm](#debianubuntu-packaging) | debian12 | 3.11 | 4.2.0 | `setup_debian12_bookworm.sh` | `build-deb.yml` | Distro deps sufficient |
| [Debian 13 Trixie](#debianubuntu-packaging) | debian13 | 3.13 | 4.2.3 | `setup_debian13_trixie.sh` | `build-deb.yml` | Distro deps sufficient |
| [Ubuntu 22.04 Jammy](#debianubuntu-packaging) | ubuntu22 | 3.10 | 4.0.7 | `setup_ubuntu2204_jammy.sh` | `build-deb.yml` | Distro deps sufficient |
| [Ubuntu 24.04 Noble](#debianubuntu-packaging) | ubuntu24 | 3.12 | 4.2.1 | `setup_ubuntu2404_noble.sh` | `build-deb.yml` | Distro deps sufficient |
| [Ubuntu 26.04 Resolute Raccoon](#debianubuntu-packaging) | ubuntu2604 | 3.14 | 4.2.4 | `setup.sh` | `build-deb.yml` | Distro deps sufficient |
| [Ubuntu 26.10 Stonking Stingray](#debianubuntu-packaging) | ubuntu2610 | 3.14 | 4.2.5 | `setup.sh` | `build-deb.yml` | Distro deps sufficient |
| [Arch Linux](#arch-linux--manjaro-packaging) | arch | latest | latest | `setup_arch.sh` | `build-arch.yml` | pip: squaremap |
| [Manjaro](#arch-linux--manjaro-packaging) | arch | latest | latest | `setup_arch.sh` | `build-arch.yml` | pip: squaremap |
| [Fedora 44](#fedora-packaging) | fedora44 | 3.14 | 4.2.4 | `setup_fedora.sh` | `build-rpm.yml` | pip: squaremap |
| [Fedora 45](#fedora-packaging) | fedora45 | 3.15 | 4.2.5 | `setup_fedora.sh` | `build-rpm.yml` | pip: squaremap |
| [**AppImage**](#appimage-packaging) | appimage | **3.13** | **4.2.5** | n/a | `build-appimage.yml` | Bundles Python + all deps |
| [~~**Flatpak**~~](#flatpak-packaging) | flatpak | runtime | **4.3.1 (source)** | `scripts/build-flatpak.sh` | `build-flatpak.yml` | **Flathub release postponed**; GNOME runtime; wxPython from sdist (builds its own bundled wxWidgets) |
| [**Windows**](#windows-packaging) | windows | **3.13** | **4.3.1** | n/a | `build-windows.yml` | Python embed + Inno Setup |
| [**macOS**](#macos-packaging) | macos | **3.13** | **4.3.1** | n/a | `build-macos.yml` | py2app + DMG (Intel & ARM64) |

**Bundled Python:** the AppImage, Windows and macOS builds carry their own Python, 3.13 since 2026-10-06; the other packages use the system's, 3.10 (Ubuntu 22.04) and up, which the code keeps working on (`python_requires >= 3.10`).

### Systems Below Python 3.13

The packages that run on a system Python older than 3.13, and when
those systems leave support (looked up 2026-10-06 on the Ubuntu and
Debian release pages). The code keeps working on the oldest; the CI's
static checks run on 3.10 for that.

| System | Python | Standard support ends | Then |
|---|---|---|---|
| Ubuntu 22.04 | 3.10 | May 2027 | Ubuntu Pro (ESM) to May 2032 |
| Debian 12 | 3.11 | ended 2026-06-10 | Debian LTS to 2028-06-30 |
| Ubuntu 24.04 | 3.12 | May 2029 | Ubuntu Pro (ESM) to May 2034 |

### One Package per Release

**Ruled by designer 2026-11-08:** each operating system release gets
its own build and file name, even when its contents match another's,
so retiring a release removes only its own entry. A release keeps its
package while it has long-term or extended support (Debian LTS, Ubuntu
ESM), not only until its standard end.

### Linux Menu Entries

The `.desktop` file is in four places, to change together:
`build.in/linux_common/taskcoach.desktop` (Debian, Fedora, Arch),
`build.in/flatpak/io.github.taskcoach.TaskCoach.desktop`,
`build-appimage.yml` and `scripts/build-appimage.sh`.

`Keywords` holds the words people search a desktop or a software centre
for that the name lacks, shown nowhere: "timer", "time tracker" and
"time tracking" since 2.0.4.1. Searches match the start of a word, so
"tracking" does not answer "tracker". `GenericName` is the kind of
program, "Task Manager"
([specification](https://specifications.freedesktop.org/desktop-entry/latest/recognized-keys.html)).

### Workflow Triggers

Every build workflow above uses the same triggers. Keep them identical
when adding a target or editing one.

| Trigger | Refs | Purpose |
|---------|------|---------|
| `pull_request` | targeting `master` | Every PR, every push to it, and leaving draft |
| `push` | `master` | Merge to the default branch, and any direct push |
| `push` (tags) | `v[0-9]+.[0-9]+.[0-9]+.[0-9]+` | Release; the only refs that attach artifacts to a GitHub Release |
| `workflow_dispatch` | any ref | Manual run |

Nothing triggers on branch-name patterns. Work in progress is verified
by its pull request, so a build never depends on how a branch happens to
be named, and pushing a branch with no PR costs nothing. `master` is the
only long-lived branch; there is no `main`. A pushed branch's pull
request is opened from
`https://github.com/taskcoach/taskcoach/pull/new/<branch>`; the
designer opens and merges them.

A run's job logs need a GitHub sign-in, but its annotations do not:
`api.github.com/repos/taskcoach/taskcoach/check-runs/<job id>/annotations`,
the job ids from `actions/runs?head_sha=<full sha>` and
`actions/runs/<run id>/jobs` (with each step's timing).
`tools/check_editors.py` reports each problem it finds as an
annotation, so a build's editor failures can be read that way. A
signed-in "View raw logs" link is valid for about 10 minutes.

The `pull_request` types are `opened`, `synchronize`, `reopened`,
`ready_for_review`. The first three are the GitHub default; the fourth is
added so that marking a draft ready rebuilds instead of relying on runs
from while it was a draft.

The tag pattern matches the four-part version scheme in
[`meta/data.py`](../taskcoachlib/meta/data.py) and nothing else. In this
filter syntax `+` means "one or more of the preceding character class",
so the pattern accepts `v2.0.2.21` and rejects unrelated tags that merely
start with `v` (the repository carries one, `v1.5.0-starofrainnight`).
A plain `v*` would match those and fire a full release build. **Release
candidate and three-part tags do not build.** Widen the pattern first if
that scheme ever changes.

Two consequences worth knowing: a release must start from a *pushed tag*,
since creating a Release in the web UI from a tag that already exists
raises no `push` event; and deleting a branch or tag builds nothing,
because deletions raise `delete`, not `push`.

All seven also share a `concurrency` group that cancels superseded runs
on a branch or PR but never on a tag.

`release-notes.yml` runs on the release tags only, to write the
release page's text ([Release Notes](#release-notes)).

`build-flatpak.yml` additionally runs on a weekly `schedule`. That adds
no build ref of its own: it exists solely because GitHub evicts the
Flatpak cache after 7 days of disuse and a cold cache recompiles
wxWidgets from source, which takes hours. See
[FLATPAK.md](FLATPAK.md#wxpython-build-from-source-let-it-build-its-own-wxwidgets).

### Estimated Desktop User Base

| Distribution | Est. Desktop Users | % of Linux Desktop | Priority |
|--------------|-------------------:|-------------------:|:--------:|
| **Ubuntu** (all flavors) | 13-17 million | ~34% | High |
| **Debian** | 6-8 million | ~16% | High |
| **Linux Mint** | 4-6 million | ~10-12% | High |
| **Arch Linux** | 1.5-2.5 million | ~4-5% | Medium |
| **Manjaro** | 1-1.5 million | ~2-3% | Medium |
| **Fedora** | 0.8-1.2 million | ~2-3% | Medium |

*Sources: [StatCounter](https://gs.statcounter.com/os-market-share/desktop/worldwide/), [Steam Survey](https://store.steampowered.com/hwsurvey?platform=linux)*

---

## Debian/Ubuntu Packaging

- **Debian:** [New Maintainers' Guide](https://www.debian.org/doc/manuals/maint-guide/) | [Policy Manual](https://www.debian.org/doc/debian-policy/) | [Python Policy](https://www.debian.org/doc/packaging-manuals/python-policy/) | [Releases](https://en.wikipedia.org/wiki/Debian_version_history#Release_table)
- **Ubuntu:** [Packaging Guide](https://canonical-ubuntu-packaging-guide.readthedocs-hosted.com/) | [Releases](https://en.wikipedia.org/wiki/Ubuntu_version_history#Releases)
- **Project files:** [DEBIAN_BOOKWORM_SETUP.md](DEBIAN_BOOKWORM_SETUP.md) | [`debian/control`](../debian/control) | [`build-deb.yml`](../.github/workflows/build-deb.yml)

**Note:** The `debian/` directory is for local builds only, not official Debian archive submission.

### Directory Structure

```
debian/
├── changelog          # Version history (UNRELEASED)
├── control            # Package metadata
├── copyright          # DEP-5 license info
├── gbp.conf           # git-buildpackage configuration
├── patches/
│   └── series         # Empty (see wxPython note below)
├── README.source      # Explains this is for local builds
├── rules              # Build instructions
├── source/
│   └── format         # 3.0 (quilt)
└── taskcoach.install  # Installation notes
```

**Note:** The `.gitattributes` file excludes `debian/` from `git archive` and GitHub release tarballs.

### Building Locally

### Quick Binary Build

```bash
# Install build dependencies
sudo apt install build-essential debhelper dh-python \
    python3-all python3-setuptools devscripts

# Build binary package (no orig tarball needed)
dpkg-buildpackage -us -uc -b

# Package will be in parent directory
ls ../*.deb
```

### With Lintian Checks

```bash
dpkg-buildpackage -us -uc -b
lintian --info --display-info ../*.changes
```

### Building Source Package

Source packages (for PPA uploads) require an orig tarball:

```bash
# Get version from changelog
VERSION=$(dpkg-parsechangelog -S Version | cut -d- -f1)

# Create orig tarball (excludes debian/ and .git/)
tar --exclude='debian' --exclude='.git' \
    -czf ../taskcoach_${VERSION}.orig.tar.gz .

# Build source package
dpkg-buildpackage -us -uc -S

# Files created in parent directory:
# - taskcoach_X.Y.Z.orig.tar.gz (upstream source)
# - taskcoach_X.Y.Z-N.debian.tar.xz (debian/ directory)
# - taskcoach_X.Y.Z-N.dsc (source description)
```

### Bundled Tree Widget

**Project files:** [BUNDLED_TREE_WIDGET.md](BUNDLED_TREE_WIDGET.md)

Task Coach carries its own copy of wxPython's tree widget,
`hypertreelist.py` and the `customtreectrl.py` it is built on
(`taskcoachlib/patches/`), loaded in place of the installed ones on
every wxPython version; packages cannot modify the system
`python3-wxgtk4.0`. An import hook in
`taskcoachlib/workarounds/monkeypatches.py` loads both; they ship
inside `taskcoachlib`, so every package type has them.

### Dependencies

See `debian/control` (linked above) for runtime, build, and optional dependencies.

### Ubuntu PPA Publishing

**References:** [Launchpad PPA Documentation](https://help.launchpad.net/Packaging/PPA)

The same `debian/` packaging works for Ubuntu PPAs with minor changes.

### Version Naming

Ubuntu packages use a suffix to distinguish from Debian:

```
# Debian (hypothetical official)
taskcoach (1.6.1-1) unstable; urgency=medium

# Ubuntu PPA
taskcoach (1.6.1-1~ppa1) noble; urgency=medium
```

### Publishing to a PPA

1. **Create a Launchpad account** at https://launchpad.net

2. **Set up PPA**:
   ```bash
   # Create PPA via Launchpad web interface
   # https://launchpad.net/~YOUR_USERNAME/+activate-ppa
   ```

3. **Update changelog** for Ubuntu:
   ```bash
   # Change UNRELEASED to Ubuntu codename
   dch -D noble -v "1.6.1-1~ppa1" "PPA release for Ubuntu Noble"
   ```

4. **Create orig tarball** (required for quilt format):
   ```bash
   # Get version from changelog
   VERSION=$(dpkg-parsechangelog -S Version | cut -d- -f1)

   # Create tarball excluding debian/ directory
   tar --exclude='debian' --exclude='.git' \
       -czf ../taskcoach_${VERSION}.orig.tar.gz .
   ```

5. **Build source package**:
   ```bash
   dpkg-buildpackage -us -uc -S
   ```

6. **Sign and upload**:
   ```bash
   debsign ../*.changes
   dput ppa:YOUR_USERNAME/YOUR_PPA ../*_source.changes
   ```

### Supported Ubuntu Releases

| Codename | Version | wxPython | Status |
|----------|---------|----------|--------|
| Jammy | 22.04 LTS | 4.0.7 (wxWidgets 3.0.5) | Bundled tree widget |
| Noble | 24.04 LTS | 4.2.1 | Bundled tree widget |
| Resolute | 26.04 LTS | 4.2.4 | Bundled tree widget |
| Stonking | 26.10 | 4.2.5 (wxWidgets 3.2.11) | Bundled tree widget |

---

## Arch Linux / Manjaro Packaging

- **Arch:** [Creating packages](https://wiki.archlinux.org/title/Creating_packages) | [PKGBUILD](https://wiki.archlinux.org/title/PKGBUILD) | [Python guidelines](https://wiki.archlinux.org/title/Python_package_guidelines) | [makepkg](https://wiki.archlinux.org/title/Makepkg) | [AUR](https://wiki.archlinux.org/title/Arch_User_Repository)
- **Manjaro:** [Package Management](https://wiki.manjaro.org/index.php/Pacman_Overview)
- **Project files:** [`PKGBUILD`](../build.in/arch/PKGBUILD) | [`build-arch.yml`](../.github/workflows/build-arch.yml)

Task Coach includes native packaging support for Arch Linux and Manjaro using the standard PKGBUILD system.

### Directory Structure

```
build.in/arch/
└── PKGBUILD           # Arch package build script
```

### One Package for Every Python

Arch's packages put Python modules in `site-packages`, whose path holds
Python's version, and Arch rebuilds them all when that version changes.
Nobody rebuilds a package downloaded from a release page: in
`site-packages` it stops working when the system's Python is upgraded,
and never works on a system with another one (Manjaro can be behind
Arch). So the program is in a folder of its own, `/usr/lib/taskcoach`,
and `/usr/bin/taskcoach.py` links to the launcher there; Python looks
for modules beside the launcher first. It works with any Python the
program supports.

There is no `.install` file: pacman's own hooks update the menu and
icon caches, and it lists the optional dependencies itself.

`scripts/test-arch-package.sh` installs a package on a clean system,
starts it, opens every editor and removes it. The build workflow runs
it on Arch and on Manjaro:

```bash
podman run --rm -v "$PWD:/source:ro" docker.io/manjarolinux/base \
    /source/scripts/test-arch-package.sh /source/build-area/<package>
```

### Building Locally

#### Quick Build

```bash
# Install build dependencies
sudo pacman -S base-devel python python-setuptools

# Build package using the build script
./scripts/build-arch.sh

# Package will be in build-area/
ls build-area/*.pkg.tar.zst
```

#### Build and Install

```bash
./scripts/build-arch.sh --install
```

#### Manual Build with makepkg

`PKGBUILD` names an old release and downloads it; `build-arch.sh`
leaves a copy for the current source in `build-area/arch/`, to build
again by hand:

```bash
cd build-area/arch
makepkg -sf
sudo pacman -U taskcoach-*.pkg.tar.zst
```

### Dependencies

See `PKGBUILD` (linked above) for runtime, build, and optional dependencies. squaremap is not in Arch's repositories: the build adds it to the package with pip.

### Setup Script

For development or running from source:

```bash
# Auto-detect and set up (redirects to setup_arch.sh on Arch systems)
./setup.sh

# Or directly use the Arch setup script
./setup_arch.sh
```

The setup script:
1. Installs packages from official Arch repos via pacman
2. Creates a virtual environment with system site-packages
3. Installs squaremap into it with pip
4. Tests the installation

### Supported Distributions

| Distribution | Tested | Notes |
|--------------|--------|-------|
| Arch Linux | ✓ | Primary target |
| Manjaro | ✓ | Fully supported |
| EndeavourOS | ✓ | Uses Arch setup |
| Garuda Linux | ✓ | Uses Arch setup |
| Artix Linux | ✓ | Uses Arch setup |
| ArcoLinux | ✓ | Uses Arch setup |

---

## Fedora Packaging

- **Fedora:** [Packaging Guidelines](https://docs.fedoraproject.org/en-US/packaging-guidelines/) | [RPM Packaging Guide](https://rpm-packaging-guide.github.io/) | [Python Packaging](https://docs.fedoraproject.org/en-US/packaging-guidelines/Python/) | [Releases](https://en.wikipedia.org/wiki/Fedora_Linux)
- **Project files:** [`taskcoach.spec`](../build.in/fedora/taskcoach.spec) | [`build-rpm.yml`](../.github/workflows/build-rpm.yml)

Task Coach includes native RPM packaging support for Fedora using the standard spec file format.

### Directory Structure

```
build.in/fedora/
└── taskcoach.spec     # RPM spec file
```

### Building Locally

#### Quick Build

```bash
# Install build dependencies
sudo dnf install rpm-build rpmdevtools python3-devel python3-setuptools \
    python3-pip desktop-file-utils libappstream-glib

# Set up RPM build tree
rpmdev-setuptree

# Copy spec file
cp build.in/fedora/taskcoach.spec ~/rpmbuild/SPECS/

# Set the version and create the source tarball
VERSION=$(python3 -c "from taskcoachlib.meta import data; print(data.version_full)")
sed -i "s/^Version:.*/Version:        $VERSION/" ~/rpmbuild/SPECS/taskcoach.spec
tar -czf ~/rpmbuild/SOURCES/taskcoach-$VERSION.tar.gz \
    --transform "s,^,taskcoach-main/," --exclude='.git' .

# Build RPM
rpmbuild -bb ~/rpmbuild/SPECS/taskcoach.spec

# Package will be in ~/rpmbuild/RPMS/noarch/
ls ~/rpmbuild/RPMS/noarch/*.rpm
```

#### Install

```bash
sudo dnf install ~/rpmbuild/RPMS/noarch/taskcoach-*.rpm
```

### Dependencies

See `taskcoach.spec` (linked above) for runtime, build, and optional dependencies.

#### Build Notes

| Distro | Python | Supported until |
|--------|--------|-------|
| Fedora 44 | 3.14 | 2027-06-02 |
| Fedora 45 | 3.15 | 2027-12-08 |

Each supported release is built, as an RPM belongs to the Python of the Fedora it is built on. A Fedora release is supported for about 13 months and has no long-term support, so its package goes when it ends: **Fedora 43** ended 2026-12-02.

**Spec file approach:** We use `%py3_build` and `%py3_install` macros. While Fedora's newest guidelines prefer `%pyproject_wheel`/`%pyproject_install`, the older macros provide broader compatibility.

### Supported Distributions

| Distribution | Version | Tested | Notes |
|--------------|---------|--------|-------|
| Fedora | 44, 45 | ✓ | Built, installed and started |

---

## AppImage Packaging

- **AppImage:** [python-appimage](https://github.com/niess/python-appimage) | [wxPython extras](https://extras.wxpython.org/wxPython4/extras/linux/gtk3/ubuntu-22.04) | [AppImage docs](https://docs.appimage.org/)
- **Project files:** [APPIMAGE.md](APPIMAGE.md) | [`build-appimage.yml`](../.github/workflows/build-appimage.yml)

The AppImage build creates a portable, self-contained Linux executable that bundles Python 3.13, wxPython 4.2.5, and all dependencies into a single file.

### Available Builds

| Build | Python | Architecture | Target |
|-------|--------|--------------|--------|
| `TaskCoach-X.Y.Z-x86_64.AppImage` | 3.13 | x86_64 | Most Linux users |

**Minimum requirements:** glibc 2.28+ (Debian Bookworm, Ubuntu 22.04+, Fedora 40+)

For detailed AppImage documentation including library bundling strategy, design decisions, build process, and troubleshooting, see **[APPIMAGE.md](APPIMAGE.md)**.

---

## Flatpak Packaging

- **Flatpak:** [docs](https://docs.flatpak.org/) | [flatpak-builder](https://docs.flatpak.org/en/latest/flatpak-builder.html) | [Flathub submission](https://docs.flathub.org/docs/for-app-authors/submission) | [flatpak-builder-tools](https://github.com/flatpak/flatpak-builder-tools)
- **Project files:** [FLATPAK.md](FLATPAK.md) | [`build.in/flatpak/`](../build.in/flatpak/) | [`build-flatpak.sh`](../scripts/build-flatpak.sh) | [`build-flatpak.yml`](../.github/workflows/build-flatpak.yml)

The Flatpak build is offered **in addition to** the AppImage. It runs against the **GNOME runtime** (`org.gnome.Platform`), which supplies a consistent GTK / glib / PyGObject stack, so the library-bundling and ABI problems the AppImage fights do not exist here. The trade is that users need `flatpak` installed and the runtime is fetched on first install.

> **Flathub release postponed (2026).** Flathub has been blanket-rejecting submissions it deems "AI slop" and **rejected this one**, so complying with its required changes is no longer relevant n/a and we didn't want its main ask anyway (dropping `--filesystem=home` for the portal changes file access for all users on every OS; too risky, and wxWidgets 3.3, now bundled through wxPython 4.3.1, delivers the portal automatically). The `.flatpak` is available **directly from this project's GitHub releases**, so Flathub is not required. Details and prior review notes: [FLATPAK.md](FLATPAK.md).

### Available Builds

| Build | Runtime | Architecture | Target |
|-------|---------|--------------|--------|
| `TaskCoach-X.Y.Z.W-x86_64.flatpak` | `org.gnome.Platform//50` | x86_64 | Direct install or Flathub |

**Requirements:** `flatpak` installed; first install pulls the GNOME runtime from Flathub.

### Why the GNOME runtime

The GNOME runtime bundles GTK3, PyGObject and gobject-introspection. Task Coach needs all three (wxPython gtk3 plus the PyGObject backend), and inside the runtime they are one consistent set, which is exactly the property the AppImage cannot guarantee. System-tray support comes from Flathub's maintained `shared-modules` (referenced as a git submodule), so the appindicator chain is the CI-tested upstream one rather than a hand-rolled set of tarballs. See [FLATPAK.md](FLATPAK.md).

### Distribution

- **Direct bundle:** attach the `.flatpak` to a GitHub Release; users run `flatpak install ./TaskCoach-*.flatpak`. Self-contained for the app, but the runtime is fetched on first install and the bundle does not auto-update.
- **Flathub:** submit the manifest via a PR to [`flathub/flathub`](https://github.com/flathub/flathub); Flathub's own buildbot then builds and publishes with managed auto-updates.

### Status

The single manifest builds **offline**, the way Flathub builds (the network is granted only at run time, for the version check: P110), with every Python dependency pinned (`generate-pip-sources.sh`). wxPython is built from the sdist, letting it compile its own bundled wxWidgets (guaranteeing the version matches its pre-generated bindings, since no prebuilt wxPython wheel works under the runtime), with checksums verified against the official artifacts. System-tray support comes from Flathub's `shared-modules` libappindicator (git submodule), and optional idle detection from the runtime's PyGObject. X11 is prioritized over Wayland (wxPython AUI docking is unusable on Wayland). File access uses `--filesystem=home`; the bundled wxPython 4.3.1 (wxWidgets 3.3) already opens file dialogs through the XDG FileChooser portal; dropping the grant is deferred with Flathub. **The Flathub release is postponed**: remaining work and prior review notes are in [FLATPAK.md](FLATPAK.md).

For detailed Flatpak documentation including the runtime choice, permission rationale, offline pinned-source generation, the wxPython risk, build process, and Flathub submission, see **[FLATPAK.md](FLATPAK.md)**.

---

## Windows Packaging

- **Windows:** [Inno Setup](https://jrsoftware.org/isinfo.php) | [Python Embeddable Package](https://www.python.org/downloads/windows/) | [Thonny](https://github.com/thonny/thonny) (reference implementation)
- **Project files:** [WINDOWS.md](WINDOWS.md) | [`build-windows.yml`](../.github/workflows/build-windows.yml)

Task Coach builds Windows installers using Python's embeddable distribution + Inno Setup (same approach as Thonny).

### Available Builds

| Build | Python | Arch | Target |
|-------|--------|------|--------|
| `TaskCoach-X.Y.Z-windows-x64-setup.exe` | 3.13 | 64-bit | Most users |
| `TaskCoach-X.Y.Z-windows-x64-portable.zip` | 3.13 | 64-bit | Portable |

For detailed Windows documentation including packaging options, Python embeddable configuration, DLL handling, shutdown behavior, and troubleshooting, see **[WINDOWS.md](WINDOWS.md)**.

---

## macOS Packaging

- **macOS:** [Apple Developer](https://developer.apple.com/documentation/) | [py2app](https://py2app.readthedocs.io/)
- **Project files:** [MACOS.md](MACOS.md) | [`build-macos.yml`](../.github/workflows/build-macos.yml)

Task Coach builds native macOS .app bundles using py2app for both Intel and Apple Silicon architectures.

### Available Builds

| Build | Architecture | Target | Runner |
|-------|--------------|--------|--------|
| `TaskCoach-X.Y.Z-macos-intel.dmg` | x86_64 | Intel Macs | `macos-15-intel` |
| `TaskCoach-X.Y.Z-macos-arm64.dmg` | arm64 | Apple Silicon M1/M2/M3/M4 | `macos-latest` |

**Minimum supported:** macOS 13 (Ventura)

### Build Process

1. Sets up Python 3.13 on macOS runner
2. Installs wxPython and dependencies via pip
3. Creates icns icon file using `iconutil`
4. Builds .app bundle with py2app
5. Creates DMG with Applications symlink

### Known Constraints

| Package | Constraint | Reason |
|---------|-----------|--------|
| chardet | `<5.2.0` | chardet >=5.2.0 uses mypyc-compiled C extensions with hashed filenames (`*__mypyc.cpython-*.so`) that py2app cannot discover. Results in `ModuleNotFoundError: No module named '...__mypyc'` at runtime. Pure-Python chardet (<5.2.0) works identically. |
| setuptools | `<71.0.2` | py2app compatibility issue ([py2app#531](https://github.com/ronaldoussoren/py2app/issues/531)) |

### Code Signing

**Current status:** Builds are ad-hoc signed by py2app and not
notarized; nothing may write into the app after the build
([MACOS.md](MACOS.md#keeping-the-signature-valid)).

---

## Appendix

### Dependency Installation Strategy

The deb, rpm and Arch packages follow the same simple strategy (the
AppImage, Flatpak, Windows and macOS builds bundle every package):

1. **Distro packages first**: Install all available dependencies from distro repos
2. **Pip fallback**: Only use pip for packages not in distro repos or with version issues

### Creating a Release

This process applies to all build targets (AppImage, Windows, macOS, etc.):

1. Check the version in `taskcoachlib/meta/data.py`, its release date
   included: it was set one patch ahead of the last release when the
   work on it began, not at release
   ([DEVELOPMENT.md](DEVELOPMENT.md#versions))
2. Check that `CHANGELOG.md` has the version's section, its release
   notes ([below](#release-notes))
3. Commit and push changes
4. Create and push the version's tag, `v` and `version_full`:
   ```bash
   git tag v2.0.3.10
   git push origin v2.0.3.10
   ```
5. GitHub Actions will automatically build all packages and create a GitHub Release

### Release Notes

**Ruled by designer 2026-10-02** (To Do 73 in
[MASTER_SCHEDULER_REFACTOR.md](MASTER_SCHEDULER_REFACTOR.md#to-do)):
release notes are kept in `CHANGELOG.md` at the top of the
repository, a `## <version>` section per release, newest first: what
changes for users. A change users notice gets its line there in the
same commit, under the version being made
([DEVELOPMENT.md](DEVELOPMENT.md#versions)). Only what a user of the
previous release notices in the packaged app: no implementation,
nothing unpackaged, never how a change was found or checked, no fix
of a step taken while making it (**ruled by designer 2026-10-19**, in the
designer's words in [DEVELOPMENT.md](DEVELOPMENT.md#writing)).

On a release tag, `release-notes.yml` puts the tag's section on the
release page (`tools/release_notes.py` prints it); the build
workflows add their packages to the same release. Without a section,
or with an empty one, that workflow fails and the page has no text;
the packages still upload.

### Version Check

With Preferences > Windows > "Check for new version of Task Coach on
startup" (on by default), the app asks GitHub's API for the latest
release (`api.github.com/repos/taskcoach/taskcoach/releases/latest`,
which leaves out drafts and prereleases) once per start, in a
background thread (`meta/versionchecker.py`). A tag `vX.Y.Z.P` newer
than the running `version_full`, and not shown before
(`[version] notified`), opens a dialog with a link to the release page.
A failure (no network) is only logged (`[VERSION]`). The Flatpak
has network access for this check alone (P110, 2026-10-06); before, it
failed there at every start. So a release must be tagged `v` + `version_full` and not
marked prerelease to be offered.

### Checking a Package Locally

Another distribution's build, checked before its pull request, in
rootless `podman` (`docker.io/library/<distro>` images), apart from
the desktop's session:

- **Build as the CI does:** take the `run:` scripts of the workflow's
  steps (`build-deb.yml`, its `${{ matrix.* }}` substituted) and run
  them in the image, with the tracked files copied in
  (`git ls-files -z | xargs -0 cp -a --parents`); the test-install
  job's script likewise, in a clean container.
- **Run the app:** in a long-lived container (`sleep infinity`),
  install the package, Xvfb, openbox, xdotool and imagemagick; start
  Xvfb and openbox with `podman exec -d`, then `taskcoach.py` with
  `-e DISPLAY=:1 -e PYTHONUNBUFFERED=1`. Copy `tools/check_editors.py`
  in and run it with the system Python to check the installed
  package's editors. Xvfb leaves pixels where a window first mapped
  at 0,0: `xsetroot -solid` and `xwininfo` before calling that a
  finding.
- **KWin on Wayland, headless** (Debian 13, Ubuntu 26.04 and later):
  `kwin-wayland` and `dbus` with `--no-install-recommends`; copy
  `/usr/bin/kwin_wayland` to `/usr/local/bin/` (the copy drops the
  `cap_sys_nice` rootless podman refuses), then inside
  `dbus-run-session` `kwin_wayland --virtual --socket NAME --width W
  --height H`, the clients with `WAYLAND_DISPLAY=NAME` and
  `XDG_RUNTIME_DIR` set. `KWIN_WAYLAND_NO_PERMISSION_CHECKS=1` is the
  control for restricted protocols; desktop-file lookups need
  `kbuildsycoca6` and an `/etc/xdg/menus/applications.menu`. A small
  Gio service owning `org.kde.StatusNotifierWatcher` gives the tray
  icon a host; its menu is clicked through `com.canonical.dbusmenu`
  (`GetLayout`, `Event(id, "clicked")`).
- **A deb without root:** `apt-get download` debhelper,
  libdebhelper-perl, dh-python, dh-autoreconf,
  dh-strip-nondeterminism and libfile-stripnondeterminism-perl,
  `dpkg -x` each into one folder, and run `dpkg-buildpackage -us -uc
  -b -d` with its `usr/bin` first in `PATH`, `PERL5LIB` at its
  `usr/share/perl5` and `PYTHONPATH` at its `usr/share/dh-python`. It
  gets through `dh_auto_install` and stops at `dh_python3`, whose
  scripts' path is fixed. `git archive` leaves out `debian/`
  (export-ignore): copy it with `git show REV:path`.

### Release Versions and Support Dates

From each distribution's own data, when its web pages refuse or say
nothing:

- Package versions: Launchpad's `getPublishedSources` (Ubuntu),
  `sources.debian.org/api/src/<package>/` (Debian),
  `mdapi.fedoraproject.org/<release>/srcpkg/<package>` (Fedora).
- Support ends: Bodhi's `bodhi.fedoraproject.org/releases/<F43>`
  (`eol`), `SUPPORT_END` in a release's `/etc/os-release`,
  `flatpak remote-info` for a runtime (its End-of-life line).
- Which release carries an upstream change: a bare clone of the
  project's repository and its tags.

