# -*- coding: utf-8 -*-
"""Playwright 渲染线程：把 Markdown 渲染成透明 PNG（每个气泡一张）。

- 常驻一个无头 Chromium 页面（bubble.html），只做本地 file:// 渲染，无网络依赖（KaTeX 字体/JS 全部本地化）
- 每个气泡用 element screenshot + omit_background 输出 RGBA 透明 PNG
- 渲染结果由 Poller 按 key 缓存到 cache/，不重复渲染
"""
from __future__ import annotations

import logging
import json
import os
import queue
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("wmd.renderer")


# ----------------------------------------------------------------------------
# 调色板
# ----------------------------------------------------------------------------
def _srgb_channel(v: float) -> float:
    v = v / 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def rel_luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = rgb
    return 0.2126 * _srgb_channel(r) + 0.7152 * _srgb_channel(g) + 0.0722 * _srgb_channel(b)


def contrast_ratio(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    la, lb = rel_luminance(a), rel_luminance(b)
    if la < lb:
        la, lb = lb, la
    return (la + 0.05) / (lb + 0.05)


_DARK_TEXT = (17, 17, 17)
_LIGHT_TEXT = (236, 236, 236)

_LIGHT_PALETTE: dict[str, str] = {
    "text": "#111111",
    "muted": "rgba(17,17,17,0.55)",
    "link": "#576b95",
    "border": "rgba(17,17,17,0.12)",
    "inlineCodeBg": "rgba(17,17,17,0.07)",
    "inlineCodeText": "#1f2328",
    "codeBg": "#f6f8fa",
    "codeText": "#24292e",
    "codeBorder": "rgba(17,17,17,0.12)",
    "quoteText": "rgba(17,17,17,0.65)",
    "quoteBar": "rgba(17,17,17,0.22)",
    "tableBorder": "rgba(17,17,17,0.18)",
    "tableHeaderBg": "rgba(17,17,17,0.05)",
    "tableStripe": "rgba(17,17,17,0.025)",
    "hr": "rgba(17,17,17,0.15)",
}

_DARK_PALETTE: dict[str, str] = {
    "text": "#ececec",
    "muted": "rgba(236,236,236,0.6)",
    "link": "#8ab4f8",
    "border": "rgba(255,255,255,0.16)",
    "inlineCodeBg": "rgba(255,255,255,0.12)",
    "inlineCodeText": "#f0f0f0",
    "codeBg": "#161b22",
    "codeText": "#e6edf3",
    "codeBorder": "rgba(255,255,255,0.14)",
    "quoteText": "rgba(236,236,236,0.68)",
    "quoteBar": "rgba(255,255,255,0.28)",
    "tableBorder": "rgba(255,255,255,0.2)",
    "tableHeaderBg": "rgba(255,255,255,0.08)",
    "tableStripe": "rgba(255,255,255,0.035)",
    "hr": "rgba(255,255,255,0.18)",
}

# 文档纸卡调色板：低饱和纸面 + 墨绿强调；浅色/暗色聊天背景各一套
_CARD_LIGHT: dict[str, str] = {
    "cardBgLeft": "#ffffff",
    "cardBgRight": "#f1fae8",
    "cardBorderLeft": "rgba(31,45,38,0.09)",
    "cardBorderRight": "rgba(46,125,80,0.22)",
    "cardAccent": "#07c160",
    "cardAccentSoft": "#2e9e68",
    "cardText": "#1e2622",
    "cardStrong": "#111815",
    "cardMuted": "#5e6a63",
    "cardLink": "#1d6f5a",
    "cardLinkLine": "rgba(29,111,90,0.38)",
    "cardInlineBg": "rgba(24,45,34,0.065)",
    "cardInlineText": "#1f3a2e",
    "cardCodeBg": "#1f2630",
    "cardCodeText": "#e6edf3",
    "cardCodeBorder": "rgba(15,23,42,0.25)",
    "cardCodeLabel": "rgba(230,237,243,0.55)",
    "cardQuoteBg": "rgba(18,140,80,0.07)",
    "cardQuoteText": "#40534a",
    "cardQuoteBar": "#62c490",
    "cardTableLine": "rgba(24,45,34,0.14)",
    "cardTableLineSoft": "rgba(24,45,34,0.075)",
    "cardTableHeadBg": "rgba(24,45,34,0.055)",
    "cardTableStripe": "rgba(24,45,34,0.022)",
    "cardHr": "rgba(24,45,34,0.12)",
    "cardShadow": "rgba(20,45,32,0.14)",
    "cardShadowSoft": "rgba(20,45,32,0.06)",
}

_CARD_DARK: dict[str, str] = {
    "cardBgLeft": "#242927",
    "cardBgRight": "#1f2c25",
    "cardBorderLeft": "rgba(255,255,255,0.10)",
    "cardBorderRight": "rgba(124,202,160,0.22)",
    "cardAccent": "#4fd18b",
    "cardAccentSoft": "#74c79a",
    "cardText": "#e8ece9",
    "cardStrong": "#f5f8f6",
    "cardMuted": "#9aa7a0",
    "cardLink": "#8fcaa8",
    "cardLinkLine": "rgba(143,202,168,0.45)",
    "cardInlineBg": "rgba(255,255,255,0.09)",
    "cardInlineText": "#eaf0ec",
    "cardCodeBg": "#12161b",
    "cardCodeText": "#e6edf3",
    "cardCodeBorder": "rgba(255,255,255,0.12)",
    "cardCodeLabel": "rgba(230,237,243,0.55)",
    "cardQuoteBg": "rgba(120,200,150,0.08)",
    "cardQuoteText": "#c3d0c8",
    "cardQuoteBar": "#4f9e75",
    "cardTableLine": "rgba(255,255,255,0.12)",
    "cardTableLineSoft": "rgba(255,255,255,0.07)",
    "cardTableHeadBg": "rgba(255,255,255,0.055)",
    "cardTableStripe": "rgba(255,255,255,0.025)",
    "cardHr": "rgba(255,255,255,0.12)",
    "cardShadow": "rgba(0,0,0,0.35)",
    "cardShadowSoft": "rgba(0,0,0,0.20)",
}


def build_palette(bubble_bg_rgb: tuple[int, int, int], chat_dark: bool = False) -> tuple[dict[str, str], str]:
    """根据气泡底色选一套保证对比度的调色板，返回 (palette, theme='light'|'dark')。"""
    bg = tuple(int(x) for x in bubble_bg_rgb[:3])
    # 以实际文字对比度决定明/暗正文（绿气泡选深色字，深色气泡选浅色字）
    eff_dark = contrast_ratio(bg, _LIGHT_TEXT) > contrast_ratio(bg, _DARK_TEXT)
    # 若聊天背景是暗色且气泡也暗，则明确用暗色
    if chat_dark and rel_luminance(bg) < 0.3:
        eff_dark = True
    # 纸卡随聊天背景主题走（浅色纸面/暗色纸面），不与气泡的明暗文字判定绑定
    pal = dict(_CARD_DARK if chat_dark else _CARD_LIGHT)
    pal.update(_DARK_PALETTE if eff_dark else _LIGHT_PALETTE)
    pal["bubbleBg"] = "#%02x%02x%02x" % bg
    return pal, ("dark" if eff_dark else "light")


# ----------------------------------------------------------------------------
# 请求/结果
# ----------------------------------------------------------------------------
@dataclass
class RenderRequest:
    key: str
    text: str
    side: str
    palette: dict[str, str]
    theme: str
    min_width: int
    max_width: int
    use_math: bool
    out_path: str
    min_height: int = 0
    mode: str = "bubble"                  # 'bubble'（短行气泡，含回退）| 'card'（文档纸卡）
    card: Optional[dict[str, Any]] = None  # 纸卡几何/底色参数；mode='card' 时使用


@dataclass
class RenderResult:
    key: str
    out_path: str
    ok: bool
    width: int = 0
    height: int = 0
    error: str = ""
    elapsed_ms: int = 0
    meta: dict[str, Any] = field(default_factory=dict)  # mode/originDx/originDy/bodyWidth/bodyHeight/density


def launch_browser(p, preferred: str = ""):
    """按 chrome -> msedge -> 内置 chromium 的顺序启动无头浏览器。"""
    args = [
        "--hide-scrollbars",
        "--force-color-profile=srgb",
        "--disable-lcd-text",
        "--font-render-hinting=none",
        "--disable-background-networking",
        "--disable-component-update",
        "--no-first-run",
    ]
    channels: list[str] = []
    if preferred:
        channels.append(preferred)
    for ch in ("chrome", "msedge"):
        if ch not in channels:
            channels.append(ch)
    last_err: Optional[Exception] = None
    for ch in channels:
        try:
            b = p.chromium.launch(channel=ch, headless=True, args=args)
            log.info("renderer: Chromium 启动成功 channel=%s", ch)
            return b
        except Exception as e:  # noqa: BLE001
            last_err = e
            log.info("renderer: channel=%s 不可用: %s", ch, str(e).splitlines()[0][:160])
    log.warning("renderer: 系统 Chrome/Edge 均不可用，回退 Playwright 内置 chromium (%s)", str(last_err)[:120])
    return p.chromium.launch(headless=True, args=args)


class RenderWorker(threading.Thread):
    """常驻渲染线程：消费请求队列，输出 PNG，结果放回结果队列。"""

    def __init__(
        self,
        req_q: "queue.Queue[Optional[RenderRequest]]",
        res_q: "queue.Queue[RenderResult]",
        page_path: Path,
        preferred_channel: str = "",
    ) -> None:
        super().__init__(name="wmd-renderer", daemon=True)
        self.req_q = req_q
        self.res_q = res_q
        self.page_path = Path(page_path)
        self.preferred_channel = preferred_channel
        self.failed: str = ""
        self.rendered_count = 0

    def stop(self) -> None:
        try:
            self.req_q.put_nowait(None)
        except Exception:
            pass

    # ------------------------------------------------------------------
    def run(self) -> None:  # noqa: C901
        try:
            from playwright.sync_api import sync_playwright
        except Exception as e:  # pragma: no cover
            self.failed = f"Playwright 不可用: {e}"
            log.error(self.failed)
            self._drain_with_errors()
            return

        try:
            with sync_playwright() as p:
                try:
                    browser = launch_browser(p, self.preferred_channel)
                except Exception as e:  # noqa: BLE001
                    self.failed = f"无头浏览器启动失败: {str(e)[:300]}"
                    log.exception("renderer: 浏览器启动失败")
                    self._drain_with_errors()
                    return

                context = browser.new_context(
                    viewport={"width": 900, "height": 800},
                    device_scale_factor=1,
                )
                page = context.new_page()
                page.goto(self.page_path.as_uri(), wait_until="load", timeout=30000)
                page.wait_for_function("window.__ready === true", timeout=25000)
                log.info("renderer: 页面就绪 file=%s", self.page_path)

                while True:
                    try:
                        req = self.req_q.get()
                    except Exception:
                        continue
                    if req is None:
                        break
                    t0 = time.perf_counter()
                    try:
                        res = self._render_one(page, req)
                    except Exception as e:  # noqa: BLE001
                        log.exception("renderer: 渲染失败 key=%s", req.key)
                        res = RenderResult(req.key, req.out_path, False, error=str(e)[:300])
                        for suffix in (".tmp.png", ".tmp.json"):
                            try:
                                if os.path.exists(req.out_path + suffix):
                                    os.remove(req.out_path + suffix)
                            except Exception:
                                pass
                    res.elapsed_ms = int((time.perf_counter() - t0) * 1000)
                    self.rendered_count += 1
                    self.res_q.put(res)
                try:
                    browser.close()
                except Exception:
                    pass
        except Exception as e:  # noqa: BLE001
            self.failed = f"渲染线程异常: {str(e)[:300]}"
            log.exception("renderer: 线程异常")
            self._drain_with_errors()

    def _drain_with_errors(self) -> None:
        """浏览器不可用时，仍然把队列里的请求以失败结果回给 Poller，避免无限等待。"""
        while True:
            try:
                req = self.req_q.get(timeout=0.2)
            except queue.Empty:
                if not self.is_alive():
                    return
                continue
            if req is None:
                return
            self.res_q.put(RenderResult(req.key, req.out_path, False, error=self.failed or "renderer unavailable"))

    def _render_one(self, page, req: RenderRequest) -> RenderResult:
        bubble_opts: dict[str, Any] = {
            "text": req.text,
            "side": req.side,
            "palette": req.palette,
            "theme": req.theme,
            "minWidth": int(req.min_width),
            "maxWidth": int(req.max_width),
            "minHeight": int(req.min_height),
            "tailWidth": 5,
            "useMath": bool(req.use_math),
        }

        meta: dict[str, Any] = {}
        selector = "#wrap"
        dims: dict[str, Any] = {}
        w = h = 0
        fallback_used = False

        if req.mode == "card" and req.card:
            card_opts = dict(req.card)
            card_opts.update({
                "text": req.text,
                "side": req.side,
                "palette": req.palette,
                "useMath": bool(req.use_math),
            })
            try:
                dims = page.evaluate("(o) => window.renderCard(o)", card_opts)
            except Exception as e:  # noqa: BLE001
                log.warning("renderer: 纸卡布局异常，回退短行气泡 key=%s err=%s", req.key[:8], str(e)[:200])
                dims = {"fits": False}
            if dims and dims.get("fits"):
                selector = "#scene"
                w = int(round(float(dims.get("width", 0))))
                h = int(round(float(dims.get("height", 0))))
                meta = {
                    "mode": "card",
                    "originDx": int(round(float(dims.get("originDx", 0)))),
                    "originDy": int(round(float(dims.get("originDy", 0)))),
                    "bodyWidth": int(round(float(dims.get("bodyWidth", 0)))),
                    "bodyHeight": int(round(float(dims.get("bodyHeight", 0)))),
                    "density": str(dims.get("density", "normal")),
                }
            else:
                fallback_used = True
                log.info(
                    "renderer: 纸卡放不下，回退短行气泡 key=%s need=%sx%s maxH=%s maxW=%s",
                    req.key[:8], dims.get("width") if dims else "?", dims.get("height") if dims else "?",
                    dims.get("maxHeight") if dims else "?", dims.get("maxWidth") if dims else "?",
                )

        if selector == "#wrap":
            dims = page.evaluate("(o) => window.renderMarkdown(o)", bubble_opts)
            w = int(round(float(dims.get("width", 0))))
            h = int(round(float(dims.get("height", 0))))
            meta = {
                "mode": "bubble",
                "originDx": 0,
                "originDy": 0,
                "bodyWidth": int(round(float(dims.get("bodyWidth", 0)))),
                "bodyHeight": h,
                "density": "",
                "fallback": bool(fallback_used),
            }

        if w < 8 or h < 8:
            return RenderResult(req.key, req.out_path, False, error=f"尺寸异常 {w}x{h}")
        if h > 10000:
            return RenderResult(req.key, req.out_path, False, error=f"渲染过高 {h}px")
        max_w = 1200 if meta.get("mode") == "card" else 900
        if w > max_w:
            return RenderResult(req.key, req.out_path, False, error=f"渲染过宽 {w}px")

        page.set_viewport_size({"width": max(w + 8, 64), "height": max(h + 8, 64)})
        # 等一帧，确保视口调整后绘制完成
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(null))))")

        tmp_path = req.out_path + ".tmp.png"
        os.makedirs(os.path.dirname(req.out_path), exist_ok=True)
        page.locator(selector).screenshot(
            path=tmp_path,
            omit_background=True,
            type="png",
            timeout=30000,
            animations="disabled",
        )
        # 校验 PNG 并拿到真实像素尺寸
        from PIL import Image

        with Image.open(tmp_path) as im:
            iw, ih = im.size
            mode = im.mode
        if iw < 4 or ih < 4:
            return RenderResult(req.key, req.out_path, False, error=f"截图尺寸异常 {iw}x{ih}")
        # 纸卡底色（#erase）盖满整张图时，Playwright 会输出全不透明的 RGB PNG；
        # 这属于正常情况（贴到微信上仍是不透明覆盖），只有其他异常模式才提示。
        if mode not in ("RGBA", "RGB"):
            log.warning("renderer: 截图色彩模式异常 (%s) key=%s", mode, req.key[:8])
        meta["width"] = iw
        meta["height"] = ih
        tmp_meta = req.out_path + ".tmp.json"
        with open(tmp_meta, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False)
        os.replace(tmp_meta, req.out_path + ".json")
        os.replace(tmp_path, req.out_path)
        return RenderResult(req.key, req.out_path, True, width=iw, height=ih, meta=meta)
