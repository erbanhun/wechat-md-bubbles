"""样张查看器回归：5 张样张 × 4 套渲染风格、键盘/深链/减动效/手机窄屏。"""
import json
import pathlib
import sys
from urllib.parse import unquote

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGE = (ROOT / "docs" / "sample-viewer.html").as_uri()
OUT = ROOT / "shots" / "viewer_check"
OUT.mkdir(parents=True, exist_ok=True)

THEMES = ["paper", "minimal", "ink", "night"]
THEME_LABEL = {"paper": "纸感", "minimal": "极简", "ink": "墨白", "night": "夜间"}
THEME_KICKER = {"paper": "PAPER", "minimal": "MINIMAL", "ink": "INK", "night": "NIGHT"}
ORDER = ["right", "left", "code", "table", "inline"]
SLOT = {"right": "right", "left": "left", "code": "code", "table": "table"}
SIDE = {"right": "右侧", "left": "左侧", "code": "右侧", "table": "右侧", "inline": "右侧"}
SIDE_EN = {"right": "RIGHT", "left": "LEFT", "code": "RIGHT", "table": "RIGHT", "inline": "RIGHT"}

TITLES = {
    ("right", "paper"): "右侧 · 浅绿纸卡", ("right", "minimal"): "右侧 · 极简纸卡",
    ("right", "ink"): "右侧 · 墨白纸卡", ("right", "night"): "右侧 · 夜间纸卡",
    ("left", "paper"): "左侧 · 白纸卡", ("left", "minimal"): "左侧 · 极简纸卡",
    ("left", "ink"): "左侧 · 墨白纸卡", ("left", "night"): "左侧 · 夜间纸卡",
    ("code", "paper"): "右侧 · 代码块纸卡", ("code", "minimal"): "右侧 · 极简纸卡",
    ("code", "ink"): "右侧 · 墨白纸卡", ("code", "night"): "右侧 · 夜间纸卡",
    ("table", "paper"): "右侧 · 表格纸卡", ("table", "minimal"): "右侧 · 极简纸卡",
    ("table", "ink"): "右侧 · 墨白纸卡", ("table", "night"): "右侧 · 夜间纸卡",
}
INLINE_TITLE = "短行内 · 原生气泡"
DIMS = {
    ("right", "paper"): (390, 363), ("right", "minimal"): (390, 363), ("right", "ink"): (390, 363), ("right", "night"): (390, 363),
    ("left", "paper"): (464, 321), ("left", "minimal"): (464, 321), ("left", "ink"): (473, 332), ("left", "night"): (464, 321),
    ("code", "paper"): (427, 363), ("code", "minimal"): (427, 363), ("code", "ink"): (435, 363), ("code", "night"): (427, 363),
    ("table", "paper"): (390, 363), ("table", "minimal"): (390, 363), ("table", "ink"): (390, 363), ("table", "night"): (390, 363),
    ("inline", "paper"): (339, 52), ("inline", "minimal"): (339, 52), ("inline", "ink"): (339, 52), ("inline", "night"): (339, 52),
}


def title_of(sample: str, theme: str) -> str:
    return INLINE_TITLE if sample == "inline" else TITLES[(sample, theme)]


def img_of(sample: str, theme: str) -> str:
    if sample == "inline":
        return "screenshots/inline-styles.png"
    return f"screenshots/theme-{theme}-{SLOT[sample]}.png"


def hash_of(sample: str, theme: str) -> str:
    return "#" + sample + ("" if theme == "paper" else "/" + theme)


ALL_IMGS = sorted({img_of(s, t) for s in ORDER for t in THEMES})

