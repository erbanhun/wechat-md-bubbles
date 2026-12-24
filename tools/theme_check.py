# -*- coding: utf-8 -*-
"""离线验证渲染风格（主题）：目录/配置、对比度、托盘菜单、四套风格渲染。不操作微信。

运行：python tools/theme_check.py
输出：shots/theme_check/*.png 与 report.json；全部通过打印 THEME_CHECK_OK。
"""
from __future__ import annotations

import io
import json
import logging
import os
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
logging.basicConfig(level=logging.WARNING, format="[log] %(levelname)s %(name)s: %(message)s")

from app import config, themes
from app.renderer import build_palette, contrast_ratio

OUT = ROOT / "shots" / "theme_check"
OUT.mkdir(parents=True, exist_ok=True)
REPORT: dict = {"themes": list(themes.theme_ids()), "config": {}, "contrast": {}, "tray": {}, "render": {}}

CARD_KEYS = [
    "cardBgLeft", "cardBgRight", "cardBorderLeft", "cardBorderRight", "cardAccent",
    "cardAccentSoft", "cardText", "cardStrong", "cardMuted", "cardLink", "cardLinkLine",
    "cardInlineBg", "cardInlineText", "cardCodeBg", "cardCodeText", "cardCodeBorder",
    "cardCodeLabel", "cardQuoteBg", "cardQuoteText", "cardQuoteBar", "cardTableLine",
    "cardTableLineSoft", "cardTableHeadBg", "cardTableStripe", "cardHr", "cardShadow",
    "cardShadowSoft",
]


def _env(value):
    if value is None:
        os.environ.pop(themes.ENV_THEME, None)
    else:
        os.environ[themes.ENV_THEME] = value


# --------------------------------------------------------------------------- colors
def parse_color(value: str, bg: tuple[int, int, int] | None = None) -> tuple[int, int, int]:
    """解析 #rgb/#rrggbb/rgb()/rgba()；带 alpha 且给出 bg 时合成到 bg 上。"""
    s = value.strip()
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        if len(h) != 6:
            raise ValueError(f"bad hex color: {value!r}")
        rgb = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        alpha = 1.0
    else:
        m = re.fullmatch(r"rgba?\(([^)]+)\)", s)
        if not m:
            raise ValueError(f"bad color: {value!r}")
        parts = [p.strip() for p in m.group(1).split(",")]
        rgb = tuple(int(round(float(x))) for x in parts[:3])
        alpha = float(parts[3]) if len(parts) > 3 else 1.0
    if alpha < 1.0:
        if bg is None:
            raise ValueError(f"translucent color needs bg: {value!r}")
        rgb = tuple(int(round(rgb[i] * alpha + bg[i] * (1 - alpha))) for i in range(3))
    return rgb  # type: ignore[return-value]


def require_contrast(tag: str, fg: str, bg: str | tuple[int, int, int], minimum: float, bg_under=None) -> float:
    """计算（必要时先合成）对比度并断言阈值。"""
    if isinstance(bg, str):
        bg_rgb = parse_color(bg)
    else:
        bg_rgb = bg
    under_rgb = parse_color(bg_under, bg_rgb) if isinstance(bg_under, str) and bg_under.startswith("rgba") else bg_rgb
    bg_rgb = under_rgb  # type: ignore[assignment]
    fg_rgb = parse_color(fg, bg_rgb)
    ratio = contrast_ratio(fg_rgb, bg_rgb)
    if ratio + 1e-9 < minimum:
        raise AssertionError(f"对比度不足 {tag}: {ratio:.2f} < {minimum} ({fg} on {bg})")
    return ratio


# --------------------------------------------------------------------------- catalog/config
def check_catalog() -> None:
    assert themes.theme_ids() == ("paper", "minimal", "ink", "night")
    assert [t.label for t in themes.THEMES] == ["纸感（默认）", "极简", "墨白", "夜间"]
    assert [t.code_theme for t in themes.THEMES] == ["dark", "light", "light", "dark"]
    assert themes.normalize_theme(" NIGHT ") == "night"
    assert themes.normalize_theme("bogus") == "paper"
    assert themes.normalize_theme(None) == "paper"
    assert themes.normalize_theme(123) == "paper"  # type: ignore[arg-type]
    assert themes.theme_label("ink") == "墨白"
    assert themes.theme_label("bogus") == "纸感（默认）"
    assert themes.is_valid_theme("minimal") and not themes.is_valid_theme("bogus")
    print("ok 目录：4 套风格 / 顺序 / 名称 / 归一化", flush=True)


