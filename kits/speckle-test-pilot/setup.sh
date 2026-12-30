#!/bin/bash
# Build/repair the "Speckle Test Pilot" automation browser: a renamed,
# rebranded ungoogled-chromium, used for screenshots, CDP automation and
# extension testing, instead of a wrapper that execs the everyday Brave.
#
# Safe to re-run: it only ever replaces the app bundle itself. The browser
# profile (~/.chromium-agent, with its signed-in extensions) lives outside
# the bundle and is never touched.
set -euo pipefail

APP="$HOME/Applications/Speckle Test Pilot.app"
KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUNDLE_ID="com.jonathonbroughton.speckle-test-pilot"
CDP_PORT=9223
PROFILE_DIR="$HOME/.chromium-agent"

if ! brew list --cask ungoogled-chromium >/dev/null 2>&1; then
  echo "Installing ungoogled-chromium..."
  brew install --cask ungoogled-chromium
fi

echo "Stopping any running Speckle Test Pilot..."
pkill -f "Speckle Test Pilot.app" 2>/dev/null || true
sleep 1

echo "Rebuilding the app bundle from the current Chromium cask..."
mkdir -p "$HOME/Applications"
rm -rf "$APP"
cp -R "/Applications/Chromium.app" "$APP"

# The renamed binary and its wrapper must live INSIDE the renamed bundle.
# If launch.sh instead execs a binary in a different .app, macOS resolves
# the Dock/menu-bar identity from THAT bundle, not this one.
mv "$APP/Contents/MacOS/Chromium" "$APP/Contents/MacOS/Chromium-bin"
cat > "$APP/Contents/MacOS/launch.sh" <<LAUNCH
#!/bin/bash
DIR="\$(cd "\$(dirname "\${BASH_SOURCE[0]}")" && pwd)"
exec "\$DIR/Chromium-bin" \\
  --user-data-dir="${PROFILE_DIR}" \\
  --remote-debugging-port=${CDP_PORT} \\
  --no-first-run \\
  --no-default-browser-check
LAUNCH
chmod +x "$APP/Contents/MacOS/launch.sh"

PLIST="$APP/Contents/Info.plist"
plutil -replace CFBundleExecutable -string "launch.sh" "$PLIST"
plutil -replace CFBundleName -string "Speckle Test Pilot" "$PLIST"
plutil -replace CFBundleDisplayName -string "Speckle Test Pilot" "$PLIST"
plutil -replace CFBundleIdentifier -string "$BUNDLE_ID" "$PLIST"
plutil -replace NSHumanReadableCopyright -string "Jonathon Broughton / Speckle" "$PLIST"
plutil -replace CFBundleGetInfoString -string "Speckle Test Pilot — internal automation & testing browser" "$PLIST"
# CFBundleShortVersionString is left alone: it carries whatever Chromium ships.

cp "$KIT_DIR/AppIcon.icns" "$APP/Contents/Resources/AppIcon.icns"
# A compiled asset catalog for the same icon name overrides a loose .icns.
rm -f "$APP/Contents/Resources/Assets.car"

xattr -cr "$APP"
codesign --force --deep --sign - "$APP"
touch "$APP"
killall Dock 2>/dev/null || true

echo "Done. Launch with: open \"$APP\""
echo "CDP port: $CDP_PORT · profile: $PROFILE_DIR"
