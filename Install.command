#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
python="${BEACON_PYTHON:-python3}"
"$python" -c 'import sys, tkinter; assert sys.version_info >= (3,10), "Python 3.10+ required"'
base="$HOME/Library/Application Support/Codex Beacon"
app="$HOME/Applications/Codex Beacon.app"
mkdir -p "$base" "$app/Contents/MacOS"
"$python" -m venv "$base/venv"
"$base/venv/bin/python" -m pip install -r requirements.txt
for module in beacon desktop questions mac_menu activity session_list read_state antigravity; do
    install -m 644 "$module.py" "$base/$module.py"
done
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleIdentifier</key><string>io.github.lqgbw.codexbeacon</string>
<key>CFBundleExecutable</key><string>Beacon</string>
<key>CFBundleName</key><string>Codex Beacon</string>
<key>CFBundleShortVersionString</key><string>2.4.0</string>
<key>CFBundleVersion</key><string>240</string>
<key>LSUIElement</key><true/>
</dict></plist>
PLIST
cat > "$app/Contents/MacOS/Beacon" <<'LAUNCH'
#!/bin/bash
base="$HOME/Library/Application Support/Codex Beacon"
exec "$base/venv/bin/python" "$base/beacon.py" start
LAUNCH
chmod +x "$app/Contents/MacOS/Beacon"
"$base/venv/bin/python" "$base/beacon.py" install
if [[ "${BEACON_NO_LAUNCH:-0}" != 1 ]]; then open "$app"; fi
