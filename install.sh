#!/usr/bin/env bash
# Install tagutil on this machine: creates .venv next to this script and a
# ./tagutil launcher. Uses the bundled wheels/ if present (works offline),
# otherwise falls back to PyPI.
#
#   ./install.sh          runtime only (mutagen)
#   ./install.sh --dev    also install pytest, so tests can be run
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

DEV=0
[ "${1:-}" = "--dev" ] && DEV=1

PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null || { echo "error: $PY not found (set PYTHON=/path/to/python3)" >&2; exit 1; }
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' \
  || { echo "error: Python 3.9+ required (found $("$PY" --version 2>&1))" >&2; exit 1; }

echo "Creating virtualenv in $HERE/.venv"
"$PY" -m venv .venv || { echo "error: venv failed (on Debian/Ubuntu: apt install python3-venv)" >&2; exit 1; }

PKGS=(mutagen)
[ "$DEV" = 1 ] && PKGS+=(pytest)

if ls wheels/*.whl >/dev/null 2>&1; then
  echo "Installing from bundled wheels (offline)"
  .venv/bin/python -m pip install --quiet --no-index --find-links wheels "${PKGS[@]}"
else
  echo "No bundled wheels; installing from PyPI"
  .venv/bin/python -m pip install --quiet "${PKGS[@]}"
fi

# Launcher: runs from the unpacked directory, no pip install of tagutil itself.
mkdir -p bin
cat > bin/tagutil <<LAUNCH
#!/usr/bin/env bash
HERE="\$(cd "\$(dirname "\$(readlink -f "\${BASH_SOURCE[0]}")")/.." && pwd)"
export PYTHONPATH="\$HERE\${PYTHONPATH:+:\$PYTHONPATH}"
exec "\$HERE/.venv/bin/python" -m tagutil "\$@"
LAUNCH
chmod +x bin/tagutil

./bin/tagutil --help >/dev/null && echo "OK. Run: $HERE/bin/tagutil --help"
echo "Tip: ln -s $HERE/bin/tagutil ~/bin/tagutil   (to use it from anywhere)"
