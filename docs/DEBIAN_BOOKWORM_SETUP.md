# TaskCoach on Debian Bookworm - Setup Guide

This guide explains how to install and run TaskCoach on Debian 12 (Bookworm).

---

## Quick Start: Install the .deb Package (Recommended)

The easiest way to install TaskCoach on Debian Bookworm is using the pre-built `.deb` package:

```bash
# Download the latest .deb from GitHub releases; <version> is the
# release version, as on the release page
wget https://github.com/taskcoach/taskcoach/releases/latest/download/taskcoach_<version>_debian-12-bookworm.deb

# Install it (this will also install dependencies)
sudo apt install ./taskcoach_<version>_debian-12-bookworm.deb

# Run TaskCoach
taskcoach.py
```

That's it! The .deb package handles all dependencies and the wxPython patch automatically.

### What the .deb Package Includes

- All Python dependencies from Debian repositories
- Bundled copy of wxPython's tree widget, for category row colouring among others (see [BUNDLED_TREE_WIDGET.md](BUNDLED_TREE_WIDGET.md))
- Application menu entry

### Uninstalling

```bash
sudo apt remove taskcoach
```

---

## Building the .deb Package Yourself

If you want to build the package from source:

```bash
# Install build dependencies
sudo apt install build-essential debhelper dh-python python3-all python3-setuptools devscripts

# Clone the repository
git clone https://github.com/taskcoach/taskcoach.git
cd taskcoach

# Build the package
dpkg-buildpackage -us -uc -b

# Install the built package
sudo apt install ../taskcoach_*.deb
```

For more details on the packaging system, see [PACKAGING.md](PACKAGING.md).

---

## Development Setup (Running from Source)

This section is for developers who want to work on TaskCoach code. If you just want to use TaskCoach, install the .deb package above.

Task Coach carries its own copy of wxPython's tree widget, loaded in
place of the installed one
([BUNDLED_TREE_WIDGET.md](BUNDLED_TREE_WIDGET.md)); nothing
to install.

### System Requirements

- **OS**: Debian 12 (Bookworm)
- **Python**: 3.11 (default in Bookworm)
- **wxPython**: 4.2.0 (available in Bookworm repos)

### Getting the Code

```bash
# Clone the repository (shallow clone to save space)
git clone --depth 1 https://github.com/taskcoach/taskcoach.git
cd taskcoach
```

### Updating to Latest Version

```bash
cd ~/Downloads/taskcoach  # or wherever you cloned it
git fetch --depth=1 origin master
git checkout FETCH_HEAD
```

This fetches only the latest commit without downloading full history.

### Important Note About PEP 668

Debian Bookworm implements PEP 668, which prevents `pip install --user` from modifying the system Python environment. This is a **good security feature**. We'll use system packages where possible and a virtual environment for the rest.

### Option 1: Automated Setup Script (Recommended for Development)

```bash
# Auto-detect your OS and run appropriate setup
./setup.sh

# Or explicitly run for Debian 12:
./setup_debian12_bookworm.sh

# This will:
# - Install system packages
# - Create a virtual environment
# - Install remaining dependencies

# Run TaskCoach
./taskcoach-run.sh
```

**Available setup scripts:**
- `setup.sh` - Auto-detects the OS: sets up Debian and Ubuntu (Python 3.10
  or later) itself, runs the Arch or Fedora script there
- `setup_debian12_bookworm.sh` - Debian 12 (Bookworm)
- `setup_debian13_trixie.sh` - Debian 13 (Trixie)
- `setup_ubuntu2204_jammy.sh` - Ubuntu 22.04 (Jammy)
- `setup_ubuntu2404_noble.sh` - Ubuntu 24.04 (Noble)
- `setup_arch.sh` - Arch Linux, Manjaro
- `setup_fedora.sh` - Fedora

### Option 2: Manual Setup

Follow these steps if you prefer manual installation:

#### Step 1: Install System Dependencies

