#!/bin/sh
# Build the Windows package on macOS using CrossOver's Wine.
#
# First run creates a "cleverclues-build" bottle with Windows Python 3.12 and the
# locked dependencies from uv.lock. Output: dist/windows/Clever Clues/
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
CX="/Applications/CrossOver.app/Contents/SharedSupport/CrossOver/bin"
BOTTLE=cleverclues-build
PY_VER=3.12.10
WINPY='C:\Python312\python.exe'
WINROOT="Z:$(printf '%s' "$ROOT" | tr '/' '\\')"
export WINEDEBUG=-all

wine() { "$CX/wine" --bottle "$BOTTLE" --wait-children -- "$@"; }

if [ ! -d "$HOME/Library/Application Support/CrossOver/Bottles/$BOTTLE" ]; then
    "$CX/cxbottle" --bottle "$BOTTLE" --create --template win10_64 \
        --description "Clever Clues PyInstaller build"
fi

if ! wine "$WINPY" -c "" >/dev/null 2>&1; then
    tmp=$(mktemp -d)
    curl -sSfL -o "$tmp/python.exe" \
        "https://www.python.org/ftp/python/$PY_VER/python-$PY_VER-amd64.exe"
    wine "$tmp/python.exe" /quiet InstallAllUsers=0 'TargetDir=C:\Python312' \
        Include_test=0 Include_tcltk=0 Include_launcher=0 Include_doc=0 \
        Shortcuts=0 PrependPath=0
    rm -rf "$tmp"
fi

(cd "$ROOT" && uv export --frozen --no-hashes --no-emit-project --group dev --no-header \
    > packaging/windows/requirements.txt)
wine "$WINPY" -m pip install --disable-pip-version-check -q --no-warn-script-location \
    -r "$WINROOT\\packaging\\windows\\requirements.txt"

wine cmd /c "cd /d $WINROOT && $WINPY -m pytest -q -p no:cacheprovider"
wine cmd /c "cd /d $WINROOT && $WINPY -m PyInstaller --noconfirm \
    --distpath dist\\windows --workpath build\\windows packaging\\cleverclues.spec"

# --check exits 1 under Wine because the bottle has no SAPI voices; only the
# data/sound part of its output is meaningful here.
wine "$WINROOT\\dist\\windows\\Clever Clues\\Clever Clues.exe" --check || true
echo "Built: $ROOT/dist/windows/Clever Clues/Clever Clues.exe"
