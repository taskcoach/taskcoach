#!/bin/bash
# Test a built Flatpak bundle on a clean Debian system
#
# Usage: scripts/test-flatpak.sh <bundle>
#
# Run as root in a throwaway container (docs/FLATPAK.md, CI): it
# installs flatpak, installs the bundle as the install instructions say,
# checks its name and the version it shows, starts it as an ordinary
# user on a virtual display, opens every editor and removes it again.

set -e

BUNDLE="$1"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_ID="io.github.taskcoach.TaskCoach"

fail() {
    echo "FAILED: $*"
    exit 1
}

apt-get update -q
apt-get install -q -y --no-install-recommends \
    ca-certificates dbus flatpak python3 xauth xdotool xvfb

NAME="$(basename "$BUNDLE")"
VERSION="$(cd "$ROOT" && python3 -B -c \
    'from taskcoachlib.meta import data; print(data.version_full)')"
# The name in README.md and README_INSTALL_LINUX.md
[ "$NAME" = "TaskCoach-$VERSION-x86_64.flatpak" ] ||
    fail "$NAME is not the name the install instructions give"

echo "== Installing $NAME"
flatpak install -y --noninteractive "$BUNDLE"
SHOWN="$(flatpak info "$APP_ID" | sed -n 's/^ *Version: //p')"
[ "$SHOWN" = "$VERSION" ] || fail "it shows version '$SHOWN'"

echo "== Starting Task Coach"
useradd -m tester
install -d -o tester -m 700 /tmp/runtime
cp "$ROOT/tools/check_editors.py" /home/tester/
cat > /tmp/start.sh <<START
flatpak run $APP_ID > /tmp/taskcoach.log 2>&1 &
pid=\$!
for _ in \$(seq 60); do
    xdotool search --onlyvisible --name "^Task Coach - " > /dev/null && break
    kill -0 \$pid 2> /dev/null || break
    sleep 1
done
sleep 5
xdotool search --onlyvisible --name "^Task Coach - " getwindowname &&
    kill -0 \$pid && ! grep Traceback /tmp/taskcoach.log
status=\$?
flatpak kill $APP_ID
exit \$status
START
as_user() {
    su tester -c "cd; XDG_RUNTIME_DIR=/tmp/runtime xvfb-run -a \
        dbus-run-session -- $*"
}
as_user bash /tmp/start.sh || {
    cat /tmp/taskcoach.log
    fail "Task Coach did not start"
}

echo "== Opening every editor"
as_user flatpak run --command=python3 \
    --env=PYTHONPATH=/app/share/taskcoach "$APP_ID" \
    /home/tester/check_editors.py || fail "an editor check failed"

echo "== Removing Task Coach"
flatpak uninstall -y --noninteractive "$APP_ID"
flatpak uninstall -y --noninteractive --unused
[ -z "$(flatpak list)" ] || fail "left behind: $(flatpak list)"

echo "== All tests passed"
