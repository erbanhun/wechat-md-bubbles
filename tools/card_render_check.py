# -*- coding: utf-8 -*-
"""离线验证纸卡（renderCard）：布局、透明区域、擦除底色、回退条件。不操作微信。"""
import io
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright
from app.markdown_detect import detect_markdown, choose_body_width, should_use_card
from app.renderer import build_palette

OUT = ROOT / "shots"
OUT.mkdir(exist_ok=True)

SAMPLES = {
    "list": "## 出行清单\n\n- **证件**：身份证、护照\n- **电子**：充电宝、转换插头\n- 外套 + 围巾（晚上降温）\n\n> 出门前再看一眼天气。",
    "code": "### 修复思路\n\n用 `UIAutomation` 轮询气泡，超过阈值时用纸卡替换。\n\n```python\ndef add(a, b):\n    return a + b\n```\n\n1. 读取气泡\n2. 渲染 PNG\n3. 分层贴上去",
    "table": "### 两路调研结论\n\n| 路线 | 成本 | 维护 |\n| --- | --- | --- |\n| 换客户端 | 高 | 低 |\n| 外部覆盖层 | 中 | 中 |\n| 改协议/插件 | 很高 | 高 |",
    "inline": "**重点**看 `app/main.py`，~~旧方案~~ 换 [新方案](https://example.com)。",
    "mixed": "## Markdown 测试\n\n这次把 **复杂排版** 放到浅绿纸卡里，配合 `行内代码` 和 [链接](https://example.com)。\n\n- 修改气泡不截断\n- 支持列表 / 表格 / 公式\n- 不注入微信进程\n\n公式：$E=mc^2$；行内样式保留。\n\n```json\n{\"card\": true, \"density\": \"normal\"}\n```",
}

# 微信当前实测位置：气体报 342x318，气泡左上 (1656,374)，下/右空间
RIGHT_GEOM = {
    "maxCardWidth": 600,
    "maxCardHeight": 330,
    "nativeWidth": 342,
    "nativeHeight": 318,
    "eraseLeft": 3,
    "eraseRight": 5,
    "eraseTop": 2,
    "eraseBottom": 3,
    "shadowPad": 8,
    "chatBg": "#f5f5f5",
}
LEFT_GEOM = {
    "maxCardWidth": 600,
    "maxCardHeight": 330,
    "nativeWidth": 188,
    "nativeHeight": 38,
    "eraseLeft": 5,
    "eraseRight": 3,
    "eraseTop": 2,
    "eraseBottom": 3,
    "shadowPad": 8,
    "chatBg": "#ededed",
}

pal, theme = build_palette((149, 236, 105), False)
pal_plain, theme_plain = build_palette((255, 255, 255), False)
print("theme", theme, "cardBgRight", pal.get("cardBgRight"), "cardBgLeft", pal_plain.get("cardBgLeft"), flush=True)

