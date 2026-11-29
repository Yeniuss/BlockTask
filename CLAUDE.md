# Blocks: task-blocks app

A single-file HTML app. You add tasks, pick a size (1-4 blocks), and each task becomes a block on a grid. Hold a block to clear it, which plays a chime and earns gold stars (1 per block). Stars are tracked weekly. Runs as a Home Assistant dashboard page (iframe card on Android), fully offline.

## Files
- `src/blocks.html` is the ONLY file to edit. It holds all HTML, CSS and JS and includes the CSP meta tag.
- `build.py` writes `dist/blocks.html` (locked, for Home Assistant) and `dist/blocks-preview.html` (same, CSP tag removed, for chat or artifact previews). Never edit `dist/` by hand.
- `docs/screenshots.py` regenerates the README screenshots in `docs/screenshots/` from sample data. Rerun it after visible UI changes.
- `tests/smoke.py` runs headless Chromium checks. Run `python3 build.py && python3 tests/smoke.py` after every change; add a check for any new behaviour. The tests need Playwright for Python; where a Chromium for Playwright is already installed (cloud sessions), pip-install the matching Playwright version instead of running `playwright install`.

## Hard rules
- No external communication of any kind: no URLs, fetch/XHR/WebSocket, external fonts, scripts, images or `<link href>`. Use system fonts. `build.py` fails if one appears. The CSP meta tag in the source must stay.
- No `<form>` elements. The chat preview sandbox blocks form submission, so adding is done by a button plus an Enter-key handler.
- Escape all user text with `esc()` (it also escapes `'`), including inside attributes. Validate everything read from localStorage on load.
- Keep it one file with no build tooling or dependencies.

## Behaviour decisions
- Adding a task whose name matches an unfinished task (ignoring case and extra spaces) on either day is blocked with a message naming the day, plus an "Add anyway" link. Cleared tasks with the same name don't block it.
- Opens on Today. Tabs are Today (left) and Tomorrow (right). New tasks go on whichever day is being viewed.
- Unfinished tasks carry over to the new Today at midnight (checked on load, every 60s and on tab focus).
- Hold to clear takes 600ms. A tap does nothing. Moving the pointer off the block cancels the hold. The clear animation has a 900ms fallback timer so it cannot lock.
- Stars go to the day the task is cleared, not the day it was planned. Undo takes the stars back. Remove (from the Cleared list) deletes the task and its stars. Tasks that older versions only hid (`hid:true`) are deleted on load.
- Stars stack: the star counter top right shows every star not yet spent, across all weeks, and drops only when a reward is unlocked. It opens the Stars tab. Weeks start Monday, and the weekly view shows stars earned (this week by day plus the previous 4 weeks, then Rewards).
- Rewards (in `REWARDS`, listed cheapest first): 20 built-ins. Small: 🍦 Treat 4, 🍫 Favourite snack 5, ☕ Fancy coffee 6, 📺 Guilt-free episode 8, 🛁 Long bath 10, 🎮 Hour of games 12. Medium: 🧁 Bakery trip 30, 🍕 Takeaway night 40, 🎬 Movie night 50, 😴 Sleep-in 60, 📚 New book 70. Big: 🎳 Bowling or mini golf 120, 🍽️ Dinner out 150, 💆 Massage 200, 🛍️ Wishlist item 250, 🌳 Day trip 300. Stretch: 🎟️ Concert or show 450, 🦁 Zoo visit 500, 🎢 Theme park day 600, 🏕️ Weekend away 1000. Values assume roughly 60 to 80 stars a week. On screen the rewards are grouped into collapsible tiers (`TIERS`: Small up to 20 stars, Medium up to 99, Big up to 399, Stretch above), plus "Your rewards" for custom ones. Each tier header shows its reward count, its star range, and how many rewards are in progress or ready to unlock. Small and Your rewards start open, and so does any tier holding a reward with stars allocated, an open picker or a just-unlocked note. The rest start collapsed. Tapping a header toggles it, and the choice lasts until the page reloads. Custom reward cards carry `data-custom`. Each reward has an emoji (`e`), drawn with the system emoji font. To fill a reward you allocate cleared tasks to it, and each task brings its star value. A task can be allocated to one reward at a time, and allocations are saved, so big rewards build up over time. Unlock appears once the allocated stars reach the cost, and unlocking spends them. Any stars over the cost go into the 🏦 Star bank (`bank`), shown at the top of Rewards and counted in the balance. In a reward's picker the Star bank adds only what that reward still needs (`bankAlloc`), so it never overflows, and ✕ puts those stars back. Older saves with per-reward spare items (`credit`) are moved into the bank on load. Rewards can be unlocked any number of times, and each unlock makes a voucher. Spent tasks show "Spent" instead of Undo in the Cleared list. Undo or Remove of an allocated task whose reward isn't unlocked yet takes it off the reward. Spending does not change the weekly star counts, which show stars earned.
- Custom rewards: added on the Stars screen with a name (up to 40 characters), an optional emoji (default 🎁) and a star value (whole number, 1 to 99999), at most 50. Only custom rewards can be removed, which takes two taps and releases their allocated tasks. Built-in rewards can't be removed.
- Vouchers: every unlock saves a snapshot (reward name, emoji, star value, date and the tasks with their stars), so vouchers still work after a reward or task is removed. The Vouchers list and the "Open voucher" link after unlocking open a voucher card. Share saves a JPG of the voucher (drawn on a canvas, downloaded through a `data:` link named `voucher-<reward>-<date>.jpg`). After saving, the card is replaced by the JPG as an image, so it can be pressed and held to save it where downloads are blocked (e.g. the Home Assistant iframe). Reopening shows the card again. Once shared, the voucher is marked Claimed (`shared`, `sd`): Share is hidden and it can't be shared again. "Unlocked" means a reward was paid for with stars, and "Claimed" means its voucher has been shared.
- Six synthesized chimes (Web Audio, no files) play in shuffled order with no repeats until all have played and no back-to-back repeat across reshuffles. Affirmations (15) are shown as the add box placeholder and change only when a task is added or cleared.
- Block text: if a word is too wide for its block, the block's text shrinks 1px at a time (down to 0.6875rem) until every word fits. Only a word too long even at that size breaks mid-word. This reruns on render, resize and when returning from the Stars tab.
- Counts always use the right singular or plural ("1 star", "2 stars", "1 of 1 block cleared"). Use `plw(n, word)` or `pl(n)` for any new count. The smoke test scans every screen's text for mistakes.
- Layout is fluid: lengths are in rem, root font size is `clamp(16px, 12px + .9vmin, 26px)`. Landscape at 900px or wider uses two columns (grid left, add box and Cleared list right) with 5 columns, and 6 at 1400px or wider. Phones use 4 columns.
- localStorage keys: `blocks:v2` (tasks), `blocks:stars:v1` (stars), `blocks:rewards:v1` (allocations, spent task ids, claims with voucher snapshots, custom rewards, star bank). If `blocks:v2` is empty, tasks are imported from the older `blocks:v1` key.

## Deploying to Home Assistant
Copy `dist/blocks.html` to `/config/www/`. The dashboard is an iframe card with `url: /local/blocks.html?v=N`. Bump `N` on every update, because the Android app caches hard. Settings > Companion App > Troubleshooting > Reset frontend cache also works. Never clear the app's data, as that also wipes saved tasks.

## Known limits
- Data is per browser or device and is not shared between phone and tablet.
- Chat preview cannot store data, so tasks reset on close. That is expected.
- Chimes have not been verified by ear. Only the note sequences are tested.
- The Android and iPhone wrappers were dropped. HTML only.
