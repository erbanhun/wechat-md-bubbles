# -*- coding: utf-8 -*-
"""Playwright 渲染线程：把 Markdown 渲染成透明 PNG（每个气泡一张）。

- 常驻一个无头 Chromium 页面（bubble.html），只做本地 file:// 渲染，无网络依赖（KaTeX 字体/JS 全部本地化）
- 每个气泡用 element screenshot + omit_background 输出 RGBA 透明 PNG
- 渲染结果由 Poller 按 key 缓存到 cache/，不重复渲染
"""
from __future__ import annotations

import logging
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


def build_palette(bubble_bg_rgb: tuple[int, int, int], chat_dark: bool = False) -> tuple[dict[str, str], str]:
    """根据气泡底色选一套保证对比度的调色板，返回 (palette, theme='light'|'dark')。"""
    bg = tuple(int(x) for x in bubble_bg_rgb[:3])
    # 以实际文字对比度决定明/暗正文（绿气泡选深色字，深色气泡选浅色字）
    eff_dark = contrast_ratio(bg, _LIGHT_TEXT) > contrast_ratio(bg, _DARK_TEXT)
    # 若聊天背景是暗色且气泡也暗，则明确用暗色
    if chat_dark and rel_luminance(bg) < 0.3:
        eff_dark = True
    pal = dict(_DARK_PALETTE if eff_dark else _LIGHT_PALETTE)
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


@dataclass
class RenderResult:
    key: str
    out_path: str
    ok: bool
    width: int = 0
    height: int = 0
    error: str = ""
    elapsed_ms: int = 0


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
                        try:
                            if os.path.exists(req.out_path + ".tmp.png"):
                                os.remove(req.out_path + ".tmp.png")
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
        opts: dict[str, Any] = {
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
        dims = page.evaluate("(o) => window.renderMarkdown(o)", opts)
        w = int(round(float(dims.get("width", 0))))
        h = int(round(float(dims.get("height", 0))))
        if w < 8 or h < 8:
            return RenderResult(req.key, req.out_path, False, error=f"尺寸异常 {w}x{h}")
        if h > 10000:
            return RenderResult(req.key, req.out_path, False, error=f"渲染过高 {h}px")
        if w > 900:
            return RenderResult(req.key, req.out_path, False, error=f"渲染过宽 {w}px")

        page.set_viewport_size({"width": max(w + 8, 64), "height": max(h + 8, 64)})
        # 等一帧，确保视口调整后绘制完成
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(null))))")

        tmp_path = req.out_path + ".tmp.png"
        os.makedirs(os.path.dirname(req.out_path), exist_ok=True)
        page.locator("#wrap").screenshot(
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
        if mode != "RGBA":
            log.warning("renderer: 截图不是 RGBA (%s) key=%s", mode, req.key)
        os.replace(tmp_path, req.out_path)
        return RenderResult(req.key, req.out_path, True, width=iw, height=ih)
