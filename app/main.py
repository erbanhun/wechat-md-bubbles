# -*- coding: utf-8 -*-
"""主流程：轮询微信 → 识别 Markdown 气泡 → Playwright 渲染 PNG → 分层窗口覆盖。

线程模型：
  - Poller 线程：持有 UIA / 覆盖层窗口（Win32 窗口属于创建它的线程）；每 ~250ms 取一次快照
  - RenderWorker 线程：常驻无头 Chromium（bubble.html），按请求产出透明 PNG
  - 主线程：系统托盘事件循环（或无托盘模式下的 join）

不注入微信、不修改微信内存、不发送任何网络请求；覆盖层鼠标穿透。
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import logging
import os
import queue
import threading
import time
from pathlib import Path
from typing import Any, Optional

from . import config, themes
from .markdown_detect import choose_body_width, detect_markdown, should_use_card
from .overlay import OverlayManager, is_alt_down, user32
from .renderer import RenderRequest, RenderResult, RenderWorker, build_palette, rel_luminance
from .wechat_reader import Bubble, Snapshot, WeChatReader

log = logging.getLogger("wmd.main")

RC_RETRY_SECONDS = 30.0


def _median_rgb(points: list[tuple[int, int, int]]) -> Optional[tuple[int, int, int]]:
    if not points:
        return None
    pts = sorted(points)
    return (pts[len(pts) // 2][0], pts[len(pts) // 2][1], pts[len(pts) // 2][2])


def _hex_rgb(rgb: tuple[int, int, int]) -> str:
    return "#%02x%02x%02x" % (int(rgb[0]), int(rgb[1]), int(rgb[2]))


class Poller(threading.Thread):
    """后台轮询 + 覆盖层管理线程。"""

    def __init__(self, stop_event: Optional[threading.Event] = None) -> None:
        super().__init__(name="wmd-poller", daemon=True)
        self.stop_event = stop_event or threading.Event()
        self.paused = threading.Event()
        self._refresh = threading.Event()
        self.interval = max(0.08, config.POLL_INTERVAL_MS / 1000.0)
        self.last_error = ""
        self.rendered_total = 0
        self.overlay_total = 0
        self.theme_id = themes.load_theme()
        self._active_theme = self.theme_id
        self._theme_lock = threading.Lock()

    # ------------------------------------------------------------------ ctl
    def request_refresh(self) -> None:
        """托盘菜单：清空失败缓存并重新采样调色板。"""
        self._refresh.set()

    def set_theme(self, theme_id: str) -> str:
        """托盘菜单：切换纸卡渲染风格并写入本地配置；下一帧轮询立即生效。"""
        style = themes.normalize_theme(theme_id)
        with self._theme_lock:
            changed = style != self.theme_id
            self.theme_id = style
        if changed:
            saved = themes.save_theme(style)
            log.info(
                "切换渲染风格：%s（%s）；写入本地配置%s，下一帧生效",
                style, themes.theme_label(style), "成功" if saved else "失败（本次仍生效）",
            )
        return style

    def shutdown(self) -> None:
        self.stop_event.set()

    # ------------------------------------------------------------------ run
    def run(self) -> None:
        worker: Optional[RenderWorker] = None
        overlay: Optional[OverlayManager] = None
        uia_thread = None
        try:
            # uiautomation 在子线程里必须先初始化 COM / UIAutomation 才能稳定调用（否则可能卡死）
            from uiautomation import UIAutomationInitializerInThread

            uia_thread = UIAutomationInitializerInThread()
            reader = WeChatReader()  # 在轮询线程里初始化 COM / UIA
            try:
                overlay = OverlayManager(config.MAX_OVERLAY_WINDOWS)
            except Exception as e:  # noqa: BLE001
                self.last_error = f"覆盖层初始化失败: {e}"
                log.exception("覆盖层初始化失败：%s", e)
                return
            self.req_q: "queue.Queue[Optional[RenderRequest]]" = queue.Queue()
            self.res_q: "queue.Queue[RenderResult]" = queue.Queue()
            worker = RenderWorker(self.req_q, self.res_q, config.PAGE_FILE, config.BROWSER_CHANNEL)
            worker.start()

            self._rendered: dict[str, tuple[str, int, int]] = {}
            self._failed: dict[str, float] = {}
            self._pending: dict[str, float] = {}
            self._palette_cache: dict[str, tuple[tuple[int, int, int], dict[str, str], str]] = {}
            self._chat_dark: Optional[bool] = None
            self._last_state: Any = None
            self._last_warn = 0.0

            log.info(
                "Poller 启动：轮询 %.0fms，渲染风格 %s（%s），缓存目录 %s",
                self.interval * 1000, self.theme_id, themes.theme_label(self.theme_id), config.CACHE_DIR,
            )
            while not self.stop_event.is_set():
                t0 = time.perf_counter()
                try:
                    self._tick(reader, overlay, worker)
                except Exception as e:  # noqa: BLE001
                    self.last_error = f"{type(e).__name__}: {e}"
                    now = time.time()
                    if now - self._last_warn > 5:
                        self._last_warn = now
                        log.exception("轮询异常（继续运行）: %s", e)
                delay = max(0.02, self.interval - (time.perf_counter() - t0))
                self.stop_event.wait(delay)
        except Exception as e:  # noqa: BLE001
            self.last_error = f"{type(e).__name__}: {e}"
            log.exception("Poller 线程异常退出: %s", e)
        finally:
            if worker is not None:
                try:
                    worker.stop()
                    worker.join(timeout=3)
                except Exception:
                    pass
            if overlay is not None:
                try:
                    overlay.cleanup()
                except Exception:
                    pass
            if uia_thread is not None:
                try:
                    uia_thread.Uninitialize()
                except Exception:
                    pass
            log.info("Poller 已停止")

    # ------------------------------------------------------------------ tick
    def _tick(self, reader: WeChatReader, overlay: OverlayManager, worker: RenderWorker) -> None:
        self._drain_results()

        # 从托盘线程取一次风格快照：整帧都用它，避免切风格时同一帧里混用两套调色板/缓存键。
        with self._theme_lock:
            theme_id = self.theme_id
        if theme_id != self._active_theme:
            old_theme = self._active_theme
            self._active_theme = theme_id
            self._palette_cache.clear()
            self._last_state = None
            log.info(
                "渲染风格生效：%s → %s（%s），清空调色板缓存",
                old_theme, theme_id, themes.theme_label(theme_id),
            )
            # 旧风格的覆盖层还挡在气泡上，下一帧采样会读到旧卡的像素；
            # 先立即隐藏并跳过这一帧，让后续采样读到微信原生气泡与聊天底色。
            overlay.set_allowed(False)
            overlay.hide_all()
            self._last_state = ("theme-change", theme_id)
            return

        if self._refresh.is_set():
            self._refresh.clear()
            self._failed.clear()
            self._palette_cache.clear()
            self._pending.clear()
            for sid in list(overlay.entries.keys()):
                overlay._destroy_entry(sid)  # noqa: SLF001 - 内部清理，强制重建
            log.info("已刷新：清空失败缓存与调色板缓存")

        if self.paused.is_set():
            overlay.set_allowed(False)
            return

        snap = reader.read()
        if snap is None:
            log.debug("reader.read() 返回 None（窗口/控件暂不可用）")
            overlay.set_allowed(False)
            return

        # 仅当微信主窗口本身在前台、可见、非最小化时才覆盖；
        # 切到别的应用 / 微信弹出菜单 / 最小化时立即全部隐藏。
        try:
            fg_hwnd = user32.GetForegroundWindow()
            visible = bool(user32.IsWindowVisible(reader.hwnd))
            iconic = bool(user32.IsIconic(reader.hwnd))
        except Exception:
            fg_hwnd, visible, iconic = 0, False, False

        active = bool(fg_hwnd == reader.hwnd and visible and not iconic)

        if not active:
            log.debug("微信不在前台：fg=%s wechat=%s visible=%s iconic=%s", fg_hwnd, reader.hwnd, visible, iconic)
            overlay.set_allowed(False)
            self._last_state = ("inactive", snap.chat)
            return

        # ---- 主题色：聊天背景采样（取消息列表最左缘空白处，气泡不会覆盖那里）
        bg = self._sample_chat_bg(overlay, snap)
        chat_dark = bool(bg is not None and rel_luminance(bg) < 0.34)
        if self._chat_dark is None:
            self._chat_dark = chat_dark
        elif chat_dark != self._chat_dark:
            log.info("检测到聊天背景主题变化（light↔dark），重新采样调色板")
            self._chat_dark = chat_dark
            self._palette_cache.clear()
            overlay.set_allowed(False)
            overlay.hide_all()
            self._last_state = ("theme-change", snap.chat)
            return

        alt_peek = bool(config.ALT_PEEK and is_alt_down())
        overlay.set_allowed(not alt_peek)
        overlay.begin_frame()

        md_count = 0
        shown = 0
        cards_shown = 0
        max_cfg = config.MAX_WIDTH_OVERRIDE if config.MAX_WIDTH_OVERRIDE > 0 else config.MAX_BODY_WIDTH
        card_max_cfg = min(config.CARD_MAX_WIDTH, max_cfg)
        card_allowed = bool(config.CARD_MODE and config.CARD_STYLE != "bubble")
        chat_bg = _hex_rgb(bg) if bg is not None else ("#191919" if chat_dark else "#f5f5f5")
        vp = snap.viewport
        now = time.time()

        for b in snap.bubbles:
            info = detect_markdown(b.text)
            if not (config.FORCE_ALL or info.is_markdown):
                continue
            md_count += 1
            sid = f"{snap.chat}\x1f{b.identity}"

            ent = self._palette_cache.get(sid)
            if ent is None:
                rgb = self._sample_bubble_bg(overlay, b)
                if rgb is None:
                    continue
                pal, theme = build_palette(rgb, chat_dark, theme_id)
                ent = (rgb, pal, theme)
                self._palette_cache[sid] = ent
            rgb, pal, theme = ent

            bl, bt, brr, bb = b.bubble_rect
            bw = brr - bl
            bh = bb - bt
            native = max(16, bw)
            base = native + config.BUBBLE_SLACK_PX
            cap = max(60, int(max_cfg), native)
            avail = (vp[2] - bl) if b.side == "left" else (brr - vp[0])
            cap = min(cap, max(native, int(avail)))
            target = choose_body_width(native, info, max_cfg, avail)
            target = min(target, cap)
            # 简单/块级文本按目标宽度换行（贴近原生气泡）；代码块与表格允许自然变宽到 cap
            req_max = cap if info.complex_level >= 2 else target
            req_max = max(req_max, target)
            use_math = "math" in info.features
            # 仅“复杂或较长”的 Markdown 升级纸卡；短的行内消息保持原生气泡风；
            # WMD_CARD_STYLE=card 仅用于调试强制全部走纸卡。
            use_card = bool(
                card_allowed
                and (config.CARD_STYLE == "card" or should_use_card(info, b.text))
            )

            # ---- 样式决策：长内容优先文档纸卡；纸卡自然尺寸放不下时由渲染器回退短行气泡 ----
            mode = "bubble"
            card_opts: Optional[dict[str, Any]] = None
            if use_card:
                il, it_, ir_, ib = b.item_rect
                # 下一行（含时间戳/分隔条）的顶边；行与行在 UIA 里可能重叠几像素，
                # 所以按“顶边大于本行顶边”来找，而不是按“顶边 >= 本行底边”。
                next_tops = [rt[1] for rt in snap.row_rects if rt[1] >= it_ + 4]
                next_top = min(next_tops) if next_tops else vp[3]
                bottom_limit = min(vp[3] - 1, next_top - 1)
                h_space = (vp[2] - 2 - bl) if b.side == "left" else (brr - (vp[0] + 2))
                max_card_w = min(card_max_cfg, h_space - config.CARD_SHADOW_PAD)
                # 下方 8px 是阴影溢出区：卡体高度还要减去 pad，保证整张图不压到下一行
                max_card_h = min(config.CARD_MAX_HEIGHT, bottom_limit - bt - config.CARD_SHADOW_PAD)
                if max_card_w >= 180 and max_card_h >= 60:
                    if b.side == "left":
                        side_gap = bl - (b.avatar_rect[2] if b.avatar_rect else il)
                        other_gap = min(ir_ - brr, vp[2] - brr)
                        erase_l = min(config.TAIL_PX, max(0, side_gap))
                        erase_r = min(3, max(0, other_gap))
                    else:
                        side_gap = (b.avatar_rect[0] if b.avatar_rect else ir_) - brr
                        other_gap = min(bl - il, bl - vp[0])
                        erase_r = min(config.TAIL_PX, max(0, side_gap))
                        erase_l = min(3, max(0, other_gap))
                    erase_t = min(2, max(0, bt - it_))
                    erase_b = min(3, max(0, ib - bb))
                    card_opts = {
                        "maxCardWidth": int(max_card_w),
                        "maxCardHeight": int(max_card_h),
                        "nativeWidth": int(bw),
                        "nativeHeight": int(bh),
                        "eraseLeft": int(erase_l),
                        "eraseRight": int(erase_r),
                        "eraseTop": int(erase_t),
                        "eraseBottom": int(erase_b),
                        "shadowPad": int(config.CARD_SHADOW_PAD),
                        "chatBg": chat_bg,
                    }
                    mode = "card"

            if mode == "card" and card_opts is not None:
                style_key = (
                    f"card|s{theme_id}|W{card_opts['maxCardWidth']}|H{card_opts['maxCardHeight']}"
                    f"|nw{card_opts['nativeWidth']}x{card_opts['nativeHeight']}"
                    f"|e{card_opts['eraseLeft']},{card_opts['eraseRight']},{card_opts['eraseTop']},{card_opts['eraseBottom']}"
                    f"|p{card_opts['shadowPad']}|bg{card_opts['chatBg']}"
                )
            else:
                style_key = "bubble"
            hkey = f"{config.RENDER_VERSION}|{style_key}|{b.side}|{rgb[0]},{rgb[1]},{rgb[2]}|{theme}|{target}|{req_max}|{bh}|{int(use_math)}|{b.text}"
            key = hashlib.sha1(hkey.encode("utf-8", "surrogatepass")).hexdigest()
            out_path = str(config.CACHE_DIR / f"{key[:24]}.png")

            if key in self._failed:
                if now - self._failed[key] < RC_RETRY_SECONDS:
                    continue
                self._failed.pop(key, None)

            if key not in self._rendered:
                cached = self._load_cached(out_path)
                if cached is not None:
                    self._rendered[key] = cached
                else:
                    if key not in self._pending:
                        if len(self._pending) > 32:
                            continue
                        self._pending[key] = now
                        try:
                            self.req_q.put_nowait(RenderRequest(
                                key=key, text=b.text, side=b.side, palette=pal, theme=theme,
                                min_width=target, max_width=req_max, use_math=use_math,
                                out_path=out_path, min_height=bh,
                                mode=mode, card=card_opts,
                                style=theme_id,
                            ))
                            log.info("渲染请求 key=%s mode=%s style=%s side=%s text=%r target=%sx>=%s cap=%s card=%s", key[:8], mode, theme_id, b.side, b.text[:24].replace("\n", "\\n"), target, bh, req_max, card_opts)
                        except Exception as e:  # noqa: BLE001
                            self._pending.pop(key, None)
                            self._failed[key] = now
                            log.warning("入队渲染请求失败: %s", e)
                    continue

            path, pw, ph, meta = self._rendered[key]
            if not os.path.exists(path):
                self._rendered.pop(key, None)
                continue
            if meta.get("mode") == "card":
                x = bl + int(meta.get("originDx", 0))
                y = bt + int(meta.get("originDy", 0))
            else:
                if b.side == "left":
                    x = bl - config.TAIL_PX
                else:
                    x = brr + config.TAIL_PX - pw
                y = bt
            if overlay.touch(sid, key, path, x, y):
                shown += 1
                if meta.get("mode") == "card":
                    cards_shown += 1
            else:
                # 覆盖层创建失败：清掉记录，下帧重试（PNG 仍有效，不会重新渲染）
                log.debug("overlay.touch 失败 sid=%s key=%s", sid, key[:8])

        overlay.end_frame()
        self.overlay_total = shown
        state = (snap.chat, md_count, shown, cards_shown, overlay.allowed, overlay._closed, theme_id)
        if state != self._last_state:
            self._last_state = state
            log.info("状态 chat=%r items=%s bubbles=%s markdown=%s overlays=%s cards=%s allowed=%s style=%s", snap.chat, snap.total_items, len(snap.bubbles), md_count, shown, cards_shown, overlay.allowed, theme_id)

    # ------------------------------------------------------------------ helpers
    def _drain_results(self) -> None:
        while True:
            try:
                res = self.res_q.get_nowait()
            except queue.Empty:
                return
            self._pending.pop(res.key, None)
            if res.ok:
                self._rendered[res.key] = (res.out_path, res.width, res.height, res.meta)
                self.rendered_total += 1
                log.info("渲染完成 key=%s %sx%s %sms meta=%s", res.key[:8], res.width, res.height, res.elapsed_ms, res.meta)
            else:
                self._failed[res.key] = time.time()
                log.warning("渲染失败 key=%s error=%s", res.key[:8], res.error)

    @staticmethod
    def _load_cached(path: str) -> Optional[tuple[str, int, int, dict[str, Any]]]:
        """读取同名 PNG + .json 元数据；缺少/不匹配时视为未缓存（重新渲染）。"""
        meta_path = path + ".json"
        if not os.path.exists(path) or not os.path.exists(meta_path):
            return None
        try:
            from PIL import Image

            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
            if not isinstance(meta, dict) or meta.get("mode") not in ("card", "bubble"):
                return None
            with Image.open(path) as im:
                w, h = int(im.size[0]), int(im.size[1])
            if int(meta.get("width", 0)) != w or int(meta.get("height", 0)) != h:
                return None
            return path, w, h, meta
        except Exception:
            return None

    @staticmethod
    def _sample_chat_bg(overlay: OverlayManager, snap: Snapshot) -> Optional[tuple[int, int, int]]:
        """在消息列表最左侧（头像左侧的空白背景）采样聊天背景色。"""
        vp = snap.viewport
        x = vp[0] + 5
        ys = [vp[1] + 14, vp[1] + max(20, (vp[3] - vp[1]) // 3), vp[3] - 14]
        pts = []
        for y in ys:
            rgb = overlay.sample_pixel(x, int(y))
            if rgb is not None:
                pts.append(rgb)
        return _median_rgb(pts)

    @staticmethod
    def _sample_bubble_bg(overlay: OverlayManager, b: Bubble) -> Optional[tuple[int, int, int]]:
        """在气泡顶部内边距处采样气泡底色（取多点中位数，避开文字/圆角/尾巴）。"""
        bl, bt, brr, bb = b.bubble_rect
        bw = brr - bl
        y = bt + 4
        xs = [bl + max(8, min(14, bw // 3)), (bl + brr) // 2, brr - max(8, min(14, bw // 3))]
        pts = []
        for x in xs:
            rgb = overlay.sample_pixel(int(x), int(y))
            if rgb is not None:
                pts.append(rgb)
        rgb = _median_rgb(pts)
        # 完全不透明的黑/纯色异常保护
        if rgb is None or (rgb == (0, 0, 0) and len(pts) < 2):
            return None
        return rgb