report = {}
errors = []
requests = []

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1080}, device_scale_factor=1)
    page.on("console", lambda m: errors.append(f"console {m.type}: {m.text}") if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("request", lambda r: requests.append(r.url))

    def load(url=PAGE):
        page.goto(url, wait_until="networkidle")
        page.wait_for_function(
            "document.getElementById('shot').complete && document.getElementById('shot').naturalWidth > 0 && document.querySelectorAll('#themes .theme-btn').length === 4"
        )
        page.wait_for_timeout(500)

    def state():
        return page.evaluate(
            """() => ({
                title: document.title,
                heading: document.getElementById('title').textContent,
                hash: location.hash,
                counter: document.getElementById('counterNow').textContent,
                kicker: document.getElementById('kicker').textContent,
                mode: document.getElementById('modeLabel').textContent,
                desc: document.getElementById('desc').textContent,
                size: document.getElementById('size').textContent,
                tags: [...document.querySelectorAll('#tags span')].map(e => e.textContent),
                pressed: [...document.querySelectorAll('#index .item')].map(e => e.getAttribute('aria-pressed')),
                itemTitles: [...document.querySelectorAll('#index .item-title')].map(e => e.textContent),
                dots: [...document.querySelectorAll('#dots .dot')].map(e => e.getAttribute('aria-current')),
                themePressed: [...document.querySelectorAll('#themes .theme-btn')].map(e => e.getAttribute('aria-pressed')),
                img: document.getElementById('shot').getAttribute('src'),
                imgLoaded: document.getElementById('shot').complete && document.getElementById('shot').naturalWidth > 0,
                imgNatural: [document.getElementById('shot').naturalWidth, document.getElementById('shot').naturalHeight],
                imgRect: (() => { const r = document.getElementById('shot').getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]; })(),
                stageRect: (() => { const r = document.getElementById('stage').getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]; })(),
                captionRect: (() => { const r = document.getElementById('caption').getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]; })(),
                bodyScroll: [document.documentElement.scrollWidth, document.documentElement.clientWidth, document.documentElement.scrollHeight],
            })"""
        )

    load()
    states = []
    states.append({"step": "initial", **state()})
    page.screenshot(path=str(OUT / "01-paper-right-1440.png"), full_page=True)

    page.click("#themes .theme-btn[data-theme='minimal']")
    page.wait_for_timeout(500)
    states.append({"step": "theme-minimal", **state()})
    page.screenshot(path=str(OUT / "02-minimal-right-1440.png"), full_page=True)

    page.click("#themes .theme-btn[data-theme='ink']")
    page.wait_for_timeout(500)
    states.append({"step": "theme-ink", **state()})
    page.screenshot(path=str(OUT / "03-ink-right-1440.png"), full_page=True)

    page.click("#index .item:nth-child(2)")
    page.wait_for_timeout(500)
    states.append({"step": "ink-left", **state()})
    page.screenshot(path=str(OUT / "04-ink-left-1440.png"), full_page=True)

    page.click("#next")
    page.wait_for_timeout(500)
    states.append({"step": "ink-code", **state()})
    page.screenshot(path=str(OUT / "05-ink-code-1440.png"), full_page=True)

    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(500)
    states.append({"step": "ink-table", **state()})
    page.screenshot(path=str(OUT / "06-ink-table-1440.png"), full_page=True)

    page.click("#dots .dot:nth-child(5)")
    page.wait_for_timeout(500)
    states.append({"step": "ink-inline", **state()})
    page.screenshot(path=str(OUT / "07-ink-inline-1440.png"), full_page=True)

    page.click("#themes .theme-btn[data-theme='night']")
    page.wait_for_timeout(500)
    states.append({"step": "inline-night", **state()})
    page.screenshot(path=str(OUT / "08-night-inline-1440.png"), full_page=True)

    page.click("#index .item:nth-child(4)")
    page.wait_for_timeout(500)
    states.append({"step": "night-table", **state()})
    page.screenshot(path=str(OUT / "09-night-table-1440.png"), full_page=True)

    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(500)
    states.append({"step": "night-inline-again", **state()})
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(500)
    states.append({"step": "wrap-first", **state()})
    page.keyboard.press("ArrowLeft")
    page.wait_for_timeout(500)
    page.keyboard.press("ArrowLeft")
    page.wait_for_timeout(500)
    states.append({"step": "wrap-back", **state()})

    # Focus visibility on the active theme button (keyboard reachable)
    page.focus("#themes .theme-btn[data-theme='night']")
    page.keyboard.press("Shift+Tab")
    page.wait_for_timeout(200)
    focused = page.evaluate("() => document.activeElement ? (document.activeElement.id || document.activeElement.getAttribute('data-theme') || document.activeElement.className) : null")

    # Hash deep link with a non-default style (ink left card also has different dimensions)
    load(PAGE + "#left/ink")
    states.append({"step": "hash-left-ink", **state()})
    page.screenshot(path=str(OUT / "10-hash-ink-left-1440.png"), full_page=True)

    # Unknown hash falls back to the default paper/right and canonicalizes
    load(PAGE + "#nope/bogus")
    states.append({"step": "hash-fallback", **state()})

    # Reduced motion: sample + theme still switch immediately
    ctx = browser.new_context(viewport={"width": 1440, "height": 1080}, reduced_motion="reduce")
    rp = ctx.new_page()
    rp.goto(PAGE, wait_until="networkidle")
    rp.wait_for_timeout(500)
    rp.click("#index .item:nth-child(3)")
    rp.wait_for_timeout(150)
    rp.click("#themes .theme-btn[data-theme='minimal']")
    rp.wait_for_timeout(150)
    rm_state = rp.evaluate(
        """() => ({
            title: document.title,
            heading: document.getElementById('title').textContent,
            hash: location.hash,
            img: document.getElementById('shot').getAttribute('src'),
            pressed: [...document.querySelectorAll('#index .item')].map(e => e.getAttribute('aria-pressed')),
            themePressed: [...document.querySelectorAll('#themes .theme-btn')].map(e => e.getAttribute('aria-pressed')),
        })"""
    )
    ctx.close()

    # Mobile: no overflow, theme bar fits, style switch + sample auto scroll still work
    mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    mp = mctx.new_page()
    mp.goto(PAGE, wait_until="networkidle")
    mp.wait_for_function("document.getElementById('shot').complete && document.getElementById('shot').naturalWidth > 0")
    mp.wait_for_timeout(700)
    m_initial = mp.evaluate(
        """() => {
            const r = document.getElementById('stage').getBoundingClientRect();
            const c = document.getElementById('caption').getBoundingClientRect();
            return {
                scrollW: document.documentElement.scrollWidth,
                clientW: document.documentElement.clientWidth,
                stage: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)],
                caption: [Math.round(c.x), Math.round(c.y), Math.round(c.width), Math.round(c.height)],
                themeRects: [...document.querySelectorAll('#themes .theme-btn')].map(e => { const q = e.getBoundingClientRect(); return [Math.round(q.x), Math.round(q.right), Math.round(q.top), Math.round(q.bottom)]; }),
                themeBar: (() => { const q = document.querySelector('.theme-bar').getBoundingClientRect(); return [Math.round(q.x), Math.round(q.right), Math.round(q.top), Math.round(q.bottom)]; })(),
            };
        }"""
    )
    mp.screenshot(path=str(OUT / "11-mobile-paper-390.png"), full_page=True)
    mp.click("#themes .theme-btn[data-theme='night']")
    mp.wait_for_timeout(700)
    m_theme = mp.evaluate(
        "() => ({hash: location.hash, img: document.getElementById('shot').getAttribute('src'), heading: document.getElementById('title').textContent, themePressed: [...document.querySelectorAll('#themes .theme-btn')].map(e => e.getAttribute('aria-pressed')), scrollW: document.documentElement.scrollWidth, clientW: document.documentElement.clientWidth})"
    )
    mp.screenshot(path=str(OUT / "12-mobile-night-right-390.png"), full_page=True)
    mp.click("#index .item:nth-child(4)")
    mp.wait_for_timeout(900)
    m_scroll = mp.evaluate("() => ({ y: Math.round(window.scrollY), stageTop: Math.round(document.getElementById('stage').getBoundingClientRect().top), hash: location.hash, img: document.getElementById('shot').getAttribute('src'), heading: document.getElementById('title').textContent })")
    mp.screenshot(path=str(OUT / "13-mobile-night-table-viewport.png"))
    mp.screenshot(path=str(OUT / "14-mobile-night-table-390.png"), full_page=True)
    m_table = mp.evaluate(
        "() => { const r = document.getElementById('shot').getBoundingClientRect(); return {scrollW: document.documentElement.scrollWidth, clientW: document.documentElement.clientWidth, img: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)], title: document.getElementById('title').textContent, imgNatural: [document.getElementById('shot').naturalWidth, document.getElementById('shot').naturalHeight]}; }"
    )
    mctx.close()

    browser.close()

report["states"] = states
report["errors"] = errors
report["requests"] = requests
report["focused_after_shift_tab"] = focused
report["reduced_motion"] = rm_state
report["mobile"] = {"initial": m_initial, "theme": m_theme, "table": m_table}
report["mobile_auto_scroll"] = m_scroll

# ── 验收断言 ─────────────────────────────────────────────
expected = [
    ("initial", "right", "paper"),
    ("theme-minimal", "right", "minimal"),
    ("theme-ink", "right", "ink"),
    ("ink-left", "left", "ink"),
    ("ink-code", "code", "ink"),
    ("ink-table", "table", "ink"),
    ("ink-inline", "inline", "ink"),
    ("inline-night", "inline", "night"),
    ("night-table", "table", "night"),
    ("night-inline-again", "inline", "night"),
    ("wrap-first", "right", "night"),
    ("wrap-back", "table", "night"),
    ("hash-left-ink", "left", "ink"),
    ("hash-fallback", "right", "paper"),
]
assert not errors, errors
assert len(states) == len(expected), (len(states), len(expected))
for st, (step, sample, theme) in zip(states, expected):
    idx = ORDER.index(sample)
    title = title_of(sample, theme)
    w, h = DIMS[(sample, theme)]
    assert st["step"] == step, st["step"]
    assert st["heading"] == title, (step, st["heading"], title)
    assert st["title"] == title + " · 样张柜", (step, st["title"])
    assert st["hash"] == hash_of(sample, theme), (step, st["hash"], hash_of(sample, theme))
    assert st["img"] == img_of(sample, theme), (step, st["img"], img_of(sample, theme))
    assert st["imgLoaded"] and tuple(st["imgNatural"]) == (w, h), (step, st["imgNatural"], (w, h))
    assert st["size"] == f"样张 {w} × {h} px", (step, st["size"])
    assert st["counter"] == "%02d" % (idx + 1), st["counter"]
    assert st["pressed"] == ["true" if j == idx else "false" for j in range(5)], (step, st["pressed"])
    assert st["dots"] == ["true" if j == idx else "false" for j in range(5)], (step, st["dots"])
    assert st["themePressed"] == ["true" if t == theme else "false" for t in THEMES], (step, st["themePressed"])
    assert st["itemTitles"] == [title_of(s, theme) for s in ORDER], (step, st["itemTitles"])
    if sample == "inline":
        assert st["tags"] == ["原生气泡", "右侧", "行内样式"], (step, st["tags"])
        assert st["kicker"] == "BUBBLE · NATIVE" and st["mode"] == "右侧消息 · 原生气泡模式", (step, st["kicker"], st["mode"])
        if theme == "paper":
            assert "四套渲染风格下看起来都一样" in st["desc"], (step, st["desc"])
        else:
            assert "「" + THEME_LABEL[theme] + "」只作用于纸卡样张" in st["desc"], (step, st["desc"])
    else:
        assert st["tags"] == [THEME_LABEL[theme], SIDE[sample]] + {
            "right": ["列表 / 引用"], "left": ["代码块 / 公式"], "code": ["代码块 / 步骤"], "table": ["表格"],
        }[sample], (step, st["tags"])
        assert st["kicker"] == THEME_KICKER[theme] + " · " + SIDE_EN[sample], (step, st["kicker"])
        assert st["mode"] == SIDE[sample] + "消息 · 纸卡模式", (step, st["mode"])
        if theme == "ink":
            assert "米白纸底" in st["desc"], (step, st["desc"])
        elif theme == "minimal":
            assert "去掉书脊与投影" in st["desc"], (step, st["desc"])
        elif theme == "night":
            assert "深墨绿卡面" in st["desc"], (step, st["desc"])
    assert st["bodyScroll"][0] == st["bodyScroll"][1], (step, st["bodyScroll"])

# 所有图片都是本地 docs/ 下的文件，且 17 张样张图都被实际请求过
local = [u for u in requests if u.startswith("file:///") and "/docs/" in u]
assert len(local) == len(requests), [u for u in requests if u not in local]
wanted = [img_of(s, t) for s in ORDER for t in THEMES]
seen = [unquote(u) for u in requests]
for rel in wanted:
    assert any(u.endswith(rel) for u in seen), ("not requested", rel)

assert rm_state == {
    "title": "右侧 · 极简纸卡 · 样张柜",
    "heading": "右侧 · 极简纸卡",
    "hash": "#code/minimal",
    "img": "screenshots/theme-minimal-code.png",
    "pressed": ["false", "false", "true", "false", "false"],
    "themePressed": ["false", "true", "false", "false"],
}, rm_state

assert m_initial["scrollW"] == m_initial["clientW"], m_initial
assert m_initial["themeBar"][0] >= 0 and m_initial["themeBar"][1] <= m_initial["clientW"], m_initial
assert all(x[0] >= 0 and x[1] <= m_initial["clientW"] for x in m_initial["themeRects"]), m_initial
assert m_theme["hash"] == "#right/night", m_theme
assert m_theme["img"] == "screenshots/theme-night-right.png" and m_theme["heading"] == "右侧 · 夜间纸卡", m_theme
assert m_theme["themePressed"] == ["false", "false", "false", "true"], m_theme
assert m_theme["scrollW"] == m_theme["clientW"], m_theme
assert m_table["scrollW"] == m_table["clientW"], m_table
assert m_table["title"] == "右侧 · 夜间纸卡" and m_table["imgNatural"] == [390, 363], m_table
assert m_scroll["y"] > 0, m_scroll
assert 0 <= m_scroll["stageTop"] < 300, m_scroll
assert m_scroll["hash"] == "#table/night" and m_scroll["img"] == "screenshots/theme-night-table.png", m_scroll

(ROOT / "shots" / "viewer_check" / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({
    "ok": True,
    "steps": [s["step"] for s in states],
    "requests": len(requests),
    "unique_images": len(wanted),
    "errors": errors,
    "reduced_motion": rm_state,
    "mobile_auto_scroll": m_scroll,
    "mobile_theme_rects": m_initial["themeRects"],
}, ensure_ascii=True))
