#!/usr/bin/env python3
"""Headless smoke tests. Run: python3 tests/smoke.py

Needs Playwright for Python (pip install playwright && playwright install chromium).
If a Chromium for Playwright is already installed (e.g. a cloud session), skip
`playwright install` and pip-install the Playwright version that matches it instead."""
import html, json, pathlib, re, sys, datetime as dt
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCKED = (ROOT / "dist/blocks.html").as_uri()
failures = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  {detail}" if detail and not ok else ""))
    if not ok: failures.append(name)

def add(pg, title, size=1):
    pg.fill("#name", title); pg.click(f".sizes button:nth-child({size})"); pg.click("#addBtn"); pg.wait_for_timeout(350)
SPLIT_JS = """() => [...document.querySelectorAll('.blk span')].filter(s => {
  const t = s.firstChild, re = /\\S+/g; let m;
  while ((m = re.exec(t.data))) { const r = document.createRange(); r.setStart(t, m.index); r.setEnd(t, m.index + m[0].length);
    if (new Set([...r.getClientRects()].filter(x => x.width > 0).map(x => Math.round(x.top))).size > 1) return true }
  return false }).map(s => s.textContent)"""
BAD_PLURAL = re.compile(r"(?<![\d.,])\b1 (?:gold )?(?:stars|blocks|times|tasks)\b|\b(?:0|[2-9]|\d{2,}) (?:gold )?(?:star|block|time|task)\b(?! per)")
def plural_errors(pg):
    return BAD_PLURAL.findall(pg.inner_text("body"))
def unlock(pg, card):
    # Unlock the full reward in card; its voucher opens straight away, so close it.
    pg.click(card + " [data-claim]"); pg.wait_for_timeout(200)
    if pg.is_visible("#voucher"): pg.click("#vClose"); pg.wait_for_timeout(50)
def reveal(pg, sel):
    # Open the collapsed reward tier that holds sel, if it is hidden.
    if pg.locator(sel).count() and not pg.is_visible(sel):
        tid = pg.evaluate("s => { const t = document.querySelector(s).closest('.tier'); return t && t.dataset.tier }", sel)
        if tid: pg.click(f"[data-tier-btn='{tid}']"); pg.wait_for_timeout(50)
STORAGE_JS = "JSON.stringify(Object.assign({},localStorage))"
# Read-only start-up script: records the storage each load starts with, so reload() can
# tell when the test browser handed the page out-of-date storage.
BOOT = "window.__boot=(function(){try{return %s}catch(e){return null}})()" % STORAGE_JS
def reload(pg):
    # Straight after a save, the test browser can hand the reloaded page the old storage.
    # If that happens, put the expected storage back from this page and reload again.
    want = json.loads(pg.evaluate(STORAGE_JS))
    for _ in range(5):
        pg.wait_for_timeout(1000); pg.reload()
        got = pg.evaluate("window.__boot")
        if got is None or json.loads(got) == want: return
        pg.evaluate("d=>{localStorage.clear();for(var k in d)localStorage.setItem(k,d[k])}", want)
    raise RuntimeError("reload kept getting out-of-date storage")
def seed_storage(ctx, items):
    # Seed from a start-up script in the test's own page, once per tab (see SKIP_SETUP).
    # (Writing from a separate page was unreliable: storage writes reach other pages
    # asynchronously and can be lost.)
    ctx.add_init_script("if(location.protocol==='file:'&&window.name.indexOf('|seed')<0){window.name+='|seed';var d=%s;for(var k in d)localStorage.setItem(k,d[k])}"
                        % json.dumps(items))

def hold_clear(pg):
    pg.hover(".blk"); pg.mouse.down(); pg.wait_for_timeout(800); pg.mouse.up(); pg.wait_for_timeout(1300)

