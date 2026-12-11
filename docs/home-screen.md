# Add to home screen

The page is an installable web app: `site/manifest.webmanifest` (standalone; the icon is the doodle of the two of us on spa blue, rendered from `familymap/doodles/us.svg`) plus the `apple-touch-icon` in
`familymap/template.html`. No service worker (Chrome no longer needs one to install).

What browsers allow (checked 10 Dec 2026, re-check before changing):

| Browser | What the page does |
|---|---|
| Chrome, Samsung Internet, Edge on Android | Waits for `beforeinstallprompt`, then shows a small card with **Install**. One tap opens the browser's own install sheet. |
| Safari on iPhone/iPad | No website can add itself. The card says **Show me how** and opens a short guide with an arrow at the browser's button. iOS 27: ☰ (bottom left) → Share → scroll to Add to Home Screen → Add. iOS 26: ⋯ (bottom right) → Share → scroll to Add to Home Screen → Add. Menu names follow Apple's iPhone User Guide in both languages (Vietnamese: Chia sẻ, Thêm vào Màn hình chính, Thêm). Older: Share → Add to Home Screen → Add. The version comes from `Version/NN` in the user agent. |
| Chrome on iPhone | Same guide, pointing at the Share button at the top left of the address bar (Chrome moved it there, seen 11 Dec 2026). |
| Other iPhone browsers and in-app browsers (Facebook, Zalo…) | "Open the page in Safari" with a copy-link button. |
| Firefox on Android, laptops | Nothing shown. |

- The card shows on the first two visits only (Safari can't tell the page is already on the home screen), and not again once it is closed, used or installed (`localStorage` `lwr-a2hs`). A quiet link in the
  footer stays so people can find the guide again. Nothing shows when the page already runs from the home screen.
- Preview any version on any device with `?a2hs=safari`, `safari26`, `safari27`, `chrome`, `other` or `android`.
- All text goes through `U()` and needs Vietnamese like the rest of the page.
- Chrome 158's `navigator.install()` is desktop only so far and Safari has declined it; a configuration-profile web clip
  was ruled out (Settings, passcode, "not signed" warning).
