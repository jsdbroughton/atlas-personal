# Speckle Test Pilot

A dedicated automation/testing browser: a renamed, rebranded
ungoogled-chromium, used for screenshots, CDP (remote-debugging) automation
and extension testing from Grok, Codex and Claude, kept separate from the
everyday browser.

## Why this exists

The earlier setup wrapped the everyday Brave: a `launch.sh` that `exec`'d
Brave's own binary with `--remote-debugging-port`. Enabling remote debugging
against the everyday Brave profile made macOS show an "Allow remote
debugging?" confirmation on every attach, in front of whatever Jonathon was
doing — and the Dock/menu bar still read "Brave", since macOS resolves an
app's identity from the bundle the *running binary* lives in, not from a
wrapper that `exec`s a binary in a different `.app`.

This browser fixes both: it's ungoogled-chromium, renamed and resigned so
the binary itself lives inside the renamed bundle (Dock and menu bar read
"Speckle Test Pilot"), with its own dedicated profile and CDP port, so no
remote-debugging prompt ever touches the everyday browser.

## Setup

```
./setup.sh
```

Installs the `ungoogled-chromium` cask if missing, then builds
`~/Applications/Speckle Test Pilot.app` from it: renames the binary and
wraps it in a `launch.sh` that stays inside the same bundle, patches
`Info.plist` (name, identifier, copyright — `CFBundleShortVersionString` is
left alone, carrying whatever version Chromium ships), installs the custom
icon (`AppIcon.icns`, checked in here), strips the asset catalog that would
otherwise override it, and ad-hoc re-signs the bundle.

Safe to re-run any time, including after `brew upgrade` replaces
`/Applications/Chromium.app` — it only ever rebuilds the app bundle. The
profile directory (`~/.chromium-agent`), and everything sideloaded or
signed into it, lives outside the bundle and is untouched.

CDP port: `9223`. Profile: `~/.chromium-agent`.

## Security boundary: read this before signing in to anything

`--remote-debugging-port` has no authentication. Anything that can reach
that port — any other local process or user on the same machine, not just
Grok/Codex/Claude — gets full control of this browser: it can read page
content, run arbitrary JS, and drive whatever is signed in, with no prompt
and no record. That's the whole point of this browser (no "Allow remote
debugging?" dialog breaking an agent's automation), but it means **this
profile is only as private as the machine it runs on**.

Only sign throwaway or test accounts into this profile. Never sign in a
password manager or any account you care about. Treat anything signed in
here as readable and controllable by any other local process.

## Extensions (manual — not scripted)

The Chrome Web Store refuses to install on an unbranded Chromium build (it
checks for Google's own signing key), so extensions here are sideloaded:

1. Download the extension's `.crx` straight from Google's update server:
   `https://clients2.google.com/service/update2/crx?response=redirect&acceptformat=crx2,crx3&prodversion=<chromium-version>&x=id%3D<EXTENSION_ID>%26installsource%3Dondemand%26uc`
   (`prodversion` must roughly match the installed Chromium version, or the
   server can silently return an empty body).
2. `unzip` the `.crx` into its own folder (ignore the "extra bytes" warning
   — that's the CRX3 header prefix).
3. `chrome://extensions` → Developer mode → **Load unpacked** → that folder.

See the security boundary above before signing in to anything you load
this way.

## Console banner

[`kits/speckle-console-art`](../speckle-console-art) is a small unpacked
extension that prints a Speckle-blue "SPECKLE TEST PILOT" banner to the
DevTools console on every page load. Sideload it the same way as above.
