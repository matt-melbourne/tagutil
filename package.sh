#!/usr/bin/env bash
# Build a self-contained, re-usable tagutil-<version>.tar.gz.
#
#   ./package.sh [OUTPUT_DIR]       (default: current directory)
#
# Contents: source, tests, examples, SPEC.md, CLAUDE.md, install.sh and
# wheels/ (mutagen, plus pytest and its deps) so the target machine can
# install without internet access. Needs network on THIS machine to fetch
# the wheels; if unavailable the archive is built without them and
# install.sh falls back to PyPI.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="$(cd "${1:-.}" && pwd)"
PY="$SRC/.venv/bin/python"; [ -x "$PY" ] || PY=python3

VERSION="$("$PY" - "$SRC/pyproject.toml" <<'PYEOF'
import re, sys
print(re.search(r'^version\s*=\s*"([^"]+)"', open(sys.argv[1]).read(), re.M).group(1))
PYEOF
)"
NAME="tagutil-$VERSION"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
DEST="$STAGE/$NAME"
mkdir -p "$DEST"

# Source tree, minus environments, caches and run logs.
tar -C "$SRC" \
    --exclude='./.venv' --exclude='./.git' --exclude='.pytest_cache' \
    --exclude='__pycache__' --exclude='*.pyc' --exclude='*.egg-info' \
    --exclude='./build' --exclude='./dist' --exclude='./bin' \
    --exclude='tagutil-*.log' --exclude='tagutil-*.tar.gz' \
    --exclude='./wheels' -cf - . | tar -C "$DEST" -xf -

# Wheels for offline install (pure-Python, so platform independent).
mkdir -p "$DEST/wheels"
if "$PY" -m pip download --quiet --only-binary=:all: -d "$DEST/wheels" \
      "mutagen>=1.45" pytest 2>/dev/null; then
  echo "Bundled wheels: $(ls "$DEST/wheels" | wc -l)"
else
  echo "warning: could not download wheels (no network?); archive will need PyPI at install time" >&2
  rm -rf "$DEST/wheels"
fi

chmod +x "$DEST/install.sh"
cat > "$DEST/README.txt" <<README
tagutil $VERSION
================
Requires Python 3.9+ (with the venv module).

  tar xzf $NAME.tar.gz
  cd $NAME
  ./install.sh          # add --dev to also install pytest
  ./bin/tagutil --help

Re-usable: unpack anywhere, run install.sh once. To move it again, re-run
package.sh from the source tree (the .venv is machine-specific, not shipped).
See SPEC.md for behaviour and CLAUDE.md for the developer guide.
README

mkdir -p "$OUT"
tar -C "$STAGE" --owner=0 --group=0 -czf "$OUT/$NAME.tar.gz" "$NAME"
echo "Wrote $OUT/$NAME.tar.gz ($(du -h "$OUT/$NAME.tar.gz" | cut -f1))"