def check_config() -> None:
    original = config.SETTINGS_FILE
    saved_env = os.environ.get(themes.ENV_THEME)
    logging.getLogger("wmd.themes").setLevel(logging.CRITICAL)  # 故意制造错误配置时不刷屏
    try:
        with tempfile.TemporaryDirectory(prefix="wmd_theme_") as td:
            cfg = Path(td) / "config.json"
            config.SETTINGS_FILE = cfg
            _env(None)
            assert themes.load_theme() == "paper", "缺省应为 paper"
            REPORT["config"]["default"] = "paper"

            assert themes.save_theme("minimal") is True
            assert json.loads(cfg.read_text("utf-8")) == {"render_theme": "minimal"}
            assert themes.load_theme() == "minimal"
            assert not Path(str(cfg) + ".tmp").exists()

            # 保留其他键（未来偏好/注释字段不被覆盖）
            cfg.write_text(json.dumps({"render_theme": " Ink ", "note": "保留我", "n": 1}, ensure_ascii=False), "utf-8")
            assert themes.load_theme() == "ink"
            assert themes.save_theme("night") is True
            data = json.loads(cfg.read_text("utf-8"))
            assert data == {"render_theme": "night", "note": "保留我", "n": 1}, data
            assert themes.load_theme() == "night"

            # 环境变量优先级：合法时覆盖配置，非法时忽略并回退配置
            _env("minimal")
            assert themes.load_theme() == "minimal"
            _env("bogus")
            assert themes.load_theme() == "night"
            _env(None)

            # 非法配置值 / 非对象 / 损坏文件 → 默认 paper，且应用不崩
            cfg.write_text(json.dumps({"render_theme": "violet"}), "utf-8")
            assert themes.load_theme() == "paper", "非法配置值应回退 paper"
            cfg.write_text("[]", "utf-8")
            assert themes.load_theme() == "paper"
            cfg.write_text("{not json", "utf-8")
            assert themes.load_theme() == "paper"
            # 损坏文件下保存：覆盖并恢复为合法配置
            assert themes.save_theme("ink") is True
            assert json.loads(cfg.read_text("utf-8")) == {"render_theme": "ink"}

            # 拒绝写入未知主题，且不动原文件
            before = cfg.read_text("utf-8")
            assert themes.save_theme("violet") is False
            assert cfg.read_text("utf-8") == before

            # 无父目录时自动创建
            nested = Path(td) / "nested" / "dir" / "config.json"
            assert themes.save_theme("minimal", path=nested) is True
            assert themes.load_theme(path=nested) == "minimal"

            # 恢复默认路径 patch 后：不传 path 的 load/save 使用 config.SETTINGS_FILE
            config.SETTINGS_FILE = cfg
            cfg.unlink()
            assert themes.load_theme() == "paper"
            assert themes.save_theme("ink") is True
            assert themes.load_theme() == "ink"

            REPORT["config"].update({
                "persist": True, "env_override": True, "invalid_fallback": True,
                "preserve_other_keys": True, "corrupted_recover": True,
            })
            print("ok 配置：缺省/持久化/保留键/环境变量/非法回退/损坏恢复/拒绝非法写入", flush=True)
    finally:
        config.SETTINGS_FILE = original
        _env(saved_env)
        logging.getLogger("wmd.themes").setLevel(logging.NOTSET)


