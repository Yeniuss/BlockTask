#!/usr/bin/env python3
"""Headless smoke tests. Run: python3 tests/smoke.py   (needs: pip install playwright && playwright install chromium)"""
import html, json, pathlib, sys, datetime as dt
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCKED = (ROOT / "dist/blocks.html").as_uri()
failures = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  {detail}" if detail and not ok else ""))
    if not ok: failures.append(name)

def add(pg, title, size=1):
    pg.fill("#name", title); pg.click(f".sizes button:nth-child({size})"); pg.click(".add"); pg.wait_for_timeout(350)
def hold_clear(pg):
    pg.hover(".blk"); pg.mouse.down(); pg.wait_for_timeout(800); pg.mouse.up(); pg.wait_for_timeout(1300)

with sync_playwright() as p:
    b = p.chromium.launch()

    # 1. core flow
    pg = b.new_page(viewport={"width": 390, "height": 844}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(LOCKED)
    check("opens on Today", pg.inner_text("#title") == "Today")
    check("tab order Today then Tomorrow", [x.inner_text() for x in pg.query_selector_all(".tabs button")] == ["Today", "Tomorrow"])
    add(pg, "Call Mum's doctor", 2)
    check("apostrophe title renders", "Call Mum's doctor" in pg.inner_text(".blk"))
    check("count shows 0 of 2", pg.inner_text("#count").strip() == "0 of 2 blocks cleared")
    hold_clear(pg)
    check("hold clears and awards stars", pg.inner_text("#wk2") == "2")
    pg.click("[data-del]"); pg.wait_for_timeout(300)
    check("Remove deletes task and its stars", pg.inner_text("#wk2") == "0" and pg.inner_text("#count").strip() == "0 of 0 blocks cleared")
    pg.reload(); pg.wait_for_timeout(300)
    check("state survives reload", pg.inner_text("#wk2") == "0")
    check("no page errors", not errs, errs)
    pg.close()

    # 2. chat-preview sandbox: no allow-forms, no storage
    prev = (ROOT / "dist/blocks-preview.html").read_text(encoding="utf-8")
    pg = b.new_page(viewport={"width": 500, "height": 900})
    pg.set_content(f'<iframe id="f" style="width:420px;height:800px" sandbox="allow-scripts" srcdoc="{html.escape(prev, quote=True)}"></iframe>')
    pg.wait_for_timeout(400); fr = pg.frame_locator("#f")
    fr.locator("#name").fill("Via button"); fr.locator(".add").click(); pg.wait_for_timeout(300)
    fr.locator("#name").fill("Via enter"); fr.locator("#name").press("Enter"); pg.wait_for_timeout(300)
    check("sandboxed preview: add via button and Enter", fr.locator(".blk").count() == 2)
    pg.close()

    # 3. midnight carry-over
    seed = [{"id": "a1", "title": "overdue", "size": 1, "day": "2026-11-30", "done": False},
            {"id": "b1", "title": "finished", "size": 1, "day": "2026-11-30", "done": True},
            {"id": "d1", "title": "tomorrow", "size": 1, "day": "2026-12-02", "done": False}]
    ctx = b.new_context(timezone_id="UTC", viewport={"width": 400, "height": 900}); pg = ctx.new_page()
    pg.add_init_script("if(!localStorage.getItem('blocks:v2'))localStorage.setItem('blocks:v2',%s)" % json.dumps(json.dumps(seed)))
    pg.clock.install(time=dt.datetime(2026, 12, 1, 23, 59, 30, tzinfo=dt.timezone.utc)); pg.goto(LOCKED)
    pg.clock.run_for(60000); pg.wait_for_timeout(300)
    names = [x.inner_text().strip() for x in pg.query_selector_all(".blk")]
    check("midnight carries unfinished tasks to new Today", names == ["overdue", "tomorrow"], names)
    ctx.close()

    # 4. responsive layout
    for w, h, cols in [(390, 844, "4"), (1280, 800, "5"), (1920, 1080, "6")]:
        pg = b.new_page(viewport={"width": w, "height": h}); pg.goto(LOCKED)
        for i in range(5): add(pg, f"T{i}", 1 + i % 4)
        got = pg.evaluate("getComputedStyle(document.querySelector('.grid')).getPropertyValue('--cols').trim()")
        over = pg.evaluate("document.documentElement.scrollWidth>document.documentElement.clientWidth")
        check(f"{w}x{h}: {cols} columns, no sideways scroll", got == cols and not over, f"cols={got} overflow={over}")
        pg.close()
    b.close()

print("\nALL PASSED" if not failures else f"\n{len(failures)} FAILED: {failures}")
sys.exit(1 if failures else 0)
