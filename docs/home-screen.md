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

## Keeping the installed app current

An installed app (Chrome or Edge "Install", or an iPhone home-screen app) is rarely reloaded: reopening it brings back the
page it already had, with that day's feed baked into `index.html`, so new photos didn't show until someone reloaded by hand
(Matt, 14 Dec 2026). The server side was fine (`/` is `no-cache`; the service worker caches nothing).

- Every build writes `site/v.json` (`{"v": <12-hex hash of template + page data>}`, served `no-store`) and puts the same
  value in the page as `D.ver`.
- The page fetches `/v.json` when it comes back into view (`visibilitychange`, `focus`, back from the bfcache, back online;
  at most every 30 s) and every 10 min while it is on screen. A different value means a newer build is live: it reloads.
- It never reloads while the full-screen viewer is open or a text box has focus; it waits and reloads once they're closed.
- Tapping a new-photo notification focuses the open app, which triggers the same check.
- Test: `tests/layout/stays-current.test.cjs`.
