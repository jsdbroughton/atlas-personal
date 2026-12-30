# Speckle Console Art

Unpacked Chrome extension. Content script, runs at `document_start` on every
page, prints "SPECKLE TEST PILOT" to the DevTools console in Speckle's blue,
followed by a grey tagline.

Load it via `chrome://extensions` → Developer mode → Load unpacked → this
folder. Built for the dedicated ungoogled-chromium automation/testing
browser ("Speckle Test Pilot"), where the Chrome Web Store won't install
extensions, so sideloading unpacked is the only route.