# --------------------------------------------------------------------------- contrast & palettes
def check_palettes() -> None:
    card_contrast = {}
    for style in themes.theme_ids():
        style_rows = {}
        for chat_dark in (False, True):
            pan, _theme = build_palette((149, 236, 105), chat_dark, style)
            missing = [k for k in CARD_KEYS if k not in pan]
            assert not missing, (style, missing)
            assert pan["bubbleBg"] == "#95ec69"
            for side in ("Left", "Right"):
                bg = parse_color(pan["cardBg" + side])
                quote_bg = parse_color(pan["cardQuoteBg"], bg)
                inline_bg = parse_color(pan["cardInlineBg"], bg)
                head_bg = parse_color(pan["cardTableHeadBg"], bg)
                code_bg_str = pan["cardCodeBg"]
                checks = {
                    "text": (pan["cardText"], bg, 7.0),
                    "strong": (pan["cardStrong"], bg, 7.0),
                    "muted": (pan["cardMuted"], bg, 4.5),
                    "link": (pan["cardLink"], bg, 4.5),
                    "inline": (pan["cardInlineText"], inline_bg, 4.5),
                    "code": (pan["cardCodeText"], code_bg_str, 7.0),
                    "codeLabel": (pan["cardCodeLabel"], code_bg_str, 4.5),
                    "quote": (pan["cardQuoteText"], quote_bg, 4.5),
                    "headText": (pan["cardText"], head_bg, 7.0),
                    "accentSoft": (pan["cardAccentSoft"], bg, 3.0),
                }
                ratios = {}
                for name, (fg, background, minimum) in checks.items():
                    ratios[name] = round(require_contrast(f"{style}/{side}/{name}", fg, background, minimum), 2)
                # 同一个色值在 binary RGB 下颜色略有差异；单独记录左卡结果
                style_rows[f"{'dark' if chat_dark else 'light'}/{side}"] = ratios
        card_contrast[style] = style_rows
    REPORT["contrast"] = card_contrast

    # 气泡/行内调色板与卡主题解耦：任意主题下绿气泡仍用深色字、暗气泡仍用浅色字
    for style in themes.theme_ids():
        pan_g, theme_g = build_palette((149, 236, 105), True, style)
        assert theme_g == "light" and pan_g["text"] == "#111111", (style, theme_g)
        pan_d, theme_d = build_palette((40, 40, 40), False, style)
        assert theme_d == "dark" and pan_d["text"] == "#ececec", (style, theme_d)

    # paper 随聊天背景切换浅/暗纸面；其余三套固定
    def card_bg(style, dark):
        return build_palette((149, 236, 105), dark, style)[0]["cardBgLeft"]

    assert (card_bg("paper", False), card_bg("paper", True)) == ("#ffffff", "#242927")
    assert (card_bg("minimal", False), card_bg("minimal", True)) == ("#fcfcfa", "#fcfcfa")
    assert (card_bg("ink", False), card_bg("ink", True)) == ("#fffdf7", "#fffdf7")
    assert (card_bg("night", False), card_bg("night", True)) == ("#1e2421", "#1e2421")
    # 未知识别 id 与 paper 完全一致
    assert build_palette((149, 236, 105), True, "bogus") == build_palette((149, 236, 105), True, "paper")
    # 代码底色亮/暗：minimal/ink 浅底，paper(默认浅色聊天)/night 深底
    for style, expect_light in (("minimal", True), ("ink", True), ("night", False)):
        pan, _ = build_palette((149, 236, 105), False, style)
        code_rgb = parse_color(pan["cardCodeBg"])
        lum = sum(c / 255 for c in code_rgb) / 3
        assert (lum > 0.8) is expect_light, (style, code_rgb)
    print("ok 调色板：四主题 × 明暗 × 左右对比度全部过线；气泡调色板独立；paper 随聊天明暗", flush=True)