with sync_playwright() as p:
    b = p.chromium.launch()
    # The app asks its setup questions on first open. Most checks aren't about that,
    # so pages start with setup already skipped unless created with setup=True.
    # Start-up scripts must only touch storage on a tab's first load: touching it while a page
    # reloads can hand the reloaded page out-of-date storage. window.name marks what has run.
    SKIP_SETUP = ("if(location.protocol==='file:'&&window.name.indexOf('|sk')<0){window.name+='|sk';"
                  "try{if(!localStorage.getItem('blocks:prefs:v1'))localStorage.setItem('blocks:prefs:v1',JSON.stringify({skipped:true}))}catch(e){}}")
    _new_context, _new_page = b.new_context, b.new_page
    def new_context(*a, setup=False, **k):
        c = _new_context(*a, **k)
        if not setup: c.add_init_script(SKIP_SETUP)
        c.add_init_script(BOOT)
        return c
    def new_page(*a, setup=False, **k):
        pg_ = _new_page(*a, **k)
        if not setup: pg_.add_init_script(SKIP_SETUP)
        pg_.add_init_script(BOOT)
        return pg_
    b.new_context, b.new_page = new_context, new_page
    # Reward tiers start collapsed, so a click on something inside one opens its tier first,
    # the way a person would. Checks about tiers themselves look at visibility, not clicks.
    from playwright.sync_api import Page
    _click = Page.click
    def click(self, selector, *a, **k):
        reveal(self, selector); return _click(self, selector, *a, **k)
    Page.click = click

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
    reload(pg); pg.wait_for_timeout(300)
    check("state survives reload", pg.inner_text("#wk2") == "0")
    check("no page errors", not errs, errs)
    pg.close()

    # 2. chat-preview sandbox: no allow-forms, no storage
    prev = (ROOT / "dist/blocks-preview.html").read_text(encoding="utf-8")
    pg = b.new_page(viewport={"width": 500, "height": 900})
    pg.set_content(f'<iframe id="f" style="width:420px;height:800px" sandbox="allow-scripts" srcdoc="{html.escape(prev, quote=True)}"></iframe>')
    pg.wait_for_timeout(400); fr = pg.frame_locator("#f")
    fr.locator("#name").fill("Via button"); fr.locator("#addBtn").click(); pg.wait_for_timeout(300)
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
    check("star counter keeps stacking across weeks", pg.inner_text("#wk2") == "5" and pg.inner_text("#wk") == "2")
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

    # 8. rewards: allocate cleared tasks' stars, claim, spent, persistence
    seed_t = [{"id": "r3", "title": "Big one", "size": 3, "day": "2026-12-02", "done": True},
              {"id": "r2", "title": "Mid one", "size": 2, "day": "2026-12-02", "done": True},
              {"id": "r1", "title": "Small one", "size": 1, "day": "2026-12-02", "done": True}]
    seed_s = [{"id": "r3", "d": "2026-12-02", "n": 3}, {"id": "r2", "d": "2026-12-02", "n": 2}, {"id": "r1", "d": "2026-12-02", "n": 1}]
    ctx = b.new_context(timezone_id="UTC", viewport={"width": 400, "height": 900})
    ctx.clock.install(time=dt.datetime(2026, 12, 2, 12, 0, tzinfo=dt.timezone.utc))
    seed_storage(ctx, {"blocks:v2": json.dumps(seed_t), "blocks:stars:v1": json.dumps(seed_s)})
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(LOCKED); pg.wait_for_timeout(300)
    pg.click("#starBtn"); pg.wait_for_timeout(200)
    T, Z = "[data-reward='treat']", "[data-reward='zoo']"
    reveal(pg, Z)
    check("rewards list Treat (4) and Zoo visit (500)", "Treat" in pg.inner_text(T) and "0 / 4" in pg.inner_text(T) and "Zoo visit" in pg.inner_text(Z) and "0 / 500" in pg.inner_text(Z))
    check("rewards show emojis", "🍦" in pg.inner_text(T) and "🦁" in pg.inner_text(Z))
    costs = pg.evaluate("[...document.querySelectorAll('.rw[data-reward]:not([data-custom]) .sh > span')].map(e => +e.textContent.split('/')[1])")
    check("28 built-in rewards, cheapest first", len(costs) == 28 and costs == sorted(costs) and costs[0] == 4 and costs[-1] == 1000, costs)
    check("stars to spend shown", pg.inner_text("#spend") == "6 stars to spend")
    pg.click(T + " [data-pick]"); pg.click(T + " [data-alloc='r3']"); pg.wait_for_timeout(100)
    check("allocating a task adds its stars", "3 / 4" in pg.inner_text(T) and pg.locator(T + " [data-claim]").count() == 0 and pg.inner_text("#spend") == "3 stars to spend")
    reveal(pg, Z)
    pg.click(Z + " [data-pick]")
    check("allocated task not offered to another reward", pg.locator(Z + " [data-alloc='r3']").count() == 0 and pg.locator(Z + " [data-alloc='r2']").count() == 1)
    pg.click(Z + " [data-pick]"); pg.click(T + " [data-pick]"); pg.click(T + " [data-alloc='r2']"); pg.wait_for_timeout(100)
    check("full reward offers Unlock and warns about extra stars", pg.locator(T + " [data-claim]").count() == 1 and "1 star over" in pg.inner_text(T))
    pg.click(T + " [data-unalloc='r2']"); pg.wait_for_timeout(100)
    check("taking a task off a reward returns its stars", "3 / 4" in pg.inner_text(T) and pg.inner_text("#spend") == "3 stars to spend")
    pg.click(T + " [data-pick]"); pg.click(T + " [data-alloc='r1']"); pg.wait_for_timeout(100)
    unlock(pg, T)
    check("claim unlocks the reward and resets it", "Unlocked" in pg.inner_text(T) and "0 / 4" in pg.inner_text(T) and pg.inner_text("#spend") == "2 stars to spend")
    check("weekly star count unchanged by spending", pg.inner_text("#wk") == "6")
    check("star counter drops only by the stars spent", pg.inner_text("#wk2") == "2")
    pg.click("#backBtn"); pg.wait_for_timeout(200)
    check("spent tasks show Spent instead of Undo", pg.locator("[data-undo]").count() == 1 and pg.locator(".tag").count() == 2)
    reload(pg); pg.wait_for_timeout(300); pg.click("#starBtn"); pg.wait_for_timeout(200)
    check("claims persist across reload", "Unlocked 1 time" in pg.inner_text(T) and pg.inner_text("#spend") == "2 stars to spend")
    reveal(pg, Z); pg.click(Z + " [data-pick]"); pg.click(Z + " [data-alloc='r2']"); pg.click("#backBtn"); pg.wait_for_timeout(200)
    pg.click("[data-undo]"); pg.wait_for_timeout(300); pg.click("#starBtn"); pg.wait_for_timeout(200)
    reveal(pg, Z)
    check("Undo of an allocated task takes its stars off the reward", "0 / 500" in pg.inner_text(Z))
    pg.evaluate("localStorage.setItem('blocks:rewards:v1',JSON.stringify({alloc:{r1:'nope','<x>':'zoo'},spent:[1,'ok'],claims:[{r:'zoo',d:'bad',n:1}]}))")
    reload(pg); pg.wait_for_timeout(300); pg.click("#starBtn")
    reveal(pg, Z)
    check("bad rewards data is ignored on load", "0 / 500" in pg.inner_text(Z) and "Unlocked" not in pg.inner_text(Z))
    check("rewards: no page errors", not errs, errs)
    ctx.close()

    # 9. custom rewards, repeat claims, vouchers and sharing
    seed_t = [{"id": f"q{i}", "title": t, "size": z, "day": "2026-12-02", "done": True}
              for i, (t, z) in enumerate([("Wash car", 4), ("Mow lawn", 4), ("Fold <b>towels</b>", 4), ("Read 'book'", 4)])]
    seed_s = [{"id": t["id"], "d": "2026-12-02", "n": t["size"]} for t in seed_t]
    ctx = b.new_context(timezone_id="UTC", viewport={"width": 400, "height": 900})
    ctx.clock.install(time=dt.datetime(2026, 12, 2, 12, 0, tzinfo=dt.timezone.utc))
    seed_storage(ctx, {"blocks:v2": json.dumps(seed_t), "blocks:stars:v1": json.dumps(seed_s)})
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(LOCKED); pg.wait_for_timeout(300)
    pg.click("#starBtn"); pg.wait_for_timeout(200)
    pg.click("#rAdd")
    check("custom reward needs a name", pg.inner_text("#rMsg") == "Give the reward a name.")
    tiers = [" ".join(x.inner_text().split()) for x in pg.query_selector_all("#rTiers button")]
    check("tier buttons show each tier's median cost", tiers == ["Small ★ 8", "Medium ★ 38", "Big ★ 200", "Stretch ★ 625"], tiers)
    check("Small is the default tier", pg.get_attribute("[data-rtier='small']", "aria-pressed") == "true")
    pg.fill("#rName", "Movie <i>night</i>"); pg.fill("#rEmo", "🎬"); pg.press("#rName", "Enter"); pg.wait_for_timeout(100)
    check("adding confirms the tier and cost", pg.inner_text("#rMsg") == "Added Movie <i>night</i> to Small (★ 8).")
    C = ".rw[data-custom]"
    check("custom reward added with emoji, escaped name and value", pg.locator(C).count() == 1 and pg.locator(C + " .sh i").count() == 0
          and "🎬 Movie <i>night</i>" in pg.inner_text(C) and "0 / 8" in pg.inner_text(C))
    pg.fill("#rName", "Plain"); pg.click("[data-rtier='medium']"); pg.click("#rAdd"); pg.wait_for_timeout(100)
    check("custom reward costs its tier's median and sits in that tier", "0 / 38" in pg.inner_text(C + " >> nth=1")
          and pg.evaluate("document.querySelectorAll('[data-tier=medium] .rw[data-custom]').length") == 1)
    check("emoji defaults to a gift", "🎁 Plain" in pg.inner_text(C + " >> nth=1"))
    pg.click(C + " >> nth=0 >> [data-pick]"); pg.click("[data-alloc='q0']"); pg.click("[data-alloc='q1']")
    downloads = []; pg.on("download", lambda d: downloads.append(d))
    pg.click(C + " >> nth=0 >> [data-claim]"); pg.wait_for_timeout(300)
    check("unlocking opens the new voucher with a Share button", pg.is_visible("#voucher") and pg.is_visible("#vShare") and "Movie <i>night</i>" in pg.inner_text("#vTitle"))
    check("unlocking doesn't save anything by itself", not downloads)
    pg.click("#vClose"); pg.wait_for_timeout(50)
    pg.click(C + " >> nth=0 >> [data-pick]"); pg.click("[data-alloc='q2']"); pg.click("[data-alloc='q3']")
    unlock(pg, C + " >> nth=0 >>")
    check("custom reward can be claimed more than once", pg.locator("#vList button").count() == 2 and pg.is_visible("#vSec"))
    pg.click(C + " >> nth=0 >> [data-voucher]"); pg.wait_for_timeout(300)
    vt = pg.inner_text("#voucher")
    check("voucher shows reward, star value and earning tasks", pg.is_visible("#voucher") and "Movie <i>night</i>" in vt and "★ 8 stars" in vt
          and "Fold <b>towels</b>" in vt and "Read 'book'" in vt and "Wash car" not in vt, vt)
    with pg.expect_download() as dl:
        pg.click("#vShare")
    d = dl.value; data = pathlib.Path(d.path()).read_bytes()
    check("Share saves the voucher as a JPG", d.suggested_filename == "voucher-movie-i-night-i-2026-12-02.jpg" and data[:3] == b"\xff\xd8\xff" and len(data) > 20000,
          f"{d.suggested_filename} {len(data)} bytes")
    check("save is confirmed in one short line", pg.inner_text("#vMsg") == "Saved voucher-movie-i-night-i-2026-12-02.jpg for sharing.", pg.inner_text("#vMsg"))
    check("no picture or press-and-hold view after saving", pg.locator("#voucher img").count() == 0 and "press and hold" not in pg.inner_text("#voucher").lower())
    check("shared voucher becomes Claimed and can't be shared again", not pg.is_visible("#vShare") and pg.is_visible("#vDone")
          and "Claimed" in pg.inner_text("#vDone") and "Claimed" in pg.inner_text("#vList button:first-child") and "Claimed" not in pg.inner_text("#vList button:last-child"))
    pg.click("#vClose"); pg.click("#vList button:first-child"); pg.wait_for_timeout(200)
    check("reopened claimed voucher still has no Share", pg.is_visible("#voucher") and not pg.is_visible("#vShare") and pg.is_visible("#vDone"))
    pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
    check("Escape closes the voucher", not pg.is_visible("#voucher"))
    pg.click("#vList button:last-child"); pg.wait_for_timeout(200)
    check("older voucher lists its own tasks", "Wash car" in pg.inner_text("#vTasks") and "Mow lawn" in pg.inner_text("#vTasks"))
    pg.click("#vClose")
    pg.click(C + " >> nth=0 >> [data-rmr]"); pg.wait_for_timeout(100)
    check("removing a reward asks for a second tap", pg.locator(C).count() == 2 and "Tap again" in pg.inner_text(C + " >> nth=0"))
    pg.click(C + " >> nth=0 >> [data-rmr]"); pg.wait_for_timeout(100)
    check("removed reward is gone but its vouchers stay", pg.locator(C).count() == 1 and pg.locator("#vList button").count() == 2)
    reload(pg); pg.wait_for_timeout(300); pg.click("#starBtn"); pg.wait_for_timeout(200)
    check("custom rewards and vouchers persist", pg.locator(C).count() == 1 and pg.locator("#vList button").count() == 2)
    pg.click("#vList button:first-child"); pg.wait_for_timeout(200)
    check("claimed state persists across reload", not pg.is_visible("#vShare") and "Claimed" in pg.inner_text("#vDone"))
    pg.click("#vClose")
    check("vouchers: no page errors", not errs, errs)
    ctx.close()
    ctx = b.new_context(viewport={"width": 400, "height": 900}); pg = ctx.new_page()
    pg.add_init_script("localStorage.setItem('blocks:rewards:v1',JSON.stringify({custom:[{id:'treat',l:'dup',c:1},{id:'ok1',l:'Fine',c:7},{id:'ok2',l:'Tiered',t:'big'},{id:'b3',l:'Huge',t:'huge'},{id:'b1',l:'',c:2},{id:'b2',l:'No',c:1.5},{id:'<x>',l:'Bad',c:2}],claims:[{id:'v1',r:'gone1',l:'Old <b>',e:'x',c:9,d:'2026-11-01',n:9,tasks:[{t:'ok',n:2},{t:5,n:1},{t:'big',n:0}]}]}))")
    pg.goto(LOCKED); pg.click("#starBtn"); pg.wait_for_timeout(200)
    check("bad custom rewards are dropped on load", pg.locator(C).count() == 2 and pg.locator("[data-reward='ok1']").count() == 1 and pg.locator("[data-reward]").count() == 30)
    tx = lambda rid: pg.evaluate(f"document.querySelector(\"[data-reward='{rid}']\").textContent")
    check("old star values map to a tier and take its cost", "/ 8" in tx("ok1") and "/ 200" in tx("ok2"), [tx("ok1"), tx("ok2")])
    pg.click("#vList button"); pg.wait_for_timeout(200)
    check("vouchers for deleted rewards still open, with bad task rows dropped", pg.inner_text("#vTitle") == "Old <b>" and pg.locator("#vTasks li").count() == 1)
    ctx.close()

    # 10. vouchers from before snapshots existed
    ctx = b.new_context(viewport={"width": 400, "height": 900}); pg = ctx.new_page()
    pg.add_init_script("localStorage.setItem('blocks:rewards:v1',JSON.stringify({claims:[{id:'v1',r:'treat',d:'2026-11-01',n:4}]}))")
    pg.goto(LOCKED); pg.click("#starBtn"); pg.click("#vList button"); pg.wait_for_timeout(200)
    check("pre-voucher claims open with reward details", pg.inner_text("#vTitle") == "Treat" and "not recorded" in pg.inner_text("#vTasks"))
    with pg.expect_download() as dl:
        pg.click("#vShare")
    check("old voucher also saves as a JPG", dl.value.suggested_filename == "voucher-treat-2026-11-01.jpg")
    ctx.close()

    # 11. spare stars go into the star bank
    seed_t = [{"id": "s3", "title": "Three", "size": 3, "day": "2026-12-02", "done": True},
              {"id": "s2", "title": "Two", "size": 2, "day": "2026-12-02", "done": True},
              {"id": "s4", "title": "Four", "size": 4, "day": "2026-12-02", "done": True},
              {"id": "s1", "title": "One", "size": 1, "day": "2026-12-02", "done": True}]
    seed_s = [{"id": t["id"], "d": "2026-12-02", "n": t["size"]} for t in seed_t]
    ctx = b.new_context(timezone_id="UTC", viewport={"width": 400, "height": 900})
    ctx.clock.install(time=dt.datetime(2026, 12, 2, 12, 0, tzinfo=dt.timezone.utc))
    seed_storage(ctx, {"blocks:v2": json.dumps(seed_t), "blocks:stars:v1": json.dumps(seed_s)})
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(LOCKED); pg.wait_for_timeout(300)
    pg.click("#starBtn"); T = "[data-reward='treat']"; Z = "[data-reward='zoo']"
    check("star bank starts empty", "Star bank ★ 0" in " ".join(pg.inner_text("#bank").split()))
    pg.click(T + " [data-pick]"); pg.click("[data-alloc='s3']"); pg.click("[data-alloc='s2']"); pg.wait_for_timeout(100)
    check("overflow note says spare stars go to the bank", "1 star over" in pg.inner_text(T) and "star bank" in pg.inner_text(T))
    unlock(pg, T)
    check("spare star goes into the star bank", "Star bank ★ 1" in " ".join(pg.inner_text("#bank").split()) and pg.inner_text("#wk2") == "6" and pg.inner_text("#spend") == "6 stars to spend")
    check("no per-reward spare items", "Spare stars from Treat" not in pg.inner_text("#starsView"))
    pg.click(T + " [data-pick]"); pg.click(T + " [data-bank]"); pg.click("[data-alloc='s1']"); pg.wait_for_timeout(100)
    check("bank stars allocate like a task", "2 / 4" in pg.inner_text(T) and "Star bank ★ 1" in pg.inner_text(T + " .chips") and pg.locator(T + " [data-bank]").count() == 0)
    pg.click(T + " [data-unbank]"); pg.wait_for_timeout(100)
    check("bank stars can be put back", "1 / 4" in pg.inner_text(T) and pg.locator(T + " [data-bank]").count() == 1)
    pg.click(T + " [data-bank]"); pg.click("[data-alloc='s4']"); pg.wait_for_timeout(100); unlock(pg, T)
    check("bank is drawn down and the new overflow banked", "Star bank ★ 2" in " ".join(pg.inner_text("#bank").split()) and pg.inner_text("#wk2") == "2")
    reveal(pg, Z)
    pg.click(Z + " [data-pick]")
    check("bank only offers what a reward still needs", "★ 2" in pg.inner_text(Z + " [data-bank]"))
    pg.click(Z + " [data-pick]")
    pg.click("#vList button:first-child"); pg.wait_for_timeout(200)
    check("voucher lists star bank stars used", "Star bank" in pg.inner_text("#vTasks") and "Four" in pg.inner_text("#vTasks"))
    pg.click("#vClose"); reload(pg); pg.wait_for_timeout(300)
    check("star bank persists", pg.inner_text("#wk2") == "2")
    pg.click("#starBtn")
    check("weekly count still shows stars earned", pg.inner_text("#wk") == "10")
    check("star bank: no page errors", not errs, errs)
    ctx.close()
    ctx = b.new_context(viewport={"width": 400, "height": 900})
    seed_storage(ctx, {"blocks:rewards:v1": json.dumps({"credit": [{"id": "xa", "n": 2, "d": "2026-11-01", "l": "Treat"}, {"id": "xb", "n": 1, "d": "2026-11-02", "l": "Treat"}], "alloc": {"xa": "zoo"}})})
    pg = ctx.new_page(); pg.goto(LOCKED); pg.click("#starBtn")
    check("old spare-star items move into the bank", "Star bank ★ 3" in " ".join(pg.inner_text("#bank").split()) and "Star bank ★ 2" in pg.inner_text("[data-reward='zoo'] .chips") and pg.inner_text("#wk2") == "3")
    ctx.close()

    # 12. duplicate task check
    pg = b.new_page(viewport={"width": 390, "height": 844}); pg.goto(LOCKED)
    add(pg, "Laundry", 1); add(pg, "  laundry ", 2)
    check("duplicate open task is not added", pg.locator(".blk").count() == 1 and pg.is_visible("#dup") and "already on Today" in pg.inner_text("#dup"))
    check("duplicate message keeps the typed text", pg.input_value("#name") == "  laundry ")
    pg.type("#name", "x"); pg.wait_for_timeout(50)
    check("typing hides the duplicate message", not pg.is_visible("#dup"))
    pg.fill("#name", "Laundry"); pg.click("#addBtn"); pg.wait_for_timeout(200); pg.click("#dupAdd"); pg.wait_for_timeout(400)
    check("Add anyway adds the duplicate", pg.locator(".blk").count() == 2 and not pg.is_visible("#dup") and pg.input_value("#name") == "")
    pg.click("#tTom"); add(pg, "Bins", 1); pg.click("#tToday"); add(pg, "BINS", 1)
    check("duplicate on Tomorrow is caught from Today", "already on Tomorrow" in pg.inner_text("#dup") and pg.locator(".blk").count() == 2)
    pg.fill("#name", ""); pg.locator(".blk").first.hover(); pg.mouse.down(); pg.wait_for_timeout(800); pg.mouse.up(); pg.wait_for_timeout(1300)
    pg.locator(".blk").first.hover(); pg.mouse.down(); pg.wait_for_timeout(800); pg.mouse.up(); pg.wait_for_timeout(1300)
    add(pg, "Laundry", 1)
    check("a cleared task with the same name doesn't block adding", pg.locator(".blk").count() == 1 and not pg.is_visible("#dup"))
    pg.close()

    # 13. long words shrink to fit instead of splitting mid-word
    pg = b.new_page(viewport={"width": 390, "height": 844}); pg.goto(LOCKED)
    for t in ["Pay electricity bill", "Book dentist", "Supercalifragilisticexpialidocious"]:
        add(pg, t, 1)
    sizes = dict(pg.evaluate("[...document.querySelectorAll('.blk span')].map(s => [s.textContent, parseFloat(getComputedStyle(s).fontSize)])"))
    split = pg.evaluate(SPLIT_JS)
    check("words that can fit are not split mid-word", split == ["Supercalifragilisticexpialidocious"], split)
    check("only blocks with a too-long word get smaller text", sizes["Pay electricity bill"] < sizes["Book dentist"] == 14, sizes)
    check("text never shrinks below the minimum size", sizes["Supercalifragilisticexpialidocious"] == 11, sizes)
    pg.set_viewport_size({"width": 1280, "height": 800}); pg.wait_for_timeout(400)
    big = pg.evaluate("parseFloat(getComputedStyle(document.querySelector('.blk span')).fontSize)")
    check("text grows back when the blocks get wider", big > sizes["Pay electricity bill"] and "Pay electricity bill" not in pg.evaluate(SPLIT_JS), big)
    pg.close()

    # 14. counts use the right singular or plural on every screen
    ctx = b.new_context(viewport={"width": 390, "height": 844}); pg = ctx.new_page(); pg.goto(LOCKED)
    seen = []
    def scan(label):
        seen.extend(f"{label}: {e}" for e in plural_errors(pg))
    scan("empty")
    add(pg, "One", 1); scan("one block")
    hold_clear(pg); scan("one cleared")
    check("count says '1 of 1 block cleared'", pg.inner_text("#count") == "1 of 1 block cleared")
    pg.click("#starBtn"); scan("stars, 1 star")
    check("Stars screen says '1 gold star this week' and '1 star to spend'",
          " ".join(pg.inner_text(".stars .sh").split()).startswith("★ 1 gold star this week") and pg.inner_text("#spend") == "1 star to spend")
    pg.click("#backBtn"); add(pg, "Four", 4); hold_clear(pg); pg.click("#starBtn")
    pg.click("[data-reward='treat'] [data-pick]"); scan("picker")
    pg.locator("[data-reward='treat'] [data-alloc]", has_text="Four").click(); scan("full")
    pg.click("[data-reward='treat'] [data-claim]"); pg.wait_for_timeout(200); scan("unlocked, voucher open")
    pg.click("#vClose"); scan("unlocked once")
    pg.click("#backBtn")
    add(pg, "Two", 2); add(pg, "Three", 3); hold_clear(pg); scan("several")
    pg.click("#starBtn"); scan("stars, several")
    check("no '1 stars' or '2 star' style mistakes anywhere", not seen, seen)
    ctx.close()

    # 15. reward tiers collapse
    seed_t = [{"id": "z1", "title": "Big job", "size": 4, "day": "2026-12-02", "done": True},
              {"id": "z2", "title": "Small job", "size": 1, "day": "2026-12-02", "done": True}]
    ctx = b.new_context(timezone_id="UTC", viewport={"width": 400, "height": 900})
    ctx.clock.install(time=dt.datetime(2026, 12, 2, 12, 0, tzinfo=dt.timezone.utc))
    seed_storage(ctx, {"blocks:v2": json.dumps(seed_t), "blocks:stars:v1": json.dumps([{"id": "z1", "d": "2026-12-02", "n": 4}, {"id": "z2", "d": "2026-12-02", "n": 1}])})
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(LOCKED); pg.click("#starBtn"); pg.wait_for_timeout(200)
    def opened():
        return {t.get_attribute("data-tier-btn"): t.get_attribute("aria-expanded") == "true" for t in pg.query_selector_all("[data-tier-btn]")}
    hdr = lambda t: " ".join(pg.inner_text(f"[data-tier-btn='{t}']").split())
    check("tiers: all collapsed when the Stars screen opens", opened() == {"small": False, "medium": False, "big": False, "stretch": False}, opened())
    check("collapsed tiers hide their rewards", not pg.is_visible("[data-reward='zoo']") and not pg.is_visible("[data-reward='treat']"))
    check("tier headers show count and star range", "Small 8 rewards · ★ 4–12" in hdr("small") and "Stretch 6 rewards · ★ 450–1000" in hdr("stretch"), [hdr("small"), hdr("stretch")])
    pg.click("[data-tier-btn='stretch']"); pg.wait_for_timeout(50)
    check("tapping a header opens the tier", pg.is_visible("[data-reward='zoo']") and opened()["stretch"])
    pg.click("[data-tier-btn='small']"); pg.wait_for_timeout(50)
    check("tapping Small's header opens it", pg.is_visible("[data-reward='treat']") and opened()["small"])
    pg.click("[data-tier-btn='small']"); pg.wait_for_timeout(50)
    check("tapping an open header collapses it", not pg.is_visible("[data-reward='treat']") and not opened()["small"])
    pg.click("[data-reward='zoo'] [data-pick]"); pg.click("[data-alloc='z1']"); pg.wait_for_timeout(50)
    check("tier header shows rewards in progress", "1 in progress" in hdr("stretch"))
    reload(pg); pg.wait_for_timeout(300); pg.click("#starBtn"); pg.wait_for_timeout(200)
    check("a tier with a reward in progress stays collapsed and says so", not opened()["stretch"] and not pg.is_visible("[data-reward='zoo']") and "1 in progress" in hdr("stretch"))
    check("tier open state resets on reload", not any(opened().values()), opened())
    pg.click("[data-reward='zoo'] [data-unalloc]"); pg.click("[data-reward='treat'] [data-pick]"); pg.click("[data-alloc='z1']"); pg.wait_for_timeout(50)
    check("tier header flags a reward ready to unlock", "1 ready to unlock" in hdr("small"), hdr("small"))
    pg.click("[data-tier-btn='big']"); pg.wait_for_timeout(50)
    pg.fill("#rName", "Mine"); pg.click("[data-rtier='big']"); pg.click("#rAdd"); pg.wait_for_timeout(50)
    check("custom reward opens its tier and counts in the header", opened()["big"] and "Big 8 rewards" in hdr("big") and pg.is_visible("[data-tier=big] .rw[data-custom]"), hdr("big"))
    check("tiers: no page errors", not errs, errs)
    ctx.close()

    # 16. built-in rewards can be removed and brought back
    seed_t = [{"id": "h1", "title": "Job", "size": 2, "day": "2026-12-02", "done": True}]
    ctx = b.new_context(timezone_id="UTC", viewport={"width": 400, "height": 900})
    ctx.clock.install(time=dt.datetime(2026, 12, 2, 12, 0, tzinfo=dt.timezone.utc))
    seed_storage(ctx, {"blocks:v2": json.dumps(seed_t), "blocks:stars:v1": json.dumps([{"id": "h1", "d": "2026-12-02", "n": 2}]),
                       "blocks:rewards:v1": json.dumps({"bank": 3})})
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(LOCKED); pg.click("#starBtn"); pg.wait_for_timeout(200)
    T = "[data-reward='treat']"
    pg.click(T + " [data-pick]"); pg.click("[data-alloc='h1']"); pg.click(T + " [data-bank]"); pg.wait_for_timeout(50)
    check("built-in rewards have a Remove link", pg.locator(T + " [data-rmr]").count() == 1 and pg.locator("[data-reward='coffee'] [data-rmr]").count() == 1)
    pg.click(T + " [data-rmr]"); pg.wait_for_timeout(50)
    check("removing a built-in asks for a second tap", "Tap again to remove Treat" in pg.inner_text(T))
    pg.click(T + " [data-rmr]"); pg.wait_for_timeout(50)
    hdr = " ".join(pg.inner_text("[data-tier-btn='small']").split())
    check("removed built-in disappears and its tier shrinks", pg.locator(T).count() == 0 and "Small 7 rewards · ★ 5–12" in hdr, hdr)
    check("stars on a removed reward are freed", pg.inner_text("#spend") == "5 stars to spend" and pg.inner_text("#wk2") == "5")
    check("tier costs don't change when built-ins are removed", " ".join(pg.inner_text("[data-rtier='small']").split()) == "Small ★ 8")
    check("a link offers to bring removed rewards back", pg.inner_text("[data-restore]") == "Show 38 hidden rewards")
    reload(pg); pg.wait_for_timeout(300); pg.click("#starBtn"); pg.wait_for_timeout(200)
    check("removed built-ins stay removed after reload", pg.locator(T).count() == 0 and pg.locator("[data-restore]").count() == 1)
    pg.click("[data-restore]"); pg.wait_for_timeout(50)
    check("bring back restores removed rewards", pg.locator(T).count() == 1 and pg.locator("[data-restore]").count() == 0 and "0 / 4" in pg.inner_text(T))
    check("removing rewards: no page errors", not errs, errs)
    ctx.close()
    ctx = b.new_context(viewport={"width": 400, "height": 900})
    seed_storage(ctx, {"blocks:rewards:v1": json.dumps({"hidden": ["zoo", "nope", 5, "zoo", "<x>"], "alloc": {}, "bankAlloc": {"zoo": 2}, "bank": 2})})
    pg = ctx.new_page(); pg.goto(LOCKED); pg.click("#starBtn"); pg.wait_for_timeout(200)
    check("bad hidden entries are ignored on load", pg.locator("[data-reward='zoo']").count() == 0 and pg.inner_text("[data-restore]") == "Show 38 hidden rewards"
          and pg.inner_text("#spend") == "2 stars to spend")
    ctx.close()

    # 17. first-open questions tailor the rewards
    ctx = b.new_context(setup=True, timezone_id="UTC", viewport={"width": 400, "height": 900})
    ctx.clock.install(time=dt.datetime(2026, 12, 2, 12, 0, tzinfo=dt.timezone.utc))
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(LOCKED); pg.wait_for_timeout(300)
    pressed = lambda g: [x.get_attribute("data-opt") for x in pg.query_selector_all(f"#{g} [aria-pressed='true']")]
    check("first open asks the setup questions", pg.is_visible("#setup") and pg.evaluate("document.activeElement.id") == "sTitle")
    check("setup starts with no interests, Some spending and 6 to 10 blocks", pressed("sInt") == [] and pressed("sMoney") == ["some"] and pressed("sPace") == ["steady"])
    pg.click("[data-opt='nature']"); pg.click("[data-opt='cosy']"); pg.click("[data-opt='free']"); pg.click("[data-opt='light']")
    check("answers toggle on tap", pressed("sInt") == ["cosy", "nature"] and pressed("sMoney") == ["free"] and pressed("sPace") == ["light"])
    pg.click("#sGo"); pg.wait_for_timeout(200)
    check("tailoring closes the questions", not pg.is_visible("#setup"))
    pg.click("#starBtn"); pg.wait_for_timeout(200)
    shown = pg.evaluate("[...document.querySelectorAll('.rw[data-reward]')].map(e => e.dataset.reward)")
    per_tier = pg.evaluate("[...document.querySelectorAll('.tier')].map(t => t.querySelectorAll('.rw[data-reward]').length)")
    check("tailoring reports how many rewards were picked", pg.inner_text("#tailorMsg").startswith(f"Picked {len(shown)} rewards for you"), pg.inner_text("#tailorMsg"))
    check("every tier keeps at least 3 rewards", len(per_tier) == 4 and min(per_tier) >= 3, per_tier)
    check("picked rewards match the answers", "walk" in shown and "tea" in shown and "takeaway" not in shown and "spa" not in shown, shown)
    tx = lambda rid: pg.evaluate(f"document.querySelector(\"[data-reward='{rid}']\").textContent")
    check("a light day halves prices", "/ 5" in tx("bath") and "/ 4" in tx("walk"), [tx("bath"), tx("walk")])
    check("custom reward tier costs follow the pace", " ".join(pg.inner_text("[data-rtier='small']").split()) == "Small ★ 4")
    check("the rest can be shown again", pg.inner_text("[data-restore]") == f"Show {65 - len(shown)} hidden rewards")
    reload(pg); pg.wait_for_timeout(300)
    check("questions are asked only once", not pg.is_visible("#setup"))
    pg.click("#starBtn"); pg.wait_for_timeout(200)
    check("tailored list and prices persist", pg.evaluate("document.querySelectorAll('.rw[data-reward]').length") == len(shown) and "/ 5" in tx("bath"))
    pg.click("#tailorBtn"); pg.wait_for_timeout(100)
    check("Tailor my rewards reopens the questions with previous answers", pg.is_visible("#setup") and pressed("sInt") == ["cosy", "nature"] and pressed("sPace") == ["light"])
    pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
    check("Escape closes the questions without changes", not pg.is_visible("#setup") and pg.evaluate("document.querySelectorAll('.rw[data-reward]').length") == len(shown))
    pg.click("[data-reward='bath'] [data-rmr]")  # arm only; then open a picker on a reward the next answers won't pick
    pg.click("[data-reward='walk'] [data-pick]"); pg.wait_for_timeout(50)
    pg.click("#tailorBtn"); pg.click("[data-opt='nature']"); pg.click("[data-opt='cosy']"); pg.click("[data-opt='screens']"); pg.click("#sGo"); pg.wait_for_timeout(200)
    check("tailoring away a reward drops its open picker", pg.locator("[data-reward='walk']").count() == 0 and pg.locator("#rewards .pick").count() == 0)
    pg.click("[data-restore]"); pg.wait_for_timeout(50); reveal(pg, "[data-reward='walk']")
    check("a reward brought back doesn't reopen its old picker", pg.locator("[data-reward='walk'] .pick").count() == 0)
    check("setup: no page errors", not errs, errs)
    ctx.close()

    # 18. existing users see the questions once; Skip keeps everything; in-use rewards are never hidden
    seed_t = [{"id": "e1", "title": "Old job", "size": 3, "day": "2026-12-02", "done": True}]
    ctx = b.new_context(setup=True, timezone_id="UTC", viewport={"width": 400, "height": 900})
    ctx.clock.install(time=dt.datetime(2026, 12, 2, 12, 0, tzinfo=dt.timezone.utc))
    seed_storage(ctx, {"blocks:v2": json.dumps(seed_t), "blocks:stars:v1": json.dumps([{"id": "e1", "d": "2026-12-02", "n": 3}]),
                       "blocks:rewards:v1": json.dumps({"alloc": {"e1": "zoo"}})})
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(LOCKED); pg.wait_for_timeout(300)
    check("existing users see the questions once after updating", pg.is_visible("#setup"))
    pg.click("#sSkip"); reload(pg); pg.wait_for_timeout(300)
    check("after Skip the questions don't come back", not pg.is_visible("#setup"))
    pg.click("#starBtn"); pg.wait_for_timeout(200)
    check("Skip keeps the usual rewards and prices", pg.evaluate("document.querySelectorAll('.rw[data-reward]').length") == 28 and "0 / 4" in pg.inner_text("[data-reward='treat']"))
    pg.click("#tailorBtn"); pg.click("[data-opt='screens']"); pg.click("[data-opt='full']"); pg.click("#sGo"); pg.wait_for_timeout(200)
    check("a reward with stars on it is never hidden", pg.locator("[data-reward='zoo']").count() == 1 and "3 / 750" in pg.inner_text("[data-reward='zoo']"),
          pg.inner_text("[data-reward='zoo']") if pg.locator("[data-reward='zoo']").count() else "missing")
    check("a busy day raises prices", "/ 18" in pg.evaluate("document.querySelector(\"[data-reward='games']\").textContent"))
    check("existing users: no page errors", not errs, errs)
    ctx.close()

    # 19. review fixes
    def seeded(store, setup=False, **kw):
        c = b.new_context(setup=setup, timezone_id="UTC", viewport={"width": 400, "height": 900}, **kw)
        c.clock.install(time=dt.datetime(2026, 12, 2, 12, 0, tzinfo=dt.timezone.utc))
        if store: seed_storage(c, {k: json.dumps(v) for k, v in store.items()})
        pg_ = c.new_page(); e_ = []; pg_.on("pageerror", lambda e: e_.append(str(e))); pg_.goto(LOCKED); pg_.wait_for_timeout(300)
        return c, pg_, e_
    def tailor_with(pg, *opts):
        pg.click("#tailorBtn"); pg.wait_for_timeout(50)
        for o in opts: pg.click(f"[data-opt='{o}']")
        pg.click("#sGo"); pg.wait_for_timeout(200)
    job = lambda i, n=2, done=True: {"id": i, "title": "Job " + i, "size": n, "day": "2026-12-02", "done": done}

    # 1. re-tailoring keeps rewards removed by hand hidden
    ctx, pg, errs = seeded({}); pg.click("#starBtn"); pg.wait_for_timeout(200)
    reveal(pg, "[data-reward='lego']"); pg.click("[data-reward='lego'] [data-rmr]"); pg.click("[data-reward='lego'] [data-rmr]"); pg.wait_for_timeout(50)
    tailor_with(pg, "making", "big")
    check("re-tailoring keeps a hand-removed reward hidden", pg.locator("[data-reward='lego']").count() == 0)
    reload(pg); pg.click("#starBtn"); pg.wait_for_timeout(200)
    check("hand-removed rewards stay hidden after reload", pg.locator("[data-reward='lego']").count() == 0)
    # 8. the message names the real link, and goes once the link is used
    tailor_with(pg, "making")
    msg, link = pg.inner_text("#tailorMsg"), pg.inner_text("[data-restore]")
    check("tailoring message quotes the hidden-rewards link", f"“{link}”" in msg, [msg, link])
    pg.click("[data-restore]"); pg.wait_for_timeout(50)
    check("showing hidden rewards clears the tailoring message", pg.inner_text("#tailorMsg") == "" and pg.locator("[data-reward='lego']").count() == 1)
    # 9. tier open/closed choices survive tailoring
    for t in ("small", "stretch", "small"): pg.click(f"[data-tier-btn='{t}']"); pg.wait_for_timeout(50)  # open both, close Small
    tailor_with(pg)
    check("tailoring keeps the tiers you opened and closed",
          pg.get_attribute("[data-tier-btn='small']", "aria-expanded") == "false" and pg.get_attribute("[data-tier-btn='stretch']", "aria-expanded") == "true")
    check("fixes (tailoring): no page errors", not errs, errs)
    ctx.close()

    # 2 and 20. a lower pace never leaves bank stars stuck past a reward's cost, and says what changed
    ctx, pg, errs = seeded({"blocks:rewards:v1": {"lib": 2, "bank": 500, "bankAlloc": {"spa": 500}}})
    pg.click("#starBtn"); pg.wait_for_timeout(200); reveal(pg, "[data-reward='spa']")
    check("bank stars fill a reward up to its cost", "500 / 800" in pg.inner_text("[data-reward='spa']"))
    tailor_with(pg, "light"); reveal(pg, "[data-reward='spa']")
    spa = pg.inner_text("[data-reward='spa']")
    check("after a lower pace the bank tops a reward up only to its new cost", "400 / 400" in spa and "over" not in spa and "★ 400" in spa, spa)
    check("the stars it no longer needs are free again", pg.inner_text("#spend") == "100 stars to spend", pg.inner_text("#spend"))
    check("tailoring says when a reward you've started changes price", "1 reward you’ve started has a new price." in pg.inner_text("#tailorMsg"), pg.inner_text("#tailorMsg"))
    ctx.close()

    # 3 and 7. dialogs hold keyboard focus; focus lands somewhere sensible afterwards
    ctx, pg, errs = seeded({"blocks:v2": [job("k1", 1, False)]}, setup=True)
    check("the page behind an open dialog is inert", pg.evaluate("document.querySelector('main').inert") is True)
    inside = []
    for _ in range(25):
        pg.keyboard.press("Tab"); inside.append(pg.evaluate("!document.activeElement.closest('main')"))
    check("Tab never reaches the page behind the dialog", all(inside))
    pg.keyboard.down("Enter"); pg.wait_for_timeout(800); pg.keyboard.up("Enter"); pg.wait_for_timeout(300)
    check("holding Enter in the dialog never clears a task behind it", pg.locator(".blk").count() == 1)
    pg.click("#sSkip"); pg.wait_for_timeout(100)
    check("closing the first-open dialog moves focus to the star counter", pg.evaluate("document.activeElement.id") == "starBtn")
    check("the page is usable again after the dialog closes", pg.evaluate("document.querySelector('main').inert") is False)
    check("fixes (dialogs): no page errors", not errs, errs)
    ctx.close()

    # 4, 5, 6. screen-reader names and announcements
    ctx, pg, errs = seeded({"blocks:v2": [job("n1"), job("n2", 1, False)], "blocks:stars:v1": [{"id": "n1", "d": "2026-12-02", "n": 2}]})
    check("the star counter's name includes the count", pg.get_attribute("#starBtn", "aria-label") == "2 gold stars saved. Open star tracker", pg.get_attribute("#starBtn", "aria-label"))
    check("Undo and Remove name their task", pg.get_attribute("[data-undo]", "aria-label") == "Undo Job n1" and pg.get_attribute("[data-del]", "aria-label") == "Remove Job n1")
    hold_clear(pg)
    check("clearing a task is announced", pg.inner_text("#say") == "Cleared Job n2. 1 gold star earned.", pg.inner_text("#say"))
    check("the star counter's name follows the balance", pg.get_attribute("#starBtn", "aria-label").startswith("3 gold stars saved"))
    pg.click("#starBtn"); pg.wait_for_timeout(200)
    check("reward links name their reward", pg.get_attribute("[data-reward='treat'] [data-pick]", "aria-label") == "Add stars from cleared tasks to Treat"
          and pg.get_attribute("[data-reward='treat'] [data-rmr]", "aria-label") == "Remove reward Treat")
    check("week view stars are decorative", pg.evaluate("[...document.querySelectorAll('#days i')].every(i => i.getAttribute('aria-hidden') === 'true')"))
    # 19. links and the star button have 44px tap areas without moving anything
    hit = """sel => [...document.querySelectorAll(sel)].filter(e => e.offsetParent).every(e => { e.scrollIntoView({block: "center"});
      const r = e.getBoundingClientRect(), cx = r.left + Math.min(r.width / 2, 20), pad = Math.max(0, (44 - r.height) / 2) - 1;
      return [r.top - pad, r.bottom + pad].every(y => { const h = document.elementFromPoint(cx, y); return h && h.closest(sel) === e }) })"""
    check("text links have a 44px tall tap area", pg.evaluate(hit, ".lnk"))
    pg.click("#backBtn"); pg.wait_for_timeout(200)
    check("the star button has a 44px tall tap area", pg.evaluate(hit, "#starBtn") and pg.evaluate(hit, "#f .lnk, .done .lnk"))
    check("fixes (names): no page errors", not errs, errs)
    ctx.close()

    # 15-18. contrast in the light theme, and control borders in both
    def full(h):
        h = h.strip(); return "#" + "".join(c * 2 for c in h[1:]) if len(h) == 4 else h
    def lum(h):
        v = [int(full(h)[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    def contrast(x, y):
        a, c = sorted([lum(x), lum(y)], reverse=True); return (a + .05) / (c + .05)
    for scheme in ("light", "dark"):
        ctx, pg, errs = seeded({}, color_scheme=scheme)
        tok = lambda n: pg.evaluate("n => getComputedStyle(document.documentElement).getPropertyValue(n).trim()", n)
        worst = lambda fg: round(min(contrast(tok(fg), tok("--surf")), contrast(tok(fg), tok("--bg"))), 2)
        for name, t in {"star text": "--goldt", "Claimed text": "--okt", "grey text": "--mute"}.items():
            check(f"{scheme}: {name} meets 4.5:1", worst(t) >= 4.5, worst(t))
        check(f"{scheme}: control borders meet 3:1", worst("--edge") >= 3, worst("--edge"))
        e = full(tok("--edge")); rgb = "rgb(%d, %d, %d)" % tuple(int(e[i:i + 2], 16) for i in (1, 3, 5))
        check(f"{scheme}: inputs and tabs use the control border", pg.evaluate("getComputedStyle(document.getElementById('name')).borderTopColor") == rgb
              and pg.evaluate("getComputedStyle(document.getElementById('tTom')).borderTopColor") == rgb)
        ctx.close()

    # 11. a voucher saved without its name still shows when its reward is hidden
    ctx, pg, errs = seeded({"blocks:rewards:v1": {"lib": 2, "hidden": ["zoo"], "claims": [{"r": "zoo", "d": "2026-12-01", "n": 500}]}})
    pg.click("#starBtn"); pg.wait_for_timeout(200)
    check("vouchers for hidden rewards keep their name and emoji", pg.locator("#vList button").count() == 1 and "🦁 Zoo visit" in pg.inner_text("#vList"), pg.inner_text("#vList"))
    ctx.close()

    # 12. stored tasks are de-duplicated and blank titles dropped
    ctx, pg, errs = seeded({"blocks:v2": [job("d1", 1, False), dict(job("d1", 2, False), title="Second"), dict(job("d2", 1, False), title="   ")],
                            "blocks:stars:v1": [{"id": "x1", "d": "2026-12-02", "n": 1}, {"id": "x1", "d": "2026-12-02", "n": 1}],
                            "blocks:rewards:v1": {"lib": "junk"}})
    check("duplicate task ids and blank titles are dropped on load", [x.inner_text() for x in pg.query_selector_all(".blk")] == ["Job d1"])
    check("duplicate star entries count once", pg.inner_text("#wk2") == "1")
    check("an invalid library marker is not saved back", "junk" not in pg.evaluate("localStorage.getItem('blocks:rewards:v1')"))
    check("fixes (storage): no page errors", not errs, errs)
    ctx.close()

    # 20. rewards you have enough stars for get a gold outline
    ctx, pg, errs = seeded({"blocks:v2": [job("g1")], "blocks:stars:v1": [{"id": "g1", "d": "2026-12-02", "n": 2}],
                            "blocks:rewards:v1": {"lib": 2, "bank": 3}})
    pg.click("#starBtn"); pg.wait_for_timeout(200); pg.click("[data-tier-btn='small']"); pg.wait_for_timeout(50)
    can = lambda rid: pg.evaluate(f"document.querySelector(\"[data-reward='{rid}']\").classList.contains('can')")
    check("5 spare stars light up rewards costing up to 5", can("treat") and can("snack") and not can("coffee"), [can("treat"), can("snack"), can("coffee")])
    ol = pg.evaluate("(() => { const e = document.querySelector(\"[data-reward='treat']\"), b = getComputedStyle(e, '::before'); return [b.borderTopStyle, b.borderTopColor, getComputedStyle(e).paddingLeft] })()")
    gold = pg.evaluate("(() => { const d = document.createElement('i'); d.style.color = 'var(--gold)'; document.body.append(d); const c = getComputedStyle(d).color; d.remove(); return c })()")
    check("the highlight is a gold outline that doesn't move the card's contents", ol[0] == "solid" and ol[1] == gold and ol[2] == "0px", [ol, gold])
    check("screen readers hear that a reward can be unlocked", "You have enough stars to unlock this." in pg.inner_text("[data-reward='treat']")
          and "enough stars" not in pg.inner_text("[data-reward='coffee']"))
    pg.click("[data-reward='treat'] [data-pick]"); pg.click("[data-alloc='g1']"); pg.wait_for_timeout(50)
    check("stars put on one reward stop lighting up others", can("treat") and not can("snack"), [can("treat"), can("snack")])
    pg.click("[data-reward='treat'] [data-bank]"); pg.wait_for_timeout(50)  # the picker is still open
    check("a reward filled to its cost stays outlined next to its Unlock button", can("treat") and pg.locator("[data-reward='treat'] [data-claim]").count() == 1)
    check("gold outline: no page errors", not errs, errs)
    ctx.close()

    # 21. daily streak, monthly stretch task, and backup and restore by text
    days = ["2026-12-02", "2026-12-01", "2026-11-30", "2026-11-26", "2026-11-25", "2026-11-24", "2026-11-23"]
    sk = [{"id": f"k{i}", "d": d, "n": 2} for i, d in enumerate(days)]
    sk_tasks = [{"id": f"k{i}", "title": f"Day {i}", "size": 2, "day": d, "done": True} for i, d in enumerate(days)]
    ctx, pg, errs = seeded({"blocks:v2": sk_tasks, "blocks:stars:v1": sk})
    check("streak pill counts days in a row up to today", pg.is_visible("#streak") and pg.inner_text("#streak").startswith("🔥 3"), pg.inner_text("#streak"))
    pg.click("#starBtn"); pg.wait_for_timeout(200)
    check("best streak is the longest run", pg.inner_text("#stBest") == "Best 4 days", pg.inner_text("#stBest"))
    pg.click("#backBtn"); pg.wait_for_timeout(100)
    check("the stretch card offers one task for the month", pg.is_visible("#xIn") and "+100 stars" in pg.inner_text("#xs"), pg.inner_text("#xs"))
    pg.fill("#xIn", "Clear out the garage"); pg.click("#xSet"); pg.wait_for_timeout(50)
    pg.click("#xDone"); pg.wait_for_timeout(50); pg.click("#xYes"); pg.wait_for_timeout(200)
    check("finishing the stretch task puts 100 stars in the bank and closes the month", json.loads(pg.evaluate("localStorage.getItem('blocks:rewards:v1')"))["bank"] == 100
          and "stretch task done" in pg.inner_text("#xs") and pg.locator("#xIn").count() == 0, pg.inner_text("#xs"))
    pg.click("#starBtn"); pg.wait_for_timeout(200)
    pg.click("#bkTextBtn"); pg.click("#bkCopy"); pg.wait_for_timeout(100)
    txt = pg.input_value("#bkTa"); bk = json.loads(txt)
    check("backup text holds tasks, stars and the stretch task", bk["app"] == "blocks" and len(bk["data"]["blocks:v2"]) == 7 and bk["data"]["blocks:stretch:v1"]["m"]["2026-12"]["done"] == "2026-12-02")
    check("streak and stretch task: no page errors", not errs, errs)
    ctx.close()
    ctx, pg, errs = seeded({"blocks:v2": [job("other", 1, False)]})
    pg.click("#starBtn"); pg.wait_for_timeout(200); pg.click("#bkTextBtn")
    pg.fill("#bkTa", '{"app":"other"}'); pg.click("#bkPaste")
    check("text that isn't a backup is refused", "isn’t a Blocks backup" in pg.inner_text("#bkMsg") and not pg.is_visible("#bkAsk"))
    pg.fill("#bkTa", txt); pg.click("#bkPaste")
    check("restore says what it will bring in before replacing", "7 tasks and 14 stars" in pg.inner_text("#bkSum"), pg.inner_text("#bkSum"))
    with pg.expect_navigation(): pg.click("#bkYes")
    pg.wait_for_timeout(300)
    check("restore replaces this device's data and reloads", pg.inner_text("#streak").startswith("🔥 3") and "Job other" not in pg.inner_text("body"), pg.inner_text("#streak"))
    check("restore: no page errors", not errs, errs)
    ctx.close()

    # 13. the build refuses network references the old check missed
    sys.path.insert(0, str(ROOT)); import build
    check("build check catches resource loads", all(build.external_refs(x) for x in ['<img src="a.png">', "background:url(a.png)", "@import 'x'", "//cdn.example.com/x.js'", "new EventSource(u)", 'import("m")', "new Image()"]))
    pages, src = (ROOT / "index.html").read_text(encoding="utf-8"), (ROOT / "src/blocks.html").read_text(encoding="utf-8")
    check("Pages copy links the manifest and registers the service worker", build.pages_copy(src) == pages and 'rel="manifest"' in pages
          and "serviceWorker.register('sw.js')" in pages and "manifest-src 'self'" in pages and not build.external_refs(src))
    man = json.loads((ROOT / "manifest.webmanifest").read_text(encoding="utf-8"))
    check("manifest icons exist and every path is relative", all((ROOT / i["src"]).exists() for i in man["icons"])
          and not any(str(v).startswith("/") for v in [man["start_url"], man["scope"]] + [i["src"] for i in man["icons"]]))
    check("build check allows the app's own data: uses", not any(build.external_refs(x) for x in ["cv.toDataURL('image/jpeg')", '<link rel="icon" href="data:,">', "url(data:,x)", "// a comment"]))
    b.close()

print("\nALL PASSED" if not failures else f"\n{len(failures)} FAILED: {failures}")
sys.exit(1 if failures else 0)
