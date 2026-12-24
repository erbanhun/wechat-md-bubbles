"""从 theme_check 的透明渲染结果合成「模拟微信聊天」样张，供 docs 与 README 使用。

用法：python tools\\theme_check.py && python tools\\build_theme_screenshots.py
产物：docs/screenshots/theme-<style>-<slot>.png（4 风格 × 4 张纸卡样张）
      docs/screenshots/theme-overview.png（右侧列表样张的四风格总览）
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "shots" / "theme_check"
REPORT = SHOTS / "report.json"
DOCS = ROOT / "docs" / "screenshots"

# (主题 id, 展示名)；与 app/themes.py 的 THEMES 一致
STYLES = [
    ("paper", "纸感（默认）"),
    ("minimal", "极简"),
    ("ink", "墨白"),
    ("night", "夜间"),
]
# theme_check 的样张键 → 样张查看器 / README 的槽位名
SLOTS = [("list", "right"), ("mixed", "left"), ("code", "code"), ("table", "table")]


def make_view(info: dict[str, object]) -> Image.Image:
    """在 20px 边距的聊天底色上摆一颗原生气泡，再把带透明留白的纸卡贴上去。"""
    overlay = Image.open(ROOT / str(info["png"])).convert("RGBA")
    w, h = overlay.size
    nw, nh = int(info["nativeWidth"]), int(info["nativeHeight"])
    ox, oy = 20 - int(info["originDx"]), 20 - int(info["originDy"])
    view = Image.new("RGBA", (w + 40, h + 40), (237, 237, 237, 255))
    draw = ImageDraw.Draw(view)
    bubble = (149, 236, 105, 255) if info["side"] == "right" else (255, 255, 255, 255)
    draw.rounded_rectangle((ox, oy, ox + nw - 1, oy + nh - 1), radius=8, fill=bubble)
    view.alpha_composite(overlay, (20, 20))
    return view.convert("RGB")


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in (("msyhbd.ttc" if bold else "msyh.ttc"), "simhei.ttf"):
        path = Path("C:/Windows/Fonts") / name
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def make_overview(views: dict[str, Image.Image]) -> Image.Image:
    """2×2 总览：同一张右侧列表样张在四套风格下的样子。"""
    pad, gap, label_h = 24, 22, 42
    first = views["paper"]
    cw, ch = first.size
    width = pad * 2 + cw * 2 + gap
    height = pad * 2 + (ch + label_h) * 2 + gap
    sheet = Image.new("RGB", (width, height), (246, 244, 237))
    draw = ImageDraw.Draw(sheet)
    title_font = font(19, bold=True)
    for i, (style, label) in enumerate(STYLES):
        col, row = i % 2, i // 2
        x = pad + col * (cw + gap)
        y = pad + row * (ch + label_h + gap)
        draw.text((x + 2, y + 7), label, font=title_font, fill=(23, 45, 32))
        # 样式 id 用浅灰等宽感字母标在右侧，方便与 WMD_THEME / config.json 对照
        small = font(12)
        tag = style.upper()
        tw = draw.textlength(tag, font=small)
        draw.text((x + cw - 2 - tw, y + 13), tag, font=small, fill=(108, 134, 116))
        sheet.paste(views[style], (x, y + label_h))
    return sheet


def main() -> None:
    if not REPORT.exists():
        raise SystemExit("missing shots/theme_check/report.json; run tools/theme_check.py first")
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    DOCS.mkdir(parents=True, exist_ok=True)
    views: dict[str, Image.Image] = {}
    for style, _ in STYLES:
        samples = report["render"][style]["samples"]
        for sample, slot in SLOTS:
            info = samples[sample]
            assert info.get("fits") is True, (style, sample)
            view = make_view(info)
            view.save(DOCS / f"theme-{style}-{slot}.png", optimize=True)
            if sample == "list":
                views[style] = view
            print(f"theme-{style:<7} {slot:<5} {view.width}x{view.height}")
    overview = make_overview(views)
    overview.save(DOCS / "theme-overview.png", optimize=True)
    print(f"theme-overview {overview.width}x{overview.height}")


if __name__ == "__main__":
    main()
