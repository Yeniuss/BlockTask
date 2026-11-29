#!/usr/bin/env python3
"""Headless smoke tests. Run: python3 tests/smoke.py

Needs Playwright for Python (pip install playwright && playwright install chromium).
If a Chromium for Playwright is already installed (e.g. a cloud session), skip
`playwright install` and pip-install the Playwright version that matches it instead."""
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

    # 5. starting markup, Undo, tap, slide-off, affirmations
    check("title markup starts as Today", '<h1 id="title">Today</h1>' in (ROOT / "src/blocks.html").read_text(encoding="utf-8"))
    pg = b.new_page(viewport={"width": 390, "height": 844}); pg.goto(LOCKED)
    add(pg, "Tap me", 1)
    pg.click(".blk"); pg.wait_for_timeout(900)
    check("a tap does nothing", pg.locator(".blk").count() == 1 and pg.inner_text("#wk2") == "0")
    box = pg.locator(".blk").bounding_box()
    pg.mouse.move(box["x"] + 5, box["y"] + 5); pg.mouse.down()
    pg.mouse.move(box["x"] + box["width"] + 30, box["y"] + 5); pg.wait_for_timeout(900); pg.mouse.up(); pg.wait_for_timeout(1300)
    check("sliding off a block cancels the hold", pg.locator(".blk").count() == 1 and pg.inner_text("#wk2") == "0")
    hold_clear(pg)
    aff = pg.get_attribute("#name", "placeholder")
    pg.click("[data-undo]"); pg.wait_for_timeout(700)
    check("Undo restores block and takes stars back", pg.locator(".blk").count() == 1 and pg.inner_text("#wk2") == "0")
    pg.click("#tTom"); pg.wait_for_timeout(200); pg.click("#tToday"); pg.wait_for_timeout(700)
    check("affirmation unchanged by Undo or tab switch", pg.get_attribute("#name", "placeholder") == aff)
    add(pg, "Another", 1); pg.wait_for_timeout(700)
    check("affirmation changes when a task is added", pg.get_attribute("#name", "placeholder") != aff)
    pg.close()

    # 6. Stars tab, Monday week start, hid:true cleanup, blocks:v1 import
    seed_t = [{"id": "h1", "title": "hidden", "size": 1, "day": "2026-11-30", "done": True, "hid": True},
              {"id": "v1", "title": "from v1", "size": 1, "day": "2026-12-02", "done": False}]
    seed_s = [{"id": "m1", "d": "2026-11-30", "n": 2}, {"id": "s1", "d": "2026-11-29", "n": 3}, {"id": "h1", "d": "2026-11-30", "n": 1}]
    ctx = b.new_context(timezone_id="UTC", viewport={"width": 400, "height": 900}); pg = ctx.new_page()
    pg.add_init_script("if(!sessionStorage.getItem('seeded')){sessionStorage.setItem('seeded',1);localStorage.setItem('blocks:v1',%s);localStorage.setItem('blocks:stars:v1',%s)}"
                       % (json.dumps(json.dumps(seed_t)), json.dumps(json.dumps(seed_s))))
    pg.clock.install(time=dt.datetime(2026, 12, 2, 12, 0, tzinfo=dt.timezone.utc)); pg.goto(LOCKED); pg.wait_for_timeout(300)
    check("tasks imported from blocks:v1", [x.inner_text().strip() for x in pg.query_selector_all(".blk")] == ["from v1"])
    pg.click("#starBtn"); pg.wait_for_timeout(200)
    days = [x.inner_text().split() for x in pg.query_selector_all("#days .dy")]
    check("Stars tab opens", pg.is_visible("#starsView") and not pg.is_visible("#planner"))
    check("week starts Monday and counts only this week", days[0] == ["Mo", "★", "2"] and pg.inner_text("#wk") == "2", days)
    check("previous week shown as first earlier chip", "★ 3" in pg.inner_text("#past .chip:first-child"))
    stored = pg.evaluate("[localStorage.getItem('blocks:v2'),localStorage.getItem('blocks:stars:v1')]")
    check("hid:true tasks and their stars are deleted on load", "h1" not in stored[0] and "h1" not in stored[1])
    pg.click("#backBtn"); pg.wait_for_timeout(200)
    check("Tasks button returns to planner", pg.is_visible("#planner"))
    ctx.close()

    # 7. chime order: shuffled, all six before repeats, never back to back
    CH = [[1046.5, 1318.5, 1568], [784, 987.8, 1174.7, 1568], [1046.5, 1568], [1046.5, 1174.7, 1318.5, 1568, 1760],
          [1318.5, 1568, 1318.5, 2093], [1046.5, 1318.5, 1568, 1975.5]]
    fake = """window.__ch=[];var P=function(v){return{value:v,setValueAtTime:function(){},exponentialRampToValueAtTime:function(){}}};
    window.AudioContext=function(){this.state='running';this.destination={};this.t=0};
    Object.defineProperty(AudioContext.prototype,'currentTime',{get:function(){window.__ch.push([]);return this.t+=10}});
    AudioContext.prototype.resume=function(){};
    AudioContext.prototype.createGain=function(){return{gain:P(1),connect:function(){}}};
    AudioContext.prototype.createOscillator=function(){var o={frequency:P(0),connect:function(){},stop:function(){}};
      o.start=function(){window.__ch[window.__ch.length-1].push(o.frequency.value)};return o};"""
    ctx = b.new_context(reduced_motion="reduce", viewport={"width": 400, "height": 900}); pg = ctx.new_page()
    pg.add_init_script(fake); pg.goto(LOCKED)
    for i in range(14):
        add(pg, f"C{i}", 1); hold_clear(pg)
    seq = [CH.index([round(f, 1) for f in c[0::3]]) if [round(f, 1) for f in c[0::3]] in CH else -1 for c in pg.evaluate("window.__ch")]
    check("14 chimes played, all known sequences", len(seq) == 14 and -1 not in seq, seq)
    check("each deck of 6 plays every chime once", sorted(seq[0:6]) == list(range(6)) and sorted(seq[6:12]) == list(range(6)), seq)
    check("no back-to-back chime repeat", all(a != c for a, c in zip(seq, seq[1:])), seq)
    ctx.close()
    b.close()

print("\nALL PASSED" if not failures else f"\n{len(failures)} FAILED: {failures}")
sys.exit(1 if failures else 0)
