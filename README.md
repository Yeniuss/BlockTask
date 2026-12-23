# Blocks

A task planner where every task is a block. Pick a size from 1 to 4 blocks, then press and hold a block to clear it, hear a chime and earn gold stars. Spend the stars on rewards. It's a single HTML file that works fully offline, built to run as a Home Assistant dashboard page on a phone or tablet.

<p>
  <img src="docs/screenshots/today.png" alt="Today view on a phone, with task blocks of different sizes" width="260">
  <img src="docs/screenshots/today-dark.png" alt="The same view in dark mode" width="260">
  <img src="docs/screenshots/setup.png" alt="First-open questions: what helps you recharge, how big rewards should be, and a typical day" width="260">
  <img src="docs/screenshots/voucher.png" alt="A reward voucher for a Treat, listing the tasks that earned it" width="260">
</p>

<img src="docs/screenshots/tablet.png" alt="Tablet landscape layout, with the grid on the left and the add box and Cleared list on the right" width="790">

## Features

- **Today and Tomorrow.** Add tasks to either day. Unfinished tasks carry over to the new Today at midnight.
- **Sized blocks.** Small, Medium, Large or Huge (1 to 4 blocks). The grid packs them tightly.
- **Press and hold to clear.** Hold a block for 0.6 seconds to clear it. A tap does nothing, and sliding your finger off a block cancels. Clearing plays one of six chimes and shows an affirmation.
- **Duplicate check.** Adding a task that matches an unfinished one is blocked, with an "Add anyway" link.
- **Gold stars.** One star per block, given to the day you clear the task. The counter at the top right shows every star you haven't spent. The Stars screen shows this week day by day, plus the previous four weeks.
- **Tailored rewards.** The first time you open it, three quick questions (what helps you recharge, how big rewards should be, and how busy a typical day is) pick rewards that suit you from a library of 65 and set prices to match your pace. Answers stay on the device, and "Tailor my rewards" on the Stars screen changes them any time.
- **Rewards.** Grouped into collapsible tiers (Small, Medium, Big, Stretch), from 🫖 Tea and a quiet moment and 🍦 Treat up to 🐠 Aquarium visit, 🏕️ Weekend away and 🎈 Hot-air balloon ride. A tier opens by itself when you're working towards a reward in it. Add your own rewards with any name and emoji: pick a tier and it costs that tier's typical (median) value. Put cleared tasks towards a reward, then unlock it once it's full; rewards can be unlocked again and again. Remove any reward you don't want, and show hidden ones again later.
- **🏦 Star bank.** Stars over a reward's cost go into the bank, ready to put towards any reward.
- **Vouchers.** Every unlock makes a voucher showing the reward, its star value and the tasks that earned it. It opens as soon as you unlock the reward, and its Share button saves it as a JPG to send on. A shared voucher is marked Claimed.
- **🔥 Daily streak.** Days in a row with at least one block cleared, always shown next to the star counter, with your best run on the Stars screen.
- **🏔️ Monthly stretch task.** One big task a month, shown under your blocks. Mark it done (two taps) for a big bonus in the Star bank (100 stars at the usual pace). Then the next one opens on the 1st.
- **Backup and restore.** Save everything to one file (or copy it as text) and restore it on another device or address.
- **Fits any screen.** Four columns on phones. In landscape on screens 900px or wider, a two-column layout with five columns of blocks, or six at 1400px or wider. Light and dark mode follow the system.
- **Offline and private.** No network requests, fonts or images are loaded from anywhere. Data stays in the browser's local storage.

<details>
<summary>Stars screen</summary>
<img src="docs/screenshots/stars.png" alt="Stars screen with the weekly chart, star bank and the start of the rewards list" width="300">
</details>

## Install as an app

The repository's GitHub Pages site is the app: open https://yeniuss.github.io/BlockTask/ in Chrome on Android and choose **Install app** (or menu > **Add to Home screen** > **Install**). It opens full screen from its own icon and works with no connection once it has loaded once. Each open with a connection picks up the latest version.

Tasks and stars are kept per address, so the Pages app starts empty even if you've used Blocks in Home Assistant. To move them across, use **Save backup file** on the Stars screen in Home Assistant, then **Restore from file** in the app.

## Install on Home Assistant

1. Copy `dist/blocks.html` to `/config/www/` on your Home Assistant server.
2. Add a Webpage (iframe) card to a dashboard with `url: /local/blocks.html?v=1`.
3. After every update, copy the file again and bump the number (`?v=2`, `?v=3` and so on). The Android app caches hard. Settings > Companion App > Troubleshooting > Reset frontend cache also works.

Don't clear the Home Assistant app's data, as that also deletes your saved tasks and stars. Data is kept per device, so a phone and a tablet each have their own tasks.

To try it without Home Assistant, open `dist/blocks.html` in any browser.

## Development

All the code lives in `src/blocks.html`. Don't edit `dist/` by hand. After every change:

```bash
python3 build.py && python3 tests/smoke.py
```

- `build.py` writes `dist/blocks.html` (for Home Assistant, with a strict Content Security Policy) and `dist/blocks-preview.html` (the same file without the policy, for chat or artifact previews). It also writes `index.html` and the icons for GitHub Pages (the same app plus a manifest link and service worker registration). It fails if any external reference appears in the app itself. `manifest.webmanifest` and `sw.js` are edited by hand.
- `tests/smoke.py` runs headless Chromium checks of the app's behaviour. It needs Playwright for Python: `pip install playwright && playwright install chromium`. If a Chromium for Playwright is already installed, skip `playwright install` and pip-install the Playwright version that matches it.
- `docs/screenshots.py` regenerates the screenshots above from sample data: `python3 build.py && python3 docs/screenshots.py`.

See [CLAUDE.md](CLAUDE.md) for the full behaviour rules and design decisions.

## License

Public domain ([The Unlicense](LICENSE)).
