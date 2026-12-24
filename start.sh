#!/usr/bin/env sh
# Double-click to open market-goblin (Linux / macOS). The first time, it sets itself up.
cd "$(dirname "$0")" || exit 1
here=$(pwd)

fail() {
    echo "$1" >&2
    command -v notify-send >/dev/null && notify-send "market-goblin" "$1"
    exit 1
}

if ! .venv/bin/python -c "import duckdb" 2>/dev/null; then
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null ||
        fail "Python 3.11 or newer is needed. Install it, then open this again."
    echo "Setting up. This happens once and takes about a minute."
    python3 -m venv --clear .venv && .venv/bin/python -m pip install -q -r requirements.txt ||
        fail "Setup did not finish. Check the internet connection, then open this again."
fi

# Put it in the applications menu.
if [ "$(uname)" = Linux ]; then
    menu="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
    mkdir -p "$menu" && cat > "$menu/market-goblin.desktop" <<END
[Desktop Entry]
Type=Application
Name=market-goblin
Comment=Daily NSE and BSE stock reports
Exec="$here/start.sh"
Icon=$here/market_goblin/icon.svg
Terminal=false
Categories=Office;Finance;
END
fi

exec .venv/bin/python -m market_goblin gui