results = {}
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True, args=[
        "--hide-scrollbars", "--force-color-profile=srgb", "--disable-lcd-text", "--font-render-hinting=none",
    ])
    ctx = browser.new_context(viewport={"width": 1000, "height": 1300}, device_scale_factor=1)
    page = ctx.new_page()
    requests = []
    page.on("request", lambda r: requests.append(r.url))
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((ROOT / "assets" / "bubble.html").as_uri(), wait_until="load")
    page.wait_for_function("window.__ready === true")

    for name, text in SAMPLES.items():
        info = detect_markdown(text)
        eligible = should_use_card(info, text)
        print("eligible", name, eligible, flush=True)
        assert eligible is (name != "inline"), (name, eligible)
        side = "left" if name == "mixed" else "right"
        geom = dict(LEFT_GEOM if side == "left" else RIGHT_GEOM)
        opts = dict(text=text, side=side, palette=(pal_plain if side == "left" else pal), theme=theme_plain if side == "left" else theme,
                    useMath="math" in info.features, **geom)
        t0 = time.time()
        r = page.evaluate("(o) => window.renderCard(o)", opts)
        ms = int((time.time() - t0) * 1000)
        print("\n==", name, "md=", info.is_markdown, "lvl=", info.complex_level, "feat=", sorted(info.features), "->", r, f"{ms}ms", flush=True)
        results[name] = {"render": r, "opts": {k: v for k, v in opts.items() if k not in ("text", "palette")}, "ms": ms}
        if not r.get("fits"):
            print("   FALLBACK neededHeight=", r.get("neededHeight"), "maxHeight=", r.get("maxHeight"), flush=True)
            continue
        w, h = int(r["width"]), int(r["height"])
        page.set_viewport_size({"width": max(w + 60, 200), "height": max(h + 60, 200)})
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(null))))")
        png = OUT / ("card_%s.png" % name)
        bb = page.locator("#scene").bounding_box()
        clip = {"x": int(bb["x"]), "y": int(bb["y"]), "width": w, "height": h}
        page.screenshot(path=str(png), omit_background=True, type="png", clip=clip)
        im = Image.open(png).convert("RGBA")
        assert im.size == (w, h), (im.size, (w, h))
        # 渲染器实际走 locator.screenshot(omit_background=True)，这里同步校验它同样能保留透明
        loc_png = OUT / ("card_%s_locator.png" % name)
        page.locator("#scene").screenshot(path=str(loc_png), omit_background=True, type="png")
        im_loc = Image.open(loc_png).convert("RGBA")
        assert im_loc.size == (w, h), (im_loc.size, (w, h))
        loc_ext = im_loc.getchannel("A").getextrema()
        print("   locator alpha", loc_ext, "mode", Image.open(loc_png).mode, flush=True)
        # 几何不变量
        eL, eR, eT, eB, pad, nw, nh = (geom["eraseLeft"], geom["eraseRight"], geom["eraseTop"], geom["eraseBottom"],
                                        geom["shadowPad"], geom["nativeWidth"], geom["nativeHeight"])
        W, H = int(r["bodyWidth"]), int(r["bodyHeight"])
        if side == "right":
            exp_minX = min(-eL, nw - W - pad)
            exp_maxX = nw + eR
        else:
            exp_minX = -eL
            exp_maxX = max(nw + eR, W + pad)
        exp_minY, exp_maxY = -eT, max(nh + eB, H + pad)
        exp = (exp_maxX - exp_minX, exp_maxY - exp_minY)
        print("   scene", im.size, "expected", exp, "origin", (r["originDx"], r["originDy"]), "body", (W, H), "density", r["density"], flush=True)
        assert im.size == exp, "scene size mismatch"
        assert (r["originDx"], r["originDy"]) == (exp_minX, exp_minY)
        # 透明/擦除规则：
        # - 场景正好等于“原生气泡 + 擦除边”时整张不透明（底色 chatBg 完全盖掉原生气泡）；
        # - 卡片比原生气泡更大时，外侧的阴影留白（pad）保持透明，不能遮住相邻消息。
        alpha_min, alpha_max = im.getchannel("A").getextrema()
        extends = (exp_maxX > nw + eR) or (exp_maxY > nh + eB) or (exp_minX < -eL)
        corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
        corners_rgba = [im.getpixel(pt) for pt in corners]
        print("   mode", Image.open(png).mode, "alpha", (alpha_min, alpha_max), "extends", extends, "corners", corners_rgba, flush=True)
        if extends:
            assert alpha_min == 0, "超出擦除区的留白必须透明"
            assert loc_ext[0] == 0, "locator screenshot lost transparency"
        # 原生气泡角部不允许残留原生绿/白：如果卡片没盖住、擦除区也必须用采样底色盖住
        bg_ok = (245, 245, 245) if side == "right" else (237, 237, 237)
        px = int(nw - 3 - exp_minX)
        py = int(nh + eB - 3 - exp_minY)
        corner_px = im.getpixel((min(w - 1, px), min(h - 1, py)))
        print("   native-bubble corner pixel", corner_px, "bg_ok", bg_ok, flush=True)
        assert corner_px[3] == 255
        if (side == "right" and W < nw) or (side == "left" and W < nw):
            # 卡片比原生气泡窄：与卡片同侧对齐，另一侧的圆角必须被擦除为聊天底色
            probe = (1, 1) if side == "right" else (w - 2, 1)
            pv = im.getpixel(probe)
            print("   uncovered native corner", probe, pv, flush=True)
            assert pv[:3] == bg_ok, pv
        # 视图：模拟微信聊天底色 + 原生气泡绿块，确认擦除区无缝
        bg = Image.new("RGBA", (w + 40, h + 40), (237, 237, 237, 255))
        d = ImageDraw.Draw(bg)
        ox, oy = 20 - int(r["originDx"]), 20 - int(r["originDy"])
        bubble_col = (149, 236, 105, 255) if side == "right" else (255, 255, 255, 255)
        d.rounded_rectangle([ox, oy, ox + nw, oy + nh], radius=8, fill=bubble_col)
        bg.alpha_composite(im, (20, 20))
        bg.convert("RGB").save(OUT / ("card_%s_view.png" % name))

    # 回退场景：高度给得很小，应返回 fits=false，不抛错
    long_text = SAMPLES["mixed"]
    small = dict(RIGHT_GEOM, maxCardHeight=80)
    r = page.evaluate("(o) => window.renderCard(o)", dict(text=long_text, side="right", palette=pal, theme=theme, useMath=True, **small))
    print("\n== forced-fallback ->", r, flush=True)
    assert r["fits"] is False and r["neededHeight"] > 80
    results["fallback"] = r

    bad = [u for u in requests if not u.startswith("file:")]
    print("\nnon-file requests:", bad, "total=", len(requests), flush=True)
    print("page errors:", errors, flush=True)
    assert not bad and not errors
    browser.close()

(OUT / "card_check.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
print("CARD_CHECK_OK", flush=True)