# --------------------------------------------------------------------------- tray & poller
def check_tray_and_poller() -> None:
    from app.main import Poller
    from app.tray import Tray

    original = config.SETTINGS_FILE
    saved_env = os.environ.get(themes.ENV_THEME)
    try:
        with tempfile.TemporaryDirectory(prefix="wmd_tray_") as td:
            cfg = Path(td) / "config.json"
            config.SETTINGS_FILE = cfg
            _env("paper")
            p = Poller()
            try:
                assert p.theme_id == "paper" and p._active_theme == "paper"
                tray = Tray(p)
                menu = tray.icon.menu.items
                texts = [it.text for it in menu]
                assert texts == ["暂停渲染 / 继续渲染", "刷新（重新检测）", "- - - -", "渲染风格", "- - - -", "打开日志目录", "退出"], texts
                theme_item = [it for it in menu if it.text == "渲染风格"][0]
                children = list(theme_item._action.items)  # noqa: SLF001
                assert [it.text for it in children] == [t.label for t in themes.THEMES]
                assert all(it.radio and it.checked is not None for it in children)
                for it, theme in zip(children, themes.THEMES):
                    assert it.checked is (theme.id == "paper")

                night = [it for it in children if it.text == "夜间"][0]
                night(tray.icon)  # 等同于用户点击托盘菜单项
                assert p.theme_id == "night", p.theme_id
                assert p._active_theme == "paper", "主题应在下一帧 Poller 心跳里生效并清缓存"
                assert json.loads(cfg.read_text("utf-8")) == {"render_theme": "night"}
                assert night.checked is True
                assert [it.text for it in children if it.checked] == ["夜间"]

                # 直接切换与托盘相同：下一帧前 _active_theme 仍落后，文件已持久化
                p.set_theme("minimal")
                assert p.theme_id == "minimal" and p._active_theme == "paper"
                assert json.loads(cfg.read_text("utf-8")) == {"render_theme": "minimal"}

                # “重启”：新 Poller 读取刚保存的配置
                _env(None)
                p2 = Poller()
                assert p2.theme_id == "minimal", p2.theme_id
                # 环境变量临时覆盖（不写配置）
                _env("ink")
                p3 = Poller()
                assert p3.theme_id == "ink", p3.theme_id
                assert json.loads(cfg.read_text("utf-8")) == {"render_theme": "minimal"}
                p4 = Poller()
                p4.stop_event.set()
                REPORT["tray"] = {
                    "menu": texts,
                    "theme_labels": [it.text for it in children],
                    "click_night": "persisted + checked updated; active applied next tick",
                    "restart_default": "minimal",
                    "env_override": "ink",
                }
                print("ok 托盘/Poller：菜单结构、单选勾选、点击切换落盘、重启读取配置、环境变量覆盖", flush=True)
            finally:
                p.stop_event.set()
    finally:
        config.SETTINGS_FILE = original
        _env(saved_env)


# --------------------------------------------------------------------------- offline render
SAMPLES = {
    "list": "## 出行清单\n\n- **证件**：身份证、护照\n- **电子**：充电宝、转换插头\n- 外套 + 围巾（晚上降温）\n\n> 出门前再看一眼天气。",
    "code": "### 修复思路\n\n用 `UIAutomation` 轮询气泡，超过阈值时用纸卡替换。\n\n```python\ndef add(a, b):\n    return a + b\n```\n\n1. 读取气泡\n2. 渲染 PNG\n3. 分层贴上去",
    "table": "### 两路调研结论\n\n| 路线 | 成本 | 维护 |\n| --- | --- | --- |\n| 换客户端 | 高 | 低 |\n| 外部覆盖层 | 中 | 中 |\n| 改协议/插件 | 很高 | 高 |",
    "mixed": "## Markdown 测试\n\n这次把 **复杂排版** 放到浅绿纸卡里，配合 `行内代码` 和 [链接](https://example.com)。\n\n- 修改气泡不截断\n- 支持列表 / 表格 / 公式\n- 不注入微信进程\n\n公式：$E=mc^2$；行内样式保留。\n\n```json\n{\"card\": true, \"density\": \"normal\"}\n```",
}
RIGHT_GEOM = {
    "maxCardWidth": 600, "maxCardHeight": 330, "nativeWidth": 342, "nativeHeight": 318,
    "eraseLeft": 3, "eraseRight": 5, "eraseTop": 2, "eraseBottom": 3,
    "shadowPad": 8, "chatBg": "#f5f5f5",
}
LEFT_GEOM = {
    "maxCardWidth": 600, "maxCardHeight": 330, "nativeWidth": 188, "nativeHeight": 38,
    "eraseLeft": 5, "eraseRight": 3, "eraseTop": 2, "eraseBottom": 3,
    "shadowPad": 8, "chatBg": "#ededed",
}
INLINE_TEXT = "**重点**看 `app/main.py`，~~旧方案~~ 换 [新方案](https://example.com)。"


