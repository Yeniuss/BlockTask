# Blocks: task-blocks app

A single-file HTML app. You add tasks, pick a size (1-4 blocks), and each task becomes a block on a grid. Hold a block to clear it, which plays a chime and earns gold stars (1 per block). Stars are tracked weekly. Runs as a Home Assistant dashboard page (iframe card on Android), fully offline.

## Files
- `src/blocks.html` is the ONLY file to edit. It holds all HTML, CSS and JS and includes the CSP meta tag.
- `build.py` writes `dist/blocks.html` (locked, for Home Assistant) and `dist/blocks-preview.html` (same, CSP tag removed, for chat or artifact previews). Never edit `dist/` by hand.
- `tests/smoke.py` runs headless Chromium checks. Run `python3 build.py && python3 tests/smoke.py` after every change; add a check for any new behaviour. The tests need Playwright for Python; where a Chromium for Playwright is already installed (cloud sessions), pip-install the matching Playwright version instead of running `playwright install`.

## Hard rules
- No external communication of any kind: no URLs, fetch/XHR/WebSocket, external fonts, scripts, images or `<link href>`. Use system fonts. `build.py` fails if one appears. The CSP meta tag in the source must stay.
- No `<form>` elements. The chat preview sandbox blocks form submission, so adding is done by a button plus an Enter-key handler.
- Escape all user text with `esc()` (it also escapes `'`), including inside attributes. Validate everything read from localStorage on load.
- Keep it one file with no build tooling or dependencies.

## Behaviour decisions
- Opens on Today. Tabs are Today (left) and Tomorrow (right). New tasks go on whichever day is being viewed.
- Unfinished tasks carry over to the new Today at midnight (checked on load, every 60s and on tab focus).
- Hold to clear takes 600ms. A tap does nothing. Moving the pointer off the block cancels the hold. The clear animation has a 900ms fallback timer so it cannot lock.
- Stars go to the day the task is cleared, not the day it was planned. Undo takes the stars back. Remove (from the Cleared list) deletes the task and its stars. Tasks that older versions only hid (`hid:true`) are deleted on load.
- Stars stack: the star counter top right shows every star not yet spent, across all weeks, and drops only when a reward is unlocked. It opens the Stars tab. Weeks start Monday, and the weekly view shows stars earned (this week by day plus the previous 4 weeks, then Rewards).
- Rewards (in `REWARDS`): 🍦 Treat costs 4 stars, 🦁 Zoo visit 500. Each reward has an emoji (`e`), drawn with the system emoji font. To fill a reward you allocate cleared tasks to it, and each task brings its star value. A task can be allocated to one reward at a time, and allocations are saved, so big rewards build up over time. Unlock appears once the allocated stars reach the cost, and unlocking spends all of them, including any extra (the app warns first). Rewards can be unlocked any number of times, and each unlock makes a voucher. Spent tasks show "Spent" instead of Undo in the Cleared list. Undo or Remove of an allocated task whose reward isn't unlocked yet takes it off the reward. Spending does not change the weekly star counts, which show stars earned.
- Custom rewards: added on the Stars screen with a name (up to 40 characters), an optional emoji (default 🎁) and a star value (whole number, 1 to 99999), at most 50. Only custom rewards can be removed, which takes two taps and releases their allocated tasks. The built-in Treat and Zoo visit stay.
- Vouchers: every unlock saves a snapshot (reward name, emoji, star value, date and the tasks with their stars), so vouchers still work after a reward or task is removed. The Vouchers list and the "Open voucher" link after unlocking open a voucher card. Share saves a JPG of the voucher (drawn on a canvas, downloaded through a `data:` link named `voucher-<reward>-<date>.jpg`). Once shared, the voucher is marked Claimed (`shared`, `sd`): Share is hidden and it can't be shared again. "Unlocked" means a reward was paid for with stars, and "Claimed" means its voucher has been shared.
- Six synthesized chimes (Web Audio, no files) play in shuffled order with no repeats until all have played and no back-to-back repeat across reshuffles. Affirmations (15) are shown as the add box placeholder and change only when a task is added or cleared.
- Layout is fluid: lengths are in rem, root font size is `clamp(16px, 12px + .9vmin, 26px)`. Landscape at 900px or wider uses two columns (grid left, add box and Cleared list right) with 5 columns, and 6 at 1400px or wider. Phones use 4 columns.
- localStorage keys: `blocks:v2` (tasks), `blocks:stars:v1` (stars), `blocks:rewards:v1` (allocations, spent task ids, claims with voucher snapshots, custom rewards). If `blocks:v2` is empty, tasks are imported from the older `blocks:v1` key.

## Deploying to Home Assistant
Copy `dist/blocks.html` to `/config/www/`. The dashboard is an iframe card with `url: /local/blocks.html?v=N`. Bump `N` on every update, because the Android app caches hard. Settings > Companion App > Troubleshooting > Reset frontend cache also works. Never clear the app's data, as that also wipes saved tasks.

## Known limits
- Data is per browser or device and is not shared between phone and tablet.
- Chat preview cannot store data, so tasks reset on close. That is expected.
- Chimes have not been verified by ear. Only the note sequences are tested.
- The Android and iPhone wrappers were dropped. HTML only.
