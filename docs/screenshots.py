#!/usr/bin/env python3
"""Regenerate the README screenshots in docs/screenshots/ from dist/blocks.html.

Run: python3 build.py && python3 docs/screenshots.py   (needs Playwright for Python, as for the tests)
Uses sample data and a fixed date. The add box placeholder is a random affirmation, so it differs between runs.
"""
import json, pathlib, datetime as dt
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
URL = (ROOT / "dist/blocks.html").as_uri()
OUT = ROOT / "docs/screenshots"
NOW = dt.datetime(2026, 12, 2, 9, 30, tzinfo=dt.timezone.utc)  # a Wednesday

TODAY, TOM = "2026-12-02", "2026-12-03"
open_today = [("Email the landlord", 2), ("Book dentist", 1), ("Clean the kitchen", 4), ("Pay electricity bill", 1),
              ("Plan weekend food shop", 3), ("Water plants", 1)]
cleared = [("Laundry", 3, "2026-11-30"), ("Call Mum", 1, "2026-11-30"), ("Tidy desk", 2, "2026-12-01"),
           ("Walk the dog", 1, "2026-12-01"), ("Reply to school email", 2, TODAY), ("Take out bins", 1, TODAY)]
tasks, stars = [], []
for i, (t, n) in enumerate(open_today):
    tasks.append({"id": f"o{i}", "title": t, "size": n, "day": TODAY, "done": False})
tasks.append({"id": "t0", "title": "Renew car rego", "size": 2, "day": TOM, "done": False})
for i, (t, n, d) in enumerate(cleared):
    tasks.append({"id": f"c{i}", "title": t, "size": n, "day": d, "done": True})
    stars.append({"id": f"c{i}", "d": d, "n": n})
rewards = {
    "custom": [{"id": "craft", "l": "Craft afternoon", "e": "🎨", "t": "small"}],
    "alloc": {"c2": "craft", "c3": "craft"},
    "spent": ["c0", "c1"], "bank": 0, "bankAlloc": {},
    "claims": [{"id": "v1", "r": "treat", "l": "Treat", "e": "🍦", "c": 4, "d": "2026-11-30", "n": 4,
                "tasks": [{"t": "Laundry", "n": 3}, {"t": "Call Mum", "n": 1}]}],
}
DATA = {"blocks:prefs:v1": json.dumps({"skipped": True}), "blocks:v2": json.dumps(tasks), "blocks:stars:v1": json.dumps(stars), "blocks:rewards:v1": json.dumps(rewards)}

def page(b, scheme="light", **vp):
    ctx = b.new_context(timezone_id="UTC", color_scheme=scheme, device_scale_factor=2, **vp)
    ctx.clock.install(time=NOW)
    sp = ctx.new_page(); sp.goto(URL)
    sp.evaluate("d => { for (const k in d) localStorage.setItem(k, d[k]) }", DATA); sp.wait_for_timeout(500); sp.close()
    pg = ctx.new_page(); pg.goto(URL); pg.wait_for_timeout(400)
    return ctx, pg

OUT.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch()
    phone = {"viewport": {"width": 390, "height": 844}}

    ctx, pg = page(b, **phone); pg.screenshot(path=OUT / "today.png"); ctx.close()
    ctx, pg = page(b, "dark", **phone); pg.screenshot(path=OUT / "today-dark.png"); ctx.close()

    ctx, pg = page(b, **phone)
    pg.click("#starBtn"); pg.click("[data-tier-btn='small']"); pg.click("[data-reward='craft'] [data-pick]"); pg.wait_for_timeout(200)
    pg.evaluate("window.scrollTo(0, 0)"); pg.wait_for_timeout(100); pg.screenshot(path=OUT / "stars.png")
    pg.click("[data-reward='craft'] [data-pick]"); pg.click("#vList button"); pg.wait_for_timeout(300)
    pg.screenshot(path=OUT / "voucher.png"); ctx.close()

    ctx = b.new_context(color_scheme="light", device_scale_factor=2, viewport={"width": 390, "height": 844})
    pg = ctx.new_page(); pg.goto(URL); pg.wait_for_timeout(300)
    pg.click("[data-opt='nature']"); pg.click("[data-opt='cosy']"); pg.click("[data-opt='free']")
    pg.screenshot(path=OUT / "setup.png"); ctx.close()

    ctx, pg = page(b, viewport={"width": 1280, "height": 800})
    pg.screenshot(path=OUT / "tablet.png"); ctx.close()
    b.close()
print("wrote", ", ".join(sorted(x.name for x in OUT.glob("*.png"))))
