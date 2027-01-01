#!/bin/bash
# Test a built Arch package on a clean Arch or Manjaro system
#
# Usage: scripts/test-arch-package.sh <package file>
#
# Run as root in a throwaway container (docs/PACKAGING.md, Arch Linux /
# Manjaro Packaging): it updates the system, installs the package,
# starts it as an ordinary user on a virtual display, opens every
# editor and removes the package again.

set -e

PACKAGE="$1"
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")/../tools" && pwd)"

fail() {
    echo "FAILED: $*"
    exit 1
}

echo "== Installing $PACKAGE"
pacman -Syu --noconfirm
pacman -U --noconfirm "$PACKAGE"
pacman -S --noconfirm --needed xorg-server-xvfb xorg-xauth xdotool ttf-dejavu
. /etc/os-release
echo "== $PRETTY_NAME, $(python3 --version), $(pacman -Q taskcoach)"

# A path with Python's version in it breaks at the next Python
if pacman -Qlq taskcoach | grep "/usr/lib/python"; then
    fail "files in a folder of one Python version"
fi
[ -f /usr/share/applications/taskcoach.desktop ] || fail "no desktop file"
[ -f /usr/share/pixmaps/taskcoach.png ] || fail "no icon"

echo "== Starting Task Coach"
useradd -m tester
cat > /tmp/start.sh <<'START'
cd
taskcoach.py > /tmp/taskcoach.log 2>&1 &
pid=$!
for _ in $(seq 60); do
    xdotool search --onlyvisible --name "^Task Coach - " > /dev/null && break
    kill -0 $pid 2> /dev/null || break
    sleep 1
done
sleep 5
xdotool search --onlyvisible --name "^Task Coach - " getwindowname &&
    kill -0 $pid && ! grep Traceback /tmp/taskcoach.log
status=$?
kill $pid
exit $status
START
su tester -c "xvfb-run -a bash /tmp/start.sh" || {
    cat /tmp/taskcoach.log
    fail "Task Coach did not start"
}

echo "== Opening every editor"
cp "$TOOLS/check_editors.py" /tmp/
su tester -c "PYTHONPATH=/usr/lib/taskcoach xvfb-run -a \
    python3 /tmp/check_editors.py" || fail "an editor check failed"

echo "== Removing Task Coach"
pacman -Rs --noconfirm taskcoach
[ ! -e /usr/lib/taskcoach ] || fail "files left in /usr/lib/taskcoach"
[ ! -e /usr/bin/taskcoach.py ] || fail "/usr/bin/taskcoach.py left"

echo "== All tests passed"
