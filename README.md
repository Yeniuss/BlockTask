# Blocks

Offline task-block planner. See CLAUDE.md for the details.

    python3 build.py            # writes dist/
    python3 tests/smoke.py      # needs: pip install playwright && playwright install chromium

If a Chromium for Playwright is already installed, skip `playwright install` and pip-install the Playwright version that matches it.

Open `dist/blocks.html` in a browser to try it.