```bash
# Update package list
sudo apt-get update

# Install wxPython and available Python packages from Debian repos
sudo apt-get install -y \
    python3-wxgtk4.0 \
    python3-dateutil \
    python3-chardet \
    python3-enchant \
    python3-squaremap \
    python3-venv
```

#### Step 2: Create Virtual Environment

Every dependency comes from the Debian repositories; the virtual
environment only runs Task Coach with them:

```bash
cd /path/to/taskcoach

# Create virtual environment with access to system packages
python3 -m venv --system-site-packages .venv

```

**Note**: The `--system-site-packages` flag allows the virtual environment to access system-installed packages (like wxPython) while keeping pip-installed packages isolated.

#### Step 3: Run TaskCoach

```bash
# Using the launch script:
./taskcoach-run.sh

# Or manually:
source .venv/bin/activate
python3 taskcoach.py
```

### Testing the Installation

#### Quick Test
```bash
python3 -c "import taskcoachlib.meta.data as meta; print('TaskCoach version:', meta.version)"
```

#### Comprehensive Test
```bash
./test_taskcoach.sh
```

This runs tests to verify all dependencies and prerequisites.

### Usage Examples

```bash
# Show help
./taskcoach-run.sh --help

# Start with GUI
./taskcoach-run.sh

# Open specific file
./taskcoach-run.sh mytasks.tsk

# Use custom settings
./taskcoach-run.sh --ini=/path/to/settings.ini

# Use different language
./taskcoach-run.sh --language=fr
```

---

## Advanced: Headless/Automated Testing

**Note**: This section is only for running TaskCoach without a display (SSH sessions, automated testing, CI/CD). Normal desktop users can skip this.

### Install xvfb (headless only)

```bash
sudo apt-get install -y xvfb
```

### Run TaskCoach headless

```bash
xvfb-run -a ./taskcoach-run.sh
```

---

## Troubleshooting

### PEP 668 Error
**Symptom**: `error: externally-managed-environment`

**Solution**: Use a virtual environment (as shown in Development Setup) or install the .deb package.

### wxPython Import Error
**Symptom**: `ModuleNotFoundError: No module named 'wx'`

**Solution**: Install system package:
```bash
sudo apt-get install python3-wxgtk4.0
```

### Missing Templates (Development Only)
**Symptom**: `ModuleNotFoundError: No module named 'taskcoachlib.persistence.xml.templates'`

**Solution**: Generate the templates file:
```bash
cd /path/to/taskcoach/templates.in
python3 make.py
```

### Check Python Version
```bash
python3 --version  # Should be 3.11.x
```

### Check System Packages
```bash
dpkg -l | grep python3-wx
```

### Logging

Run from a terminal: the log goes to its output
([LOGGING_GUIDE.md](LOGGING_GUIDE.md)).

---

## Package Sources in Bookworm

### From Debian Repositories (apt):
- ✅ python3-wxgtk4.0 (4.2.0)
- ✅ python3-dateutil (2.8.2)
- ✅ python3-chardet (5.1.0)
- ✅ python3-enchant (spell checking)
- ✅ python3-squaremap

### From PyPI (pip in venv, for development):
- squaremap with `setup.sh`; none with `setup_debian12_bookworm.sh`

---

## Support

- TaskCoach Homepage: https://github.com/taskcoach/taskcoach
- GitHub Issues: https://github.com/taskcoach/taskcoach/issues
- Developer documentation: [README.md](README.md)

## Related Documentation

- [PACKAGING.md](PACKAGING.md) - Debian packaging details and build process
- [BUNDLED_TREE_WIDGET.md](BUNDLED_TREE_WIDGET.md) - Task Coach's copy of wxPython's tree widget

## Compatibility Notes

✅ **Working**: Application starts, GUI loads, all functionality tested
✅ **Python 3.11**: Fully compatible
✅ **wxPython 4.2.0**: Compatible (with bundled patch)
✅ **PEP 668**: Properly handled

Last tested: 2025-12-17
