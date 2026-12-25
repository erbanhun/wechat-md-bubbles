# -*- coding: utf-8 -*-
"""微信 Markdown 气泡渲染器 —— 启动入口。

用法：
    python wechat_md.py            # 带系统托盘运行（推荐用 pythonw / run.vbs 无黑框启动）
    python wechat_md.py --no-tray  # 无托盘（控制台调试，Ctrl+C 退出）
    python wechat_md.py --diagnose # 只打印当前聊天识别结果，不覆盖任何东西

原理：UI Automation 只读获取微信 3.9.x 当前会话的气泡文本与矩形 → 识别 Markdown →
Playwright 无头浏览器渲染透明 PNG → 原生 Win32 分层窗口（鼠标穿透、不抢焦点）盖在气泡上。
不注入微信、不改微信文件、不发网络请求。
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler

from app import config, themes

_MUTEX_NAME = "Local\\WeChatMdBubble_SingleInstance_6767"
_MUTEX_HANDLE = None  # 进程存活期间保持引用，退出自动释放
_DPI_MODE = "unknown"


def _set_dpi_awareness() -> str:
    """显式设置 Per Monitor V2，必须在导入 uiautomation / 建窗口前调用。

    uiautomation 在 import 时也会调 shcore.SetProcessDpiAwareness(2)（V1）并忽略返回码；
    我们先占住 V2，它后续调用只会无害失败。失败按 V1 -> SystemAware 顺序降级。
    """
    global _DPI_MODE
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    u32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    u32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
    try:
        if u32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            _DPI_MODE = "per_monitor_v2"
            return _DPI_MODE
    except Exception:
        pass
    try:
        shcore = ctypes.WinDLL("shcore")
        if shcore.SetProcessDpiAwareness(2) == 0:  # S_OK
            _DPI_MODE = "per_monitor_v1"
            return _DPI_MODE
    except Exception:
        pass
    try:
        if u32.SetProcessDPIAware():
            _DPI_MODE = "system_aware"
            return _DPI_MODE
    except Exception:
        pass
    _DPI_MODE = "unaware"
    return _DPI_MODE


def setup_logging(console: bool = True, level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger("wmd")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False
    if logger.handlers:
        return logger
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = RotatingFileHandler(str(config.LOG_DIR / "app.log"), maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    if console and sys.stderr is not None:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(fmt)
        logger.addHandler(sh)
    return logger


def _acquire_single_instance():
    """返回互斥体句柄；已有实例在运行时返回 None。"""
    global _MUTEX_HANDLE
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    k32.CreateMutexW.restype = ctypes.c_void_p
    h = k32.CreateMutexW(None, False, _MUTEX_NAME)
    err = ctypes.get_last_error()
    if not h:
        return 1  # 无法创建互斥体时不阻止启动
    if err == 183:  # ERROR_ALREADY_EXISTS
        k32.CloseHandle(h)
        return None
    _MUTEX_HANDLE = h
    return h


def _show_fatal_box(msg: str, title: str = "微信 Markdown 气泡 - 启动失败") -> None:
    """pythonw 无控制台，致命错误必须弹窗可见，否则用户只看到「双击没反应」。"""
    try:
        log_file = config.LOG_DIR / "app.log"
        ctypes.windll.user32.MessageBoxW(0, f"{msg}\n\n详细日志：{log_file}", title, 0x10)
    except Exception:
        pass


def diagnose() -> int:
    """只读诊断：打印当前聊天窗口里识别到的气泡与 Markdown 检测结果。"""
    from app.markdown_detect import choose_body_width, detect_markdown
    from app.wechat_reader import WeChatReader

    reader = WeChatReader()
    if not reader.locate(force=True):
        print("未找到微信窗口（WeChatMainWndForPC）")
        return 1
    snap = reader.read()
    if snap is None:
        print("读取消息列表失败")
        return 1
    style_id = themes.load_theme()
    print(f"style={style_id!r}（{themes.theme_label(style_id)}） dpi_awareness={_DPI_MODE}")
    print(f"chat={snap.chat!r} hwnd={snap.hwnd} pid={snap.pid} items={snap.total_items} viewport={snap.viewport}")
    for b in snap.bubbles:
        info = detect_markdown(b.text)
        max_cfg = config.MAX_WIDTH_OVERRIDE if config.MAX_WIDTH_OVERRIDE > 0 else config.MAX_BODY_WIDTH
        avail = (snap.viewport[2] - b.bubble_rect[0]) if b.side == "left" else (b.bubble_rect[2] - snap.viewport[0])
        target = choose_body_width(b.bubble_width, info, max_cfg, avail)
        flag = "MD" if info.is_markdown else "--"
        prev = b.text.replace("\n", "\\n")[:34]
        print(f"  [{b.index:>2}] {b.side:<5} {b.bubble_width}x{b.bubble_height:<3} rect={b.bubble_rect} {flag} lvl={info.complex_level} feat={sorted(info.features)} target={target} text={prev!r}")
    return 0


def main(argv=None) -> int:
    _set_dpi_awareness()  # 抢在 uiautomation / UIA / 任何窗口创建之前
    parser = argparse.ArgumentParser(description="微信 Markdown 气泡渲染器（外部覆盖层，不改微信）")
    parser.add_argument("--no-tray", action="store_true", help="不显示托盘图标（控制台调试；Ctrl+C 退出）")
    parser.add_argument("--diagnose", action="store_true", help="只打印当前聊天识别结果后退出")
    parser.add_argument("--log-level", default="INFO", help="DEBUG/INFO/WARNING")
    args = parser.parse_args(argv)

    if args.diagnose or args.no_tray:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:
            pass
    logger = setup_logging(console=True, level=args.log_level)
    is_gui = not (args.diagnose or args.no_tray)

    def _excepthook(exc_type, exc, tb):
        logger.error("未捕获异常导致退出", exc_info=(exc_type, exc, tb))
        if is_gui:
            detail = str(exc).strip() or exc_type.__name__
            _show_fatal_box(f"程序异常退出：\n{exc_type.__name__}: {detail[:500]}", "微信 Markdown 气泡 - 异常退出")

    sys.excepthook = _excepthook
    logger.info("DPI 感知模式：%s", _DPI_MODE)

    if args.diagnose:
        return diagnose()

    if not config.PAGE_FILE.exists():
        logger.error("缺少渲染页面 %s；请确认 assets/ 目录完整", config.PAGE_FILE)
        if is_gui:
            _show_fatal_box(f"缺少渲染页面：\n{config.PAGE_FILE}\n请确认 assets/ 目录完整后重试。")
        return 1

    if _acquire_single_instance() is None:
        msg = "微信 Markdown 气泡已经在运行（请查看系统托盘图标）。"
        logger.info(msg)
        if not args.no_tray:
            try:
                ctypes.windll.user32.MessageBoxW(0, msg, "微信 Markdown 气泡", 0x40)
            except Exception:
                pass
        return 0

    from app.main import Poller

    stop = threading.Event()
    poller = Poller(stop)

    if args.no_tray:
        logger.info("以无托盘模式启动（Ctrl+C 退出）")
        poller.start()
        try:
            while poller.is_alive():
                poller.join(0.4)
        except KeyboardInterrupt:
            logger.info("收到 Ctrl+C，正在退出…")
            stop.set()
            poller.join(6)
        return 0

    try:
        from app.tray import Tray
    except Exception as e:  # noqa: BLE001
        logger.error("无法加载系统托盘（pystray/Pillow 缺失？）: %s；可改用 --no-tray 运行", e)
        if is_gui:
            _show_fatal_box(
                f"无法加载系统托盘（pystray / Pillow 缺失或环境异常）：\n{e}\n\n"
                "可先运行 python wechat_md.py --no-tray 排查。"
            )
        return 1

    logger.info("启动：托盘 + 轮询线程")
    poller.start()
    tray = Tray(poller)
    try:
        tray.run()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        poller.join(6)
        logger.info("已退出")
    return 0


if __name__ == "__main__":
    sys.exit(main())
