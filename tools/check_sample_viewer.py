import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGE = (ROOT / "docs" / "sample-viewer.html").as_uri()
OUT = ROOT / "shots" / "viewer_check"
OUT.mkdir(parents=True, exist_ok=True)

report = {}
errors = []
requests = []

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1080}, device_scale_factor=1)
    page.on("console", lambda m: errors.append(f"console {m.type}: {m.text}") if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("request", lambda r: requests.append(r.url))
    page.goto(PAGE, wait_until="networkidle")
    page.wait_for_function("document.getElementById('shot').complete && document.getElementById('shot').naturalWidth > 0")
    page.wait_for_timeout(700)

    def state():
        return page.evaluate(
            """() => ({
                title: document.title,
                hash: location.hash,
                itemTitle: document.getElementById('title').textContent,
                counter: document.getElementById('counterNow').textContent,
                kicker: document.getElementById('kicker').textContent,
                mode: document.getElementById('modeLabel').textContent,
                tags: [...document.querySelectorAll('#tags span')].map(e => e.textContent),
                pressed: [...document.querySelectorAll('#index .item')].map(e => e.getAttribute('aria-pressed')),
                dots: [...document.querySelectorAll('#dots .dot')].map(e => e.getAttribute('aria-current')),
                img: document.getElementById('shot').getAttribute('src'),
                imgLoaded: document.getElementById('shot').complete && document.getElementById('shot').naturalWidth > 0,
                imgNatural: [document.getElementById('shot').naturalWidth, document.getElementById('shot').naturalHeight],
                imgRect: (() => { const r = document.getElementById('shot').getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]; })(),
                stageRect: (() => { const r = document.getElementById('stage').getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]; })(),
                captionRect: (() => { const r = document.getElementById('caption').getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]; })(),
                bodyScroll: [document.documentElement.scrollWidth, document.documentElement.clientWidth, document.documentElement.scrollHeight],
            })"""
        )

    states = []
    states.append({"step": "initial", **state()})
    page.screenshot(path=str(OUT / "01-right-1440.png"), full_page=True)

    page.click("#index .item:nth-child(2)")
    page.wait_for_timeout(500)
    states.append({"step": "click-left", **state()})
    page.screenshot(path=str(OUT / "02-left-1440.png"), full_page=True)

    page.click("#next")
    page.wait_for_timeout(500)
    states.append({"step": "next-code", **state()})
    page.screenshot(path=str(OUT / "03-code-1440.png"), full_page=True)

    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(500)
    states.append({"step": "key-right-table", **state()})
    page.screenshot(path=str(OUT / "04-table-1440.png"), full_page=True)

    page.click("#dots .dot:nth-child(5)")
    page.wait_for_timeout(500)
    states.append({"step": "dot-inline", **state()})
    page.screenshot(path=str(OUT / "05-inline-1440.png"), full_page=True)

    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(500)
    states.append({"step": "wrap-first", **state()})
    page.keyboard.press("ArrowLeft")
    page.wait_for_timeout(500)
    states.append({"step": "wrap-back", **state()})

    # Focus visibility on the active item
    page.focus("#index .item[aria-pressed='true']")
    page.keyboard.press("Tab")
    page.wait_for_timeout(200)
    focused = page.evaluate("() => document.activeElement ? (document.activeElement.id || document.activeElement.className) : null")

    # Hash deep link: reload with hash
    page.goto(PAGE + "#table", wait_until="networkidle")
    page.wait_for_timeout(700)
    states.append({"step": "hash-table", **state()})
    page.screenshot(path=str(OUT / "06-hash-table-1440.png"), full_page=True)

    # Reduced motion
    ctx = browser.new_context(viewport={"width": 1440, "height": 1080}, reduced_motion="reduce")
    rp = ctx.new_page()
    rp.goto(PAGE, wait_until="networkidle")
    rp.wait_for_timeout(500)
    rp.click("#index .item:nth-child(3)")
    rp.wait_for_timeout(100)
    rm_state = rp.evaluate("() => ({title: document.getElementById('title').textContent, pressed: [...document.querySelectorAll('#index .item')].map(e => e.getAttribute('aria-pressed'))})")
    ctx.close()

    # Mobile
    mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    mp = mctx.new_page()
    mp.goto(PAGE, wait_until="networkidle")
    mp.wait_for_function("document.getElementById('shot').complete && document.getElementById('shot').naturalWidth > 0")
    mp.wait_for_timeout(700)
    m_initial = mp.evaluate("() => { const r = document.getElementById('stage').getBoundingClientRect(); const c = document.getElementById('caption').getBoundingClientRect(); return {scrollW: document.documentElement.scrollWidth, clientW: document.documentElement.clientWidth, stage: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)], caption: [Math.round(c.x), Math.round(c.y), Math.round(c.width), Math.round(c.height)]}; }")
    mp.screenshot(path=str(OUT / "07-mobile-right-390.png"), full_page=True)
    mp.click("#index .item:nth-child(4)")
    mp.wait_for_timeout(900)
    m_scroll = mp.evaluate("() => ({ y: Math.round(window.scrollY), stageTop: Math.round(document.getElementById('stage').getBoundingClientRect().top) })")
    mp.screenshot(path=str(OUT / "09-mobile-table-viewport.png"))
    mp.screenshot(path=str(OUT / "08-mobile-table-390.png"), full_page=True)
    m_table = mp.evaluate("() => { const r = document.getElementById('shot').getBoundingClientRect(); return {scrollW: document.documentElement.scrollWidth, clientW: document.documentElement.clientWidth, img: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)], title: document.getElementById('title').textContent}; }")
    mctx.close()

    browser.close()

report["states"] = states
report["errors"] = errors
report["requests"] = requests
report["focused_after_tab"] = focused
report["reduced_motion"] = rm_state
report["mobile"] = {"initial": m_initial, "table": m_table}
report["mobile_auto_scroll"] = m_scroll

# ── 验收断言 ─────────────────────────────────────────────
expected = [
    ("initial", "right"),
    ("click-left", "left"),
    ("next-code", "code"),
    ("key-right-table", "table"),
    ("dot-inline", "inline"),
    ("wrap-first", "right"),
    ("wrap-back", "inline"),
    ("hash-table", "table"),
]
order = ["right", "left", "code", "table", "inline"]
img_for = {
    "right": "screenshots/card-right.png",
    "left": "screenshots/card-left.png",
    "code": "screenshots/card-code.png",
    "table": "screenshots/card-table.png",
    "inline": "screenshots/inline-styles.png",
}
assert not errors, errors
assert len(states) == len(expected), len(states)
for st, (step, key) in zip(states, expected):
    idx = order.index(key)
    assert st["step"] == step, st["step"]
    assert st["hash"] == "#" + key, st["hash"]
    assert st["img"] == img_for[key], st["img"]
    assert st["imgLoaded"], step
    assert st["itemTitle"], step
    assert st["counter"] == "%02d" % (idx + 1), st["counter"]
    assert st["pressed"] == ["true" if j == idx else "false" for j in range(5)], st["pressed"]
    assert st["dots"] == ["true" if j == idx else "false" for j in range(5)], st["dots"]
    assert st["tags"], step
    assert st["bodyScroll"][0] == st["bodyScroll"][1], st["bodyScroll"]
assert all(u.startswith("file:///") and "/docs/" in u for u in requests), requests
assert all(any(u.endswith(img_for[k]) for u in requests) for k in order)
assert rm_state == {"title": rm_state["title"], "pressed": ["false", "false", "true", "false", "false"]}, rm_state
assert m_initial["scrollW"] == m_initial["clientW"], m_initial
assert m_table["scrollW"] == m_table["clientW"], m_table
assert m_scroll["y"] > 0, m_scroll
assert 0 <= m_scroll["stageTop"] < 300, m_scroll
assert m_table["title"], m_table

(ROOT / "shots" / "viewer_check" / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({
    "ok": True,
    "steps": [s["step"] for s in states],
    "requests": len(requests),
    "errors": errors,
    "reduced_motion_pressed": rm_state["pressed"],
    "mobile_scroll": m_scroll,
}, ensure_ascii=True))