def check_render() -> None:
    from PIL import Image
    from playwright.sync_api import sync_playwright
    from app.markdown_detect import detect_markdown, should_use_card

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, args=[
            "--hide-scrollbars", "--force-color-profile=srgb", "--disable-lcd-text", "--font-render-hinting=none",
        ])
        ctx = browser.new_context(viewport={"width": 1000, "height": 1300}, device_scale_factor=1)
        page = ctx.new_page()
        requests: list[str] = []
        errors: list[str] = []
        page.on("request", lambda r: requests.append(r.url))
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto((ROOT / "assets" / "bubble.html").as_uri(), wait_until="load")
        page.wait_for_function("window.__ready === true")

        style_expect = {
            "paper": {"radius": "12px", "shadow": True, "serif": False, "spine": "3px", "hljs": "dark"},
            "minimal": {"radius": "10px", "shadow": False, "serif": False, "spine": "1px", "hljs": "light"},
            "ink": {"radius": "3px", "shadow": False, "serif": True, "spine": "1px", "hljs": "light"},
            "night": {"radius": "12px", "shadow": True, "serif": False, "spine": "3px", "hljs": "dark"},
        }

        for style in themes.theme_ids():
            exp = style_expect[style]
            REPORT["render"][style] = {"samples": {}, "inline": {}}
            for name, text in SAMPLES.items():
                info = detect_markdown(text)
                assert info.is_markdown and should_use_card(info, text), (style, name)
                side = "left" if name == "mixed" else "right"
                geom = dict(LEFT_GEOM if side == "left" else RIGHT_GEOM)
                if side == "left":
                    pan, btheme = build_palette((255, 255, 255), False, style)
                else:
                    pan, btheme = build_palette((149, 236, 105), False, style)
                opts = dict(text=text, side=side, palette=pan, theme=btheme, useMath="math" in info.features,
                            style=style, **geom)
                t0 = time.time()
                r = page.evaluate("(o) => window.renderCard(o)", opts)
                ms = int((time.time() - t0) * 1000)
                assert r and r.get("fits") is True, (style, name, r)
                w, h = int(r["width"]), int(r["height"])
                assert w > 8 and h > 8
                page.set_viewport_size({"width": max(w + 60, 200), "height": max(h + 60, 200)})
                page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(null))))")

                # ---- 几何不变量（与 renderer/card_render_check 一致）
                eL, eR, eT, eB, pad, nw, nh = (
                    geom["eraseLeft"], geom["eraseRight"], geom["eraseTop"], geom["eraseBottom"],
                    geom["shadowPad"], geom["nativeWidth"], geom["nativeHeight"],
                )
                W, H = int(r["bodyWidth"]), int(r["bodyHeight"])
                if side == "right":
                    exp_minX = min(-eL, nw - W - pad)
                    exp_maxX = nw + eR
                else:
                    exp_minX = -eL
                    exp_maxX = max(nw + eR, W + pad)
                exp_minY, exp_maxY = -eT, max(nh + eB, H + pad)
                exp_size = (exp_maxX - exp_minX, exp_maxY - exp_minY)
                assert (w, h) == exp_size, (style, name, (w, h), exp_size)
                assert (r["originDx"], r["originDy"]) == (exp_minX, exp_minY)

                # ---- 计算样式：主题类、圆角、阴影、字体、书脊、代码高亮基调、h1/h2 书眉
                cs = page.evaluate(
                    """() => {
                      const scene=document.getElementById('scene'), card=document.getElementById('card'), body=document.getElementById('cardBody');
                      const s=getComputedStyle(card), sc=getComputedStyle(scene);
                      const h1=body.querySelector('h1'), h2=body.querySelector('h2');
                      const light=document.getElementById('hljs-light'), dark=document.getElementById('hljs-dark');
                      const bx=(el)=> el ? [getComputedStyle(el).borderBottomStyle, getComputedStyle(el).borderBottomWidth] : null;
                      return {
                        sceneClass: scene.className, dataStyle: scene.getAttribute('data-style'),
                        cardClass: card.className,
                        borderRadius: s.borderRadius, boxShadow: s.boxShadow,
                        fontFamily: s.fontFamily, sceneFont: sc.fontFamily,
                        borderRightWidth: s.borderRightWidth, borderRightColor: s.borderRightColor,
                        backgroundColor: s.backgroundColor,
                        hljsLightDisabled: !!light.disabled, hljsDarkDisabled: !!dark.disabled,
                        h1: bx(h1), h2: bx(h2)
                      };
                    }"""
                )
                assert ("theme-" + style) in cs["sceneClass"].split(), cs["sceneClass"]
                assert cs["dataStyle"] == style, cs["dataStyle"]
                assert ("density-compact" in cs["cardClass"]) is (r["density"] == "compact"), cs["cardClass"]
                assert cs["borderRadius"] == exp["radius"], (style, cs["borderRadius"], exp["radius"])
                if exp["shadow"]:
                    assert cs["boxShadow"] not in ("none", ""), (style, cs["boxShadow"])
                else:
                    assert cs["boxShadow"] == "none", (style, cs["boxShadow"])
                if exp["serif"]:
                    assert "Noto Serif SC" in cs["fontFamily"] and "STSong" in cs["fontFamily"], cs["fontFamily"]
                    assert "Noto Serif SC" in cs["sceneFont"], cs["sceneFont"]
                else:
                    assert "Microsoft YaHei UI" in cs["fontFamily"] and "Noto Serif SC" not in cs["fontFamily"], cs["fontFamily"]

                card_bg = parse_color(pan["cardBg" + ("Left" if side == "left" else "Right")])
                assert parse_color(cs["backgroundColor"]) == card_bg, (style, name, cs["backgroundColor"], card_bg)
                if side == "right":
                    assert cs["borderRightWidth"] == exp["spine"], (style, cs["borderRightWidth"])
                    expected_edge = (
                        parse_color(pan["cardBorderRight"], card_bg)
                        if style in ("minimal", "ink")
                        else parse_color(pan["cardAccent"])
                    )
                    assert parse_color(cs["borderRightColor"], card_bg) == expected_edge, (style, name, cs["borderRightColor"], expected_edge)
                if exp["hljs"] == "dark":
                    assert cs["hljsLightDisabled"] is True and cs["hljsDarkDisabled"] is False, cs
                else:
                    assert cs["hljsLightDisabled"] is False and cs["hljsDarkDisabled"] is True, cs

                # h1/h2 书眉：墨白 h1 双线 3px、h2 单线 1px；其余主题无底部边框
                if style == "ink":
                    if cs["h1"] is not None:
                        assert cs["h1"] == ["double", "3px"], (name, cs["h1"])
                    if cs["h2"] is not None:
                        assert cs["h2"] == ["solid", "1px"], (name, cs["h2"])
                else:
                    for key in ("h1", "h2"):
                        if cs[key] is not None:
                            assert cs[key][0] == "none", (style, name, key, cs[key])
                # 墨白：布局仍由字体/行高决定，正常/紧凑密度都允许，但必须无溢出
                overflow = page.evaluate("""() => {
                  const body=document.getElementById('cardBody');
                  if (body.scrollWidth > body.clientWidth + 1) return true;
                  return [...body.querySelectorAll('.table-wrap, .katex-display, pre')].some(el => el.scrollWidth > el.clientWidth + 1);
                }""")
                assert overflow is False, (style, name, "overflow")

                # ---- 截图：与 renderer 一样用 locator(#scene).screenshot(omit_background=True)
                png = OUT / f"{style}__{name}.png"
                page.locator("#scene").screenshot(path=str(png), omit_background=True, type="png", animations="disabled")
                im = Image.open(png)
                assert im.size == (w, h), (im.size, (w, h))
                rgba = im.convert("RGBA")
                alpha_min, alpha_max = rgba.getchannel("A").getextrema()
                extends = (exp_maxX > nw + eR) or (exp_maxY > nh + eB) or (exp_minX < -eL)
                if extends:
                    assert alpha_min == 0, (style, name, "extended canvas must stay transparent", (alpha_min, alpha_max))
                else:
                    assert alpha_min == 255, (style, name, "fully covered canvas should be opaque", (alpha_min, alpha_max))
                # 四角：只要画布超出擦除区，超出部分必须透明；否则为不透明聊天色
                for pt in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
                    a = rgba.getpixel(pt)[3]
                    if extends:
                        assert a in (0, 255), (style, name, pt, a)
                REPORT["render"][style]["samples"][name] = {
                    "png": png.relative_to(ROOT).as_posix(), "width": w, "height": h,
                    "side": side, "density": r["density"], "bodyWidth": W, "bodyHeight": H,
                    "nativeWidth": geom["nativeWidth"], "nativeHeight": geom["nativeHeight"],
                    "originDx": int(r["originDx"]), "originDy": int(r["originDy"]), "ms": ms,
                    "fits": True, "extends": extends, "alpha": [alpha_min, alpha_max],
                    "radius": cs["borderRadius"], "serif": exp["serif"],
                }
                print(f"ok {style:7} {name:5} {w}x{h} body={W}x{H} {r['density']:7} {ms}ms alpha=({alpha_min},{alpha_max})", flush=True)

            # ---- 短行内消息：无论当前 style 是什么，都保持原生气泡（scene 不残留 theme 类）
            pan_g, theme_g = build_palette((149, 236, 105), False, style)
            r_in = page.evaluate(
                "(o) => window.renderMarkdown(o)",
                dict(text=INLINE_TEXT, side="right", palette=pan_g, theme=theme_g,
                     minWidth=300, maxWidth=420, minHeight=52, tailWidth=5, useMath=False, style=style),
            )
            assert r_in["width"] > 0 and r_in["height"] >= 52, (style, r_in)
            st = page.evaluate("""() => {
              const scene=document.getElementById('scene'), wrap=document.getElementById('wrap'), bubble=document.getElementById('bubble');
              const light=document.getElementById('hljs-light'), dark=document.getElementById('hljs-dark');
              const cs=getComputedStyle(bubble);
              return {sceneClass: scene.className, hasTheme: /theme-/.test(scene.className), dataStyle: scene.getAttribute('data-style'),
                      color: cs.color, background: cs.backgroundColor, displayWrap: getComputedStyle(wrap).display,
                      hljsLightDisabled: !!light.disabled, hljsDarkDisabled: !!dark.disabled};
            }""")
            assert st["sceneClass"] == "mode-bubble" and st["hasTheme"] is False and st["dataStyle"] is None, st
            assert parse_color(st["background"]) == parse_color(pan_g["bubbleBg"]), (style, st["background"])
            assert parse_color(st["color"]) == (17, 17, 17), (style, st["color"])
            assert st["hljsLightDisabled"] is False and st["hljsDarkDisabled"] is True, st
            REPORT["render"][style]["inline"] = {"width": r_in["width"], "height": r_in["height"], "sceneClass": st["sceneClass"], "color": st["color"]}
            print(f"ok {style:7} inline  {r_in['width']}x{r_in['height']} 原生气泡未带主题类、文字仍 #111111", flush=True)

        # ---- 回退：给极小高度，各主题都应 fits=false（由调用方回退短行气泡）
        for style in themes.theme_ids():
            pan, btheme = build_palette((149, 236, 105), False, style)
            r_fb = page.evaluate("(o) => window.renderCard(o)", dict(
                text=SAMPLES["mixed"], side="right", palette=pan, theme=btheme, useMath=True, style=style,
                **dict(RIGHT_GEOM, maxCardHeight=80),
            ))
            assert r_fb["fits"] is False and r_fb["neededHeight"] > 80, (style, r_fb)
        REPORT["render"]["fallback"] = "all four styles fits=false at maxCardHeight=80"

        bad = [u for u in requests if not (u.startswith("file:") or u.startswith("data:"))]
        print(f"请求：总 {len(requests)}，非本地 {bad}；pageerror：{errors}", flush=True)
        assert not bad, bad
        assert not errors, errors
        browser.close()


def main() -> int:
    check_catalog()
    check_config()
    check_palettes()
    check_tray_and_poller()
    check_render()
    (OUT / "report.json").write_text(json.dumps(REPORT, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print("THEME_CHECK_OK", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
