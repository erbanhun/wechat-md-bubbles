# -*- coding: utf-8 -*-
"""系统托盘：暂停/继续、刷新、切换渲染风格、打开日志、退出。"""
from __future__ import annotations

import logging
import os

from . import config, themes

log = logging.getLogger("wmd.tray")


def _make_icon_image():
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    green = (149, 236, 105, 255)
    ink = (17, 17, 17, 255)
    # 圆角气泡 + 左下小尾巴
    d.rounded_rectangle((6, 8, 58, 50), radius=12, fill=green)
    d.polygon([(16, 48), (29, 48), (15, 60)], fill=green)
    font = None
    for fp in (
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\segoeuib.ttf",
    ):
        try:
            font = ImageFont.truetype(fp, 28)
            break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default()
    text = "M↓"
    try:
        box = d.textbbox((0, 0), text, font=font)
        tw, th = box[2] - box[0], box[3] - box[1]
        d.text(((64 - tw) / 2 - box[0], (8 + 50 - th) / 2 - box[1] - 1), text, font=font, fill=ink)
    except Exception:
        d.text((18, 16), "M", fill=ink)
    return img


class Tray:
    """封装 pystray；run() 阻塞主线程，退出时自动返回。"""

    def __init__(self, poller) -> None:
        import pystray
        from pystray import Menu, MenuItem

        self.poller = poller
        self._pystray = pystray
        theme_items = [
            MenuItem(
                theme.label,
                self._make_theme_action(theme.id),
                # pystray 的 checked 回调接收 MenuItem 本身；用默认参数固定主题 id
                checked=lambda _item, tid=theme.id: self.poller.theme_id == tid,
                radio=True,
            )
            for theme in themes.THEMES
        ]
        self.icon = pystray.Icon(
            "wechat-md-bubble",
            _make_icon_image(),
            "微信 Markdown 气泡",
            menu=Menu(
                MenuItem("暂停渲染 / 继续渲染", self._on_toggle),
                MenuItem("刷新（重新检测）", self._on_refresh),
                Menu.SEPARATOR,
                MenuItem("渲染风格", Menu(*theme_items)),
                Menu.SEPARATOR,
                MenuItem("打开日志目录", self._on_open_logs),
                MenuItem("退出", self._on_quit),
            ),
        )

    # pystray 回调签名: (icon, item)
    def _on_toggle(self, icon=None, item=None) -> None:
        if self.poller.paused.is_set():
            self.poller.paused.clear()
            log.info("托盘：继续渲染")
        else:
            self.poller.paused.set()
            log.info("托盘：暂停渲染")
        try:
            self.icon.update_menu()
        except Exception:
            pass

    def _on_refresh(self, icon=None, item=None) -> None:
        log.info("托盘：请求刷新")
        self.poller.request_refresh()

    def _make_theme_action(self, theme_id: str):
        def _action(icon=None, item=None) -> None:
            chosen = self.poller.set_theme(theme_id)
            log.info("托盘：选择渲染风格 %s（%s）", chosen, themes.theme_label(chosen))
            try:
                self.icon.update_menu()
            except Exception:
                pass
        return _action

    def _on_open_logs(self, icon=None, item=None) -> None:
        try:
            os.makedirs(config.LOG_DIR, exist_ok=True)
            os.startfile(str(config.LOG_DIR))  # type: ignore[attr-defined]
        except Exception as e:  # noqa: BLE001
            log.warning("打开日志目录失败: %s", e)

    def _on_quit(self, icon=None, item=None) -> None:
        log.info("托盘：退出")
        self.poller.shutdown()
        try:
            self.icon.stop()
        except Exception:
            pass

    def run(self) -> None:
        self.icon.run()

    def stop(self) -> None:
        try:
            self.icon.stop()
        except Exception:
            pass
