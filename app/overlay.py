# -*- coding: utf-8 -*-
"""外部覆盖层：用 Win32 分层窗口（WS_EX_LAYERED）把渲染好的透明 PNG 盖在微信气泡上。

特点：
- 不注入微信进程，不改微信内存；对微信来说只是屏幕上多了几扇置顶的鼠标穿透小窗
- WS_EX_TRANSPARENT：鼠标/键盘事件全部穿透到下面的微信，不影响点击、滚动、输入
- WS_EX_NOACTIVATE + SW_SHOWNOACTIVATE：显示/隐藏/移动覆盖层都不抢焦点
- WS_EX_TOOLWINDOW：不出现在任务栏 / Alt+Tab
- WS_EX_TOPMOST：保证盖在微信上面
- 每个覆盖层是一扇小窗，位置/尺寸由调用方决定；窗口缓存上限内复用（滚动时只移动，不重建）
"""
from __future__ import annotations

import ctypes
import logging
import os
from collections import OrderedDict
from ctypes import wintypes
from dataclasses import dataclass
from typing import Optional

import numpy as np
from PIL import Image

log = logging.getLogger("wmd.overlay")

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# ---- types -----------------------------------------------------------------
HDC = ctypes.c_void_p
HBITMAP = ctypes.c_void_p
HGDIOBJ = ctypes.c_void_p
HWND = ctypes.c_void_p
HINSTANCE = ctypes.c_void_p
HMENU = ctypes.c_void_p
HICON = ctypes.c_void_p
HBRUSH = ctypes.c_void_p

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t)


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", HINSTANCE),
        ("hIcon", HICON),
        ("hCursor", ctypes.c_void_p),
        ("hbrBackground", HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", HICON),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", HWND),
        ("message", wintypes.UINT),
        ("wParam", ctypes.c_size_t),
        ("lParam", ctypes.c_ssize_t),
        ("time", wintypes.DWORD),
        ("pt", POINT),
        ("lPrivate", wintypes.DWORD),
    ]


# ---- constants -------------------------------------------------------------
WS_POPUP = 0x80000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000

SW_HIDE = 0
SW_SHOWNOACTIVATE = 4

HWND_TOPMOST = HWND(-1)
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_NOOWNERZORDER = 0x0200

ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
DIB_RGB_COLORS = 0

PM_REMOVE = 0x0001
VK_MENU = 0x12  # Alt
VK_CONTROL = 0x11

# ---- prototypes ------------------------------------------------------------
user32.GetDC.argtypes = [HWND]
user32.GetDC.restype = HDC
user32.ReleaseDC.argtypes = [HWND, HDC]
user32.ReleaseDC.restype = ctypes.c_int
gdi32.GetPixel.argtypes = [HDC, ctypes.c_int, ctypes.c_int]
gdi32.GetPixel.restype = wintypes.DWORD
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = HWND
user32.GetWindowThreadProcessId.argtypes = [HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.IsWindowVisible.argtypes = [HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsIconic.argtypes = [HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    HWND, HMENU, HINSTANCE, ctypes.c_void_p,
]
user32.CreateWindowExW.restype = HWND
user32.DestroyWindow.argtypes = [HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [HWND, HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SetWindowPos.restype = wintypes.BOOL
user32.UpdateLayeredWindow.argtypes = [
    HWND, HDC, ctypes.POINTER(POINT), ctypes.POINTER(SIZE),
    HDC, ctypes.POINTER(POINT), wintypes.DWORD, ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
]
user32.UpdateLayeredWindow.restype = wintypes.BOOL
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM
user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, HINSTANCE]
user32.UnregisterClassW.restype = wintypes.BOOL
user32.DefWindowProcW.argtypes = [HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
user32.DefWindowProcW.restype = LRESULT
user32.PeekMessageW.argtypes = [ctypes.POINTER(MSG), HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
user32.PeekMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int

gdi32.CreateCompatibleDC.argtypes = [HDC]
gdi32.CreateCompatibleDC.restype = HDC
gdi32.CreateDIBSection.argtypes = [HDC, ctypes.POINTER(BITMAPINFO), wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), HMENU, wintypes.DWORD]
gdi32.CreateDIBSection.restype = HBITMAP
gdi32.SelectObject.argtypes = [HDC, HGDIOBJ]
gdi32.SelectObject.restype = HGDIOBJ
gdi32.DeleteObject.argtypes = [HGDIOBJ]
gdi32.DeleteObject.restype = ctypes.c_int
gdi32.DeleteDC.argtypes = [HDC]
gdi32.DeleteDC.restype = ctypes.c_int

kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = HINSTANCE
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = ctypes.c_void_p


def pump_messages() -> None:
    """处理当前线程的窗口消息队列（覆盖层窗口属于轮询线程）。"""
    msg = MSG()
    for _ in range(64):
        if not user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
            break
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))


def foreground_process_id() -> int:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def is_alt_down() -> bool:
    return bool(user32.GetAsyncKeyState(VK_MENU) & 0x8000)


def _load_premultiplied_bgra(png_path: str) -> tuple[bytes, int, int]:
    """读 RGBA PNG，做 alpha 预乘并转成 DIB 需要的 BGRA 字节。"""
    with Image.open(png_path) as im:
        im = im.convert("RGBA")
        w, h = im.size
        arr = np.asarray(im, dtype=np.float32)
    alpha = arr[:, :, 3:4] / 255.0
    rgb = np.clip(arr[:, :, :3] * alpha + 0.5, 0, 255).astype(np.uint8)
    a = arr[:, :, 3].astype(np.uint8)
    bgra = np.empty((h, w, 4), dtype=np.uint8)
    bgra[:, :, 0] = rgb[:, :, 2]
    bgra[:, :, 1] = rgb[:, :, 1]
    bgra[:, :, 2] = rgb[:, :, 0]
    bgra[:, :, 3] = a
    return bgra.tobytes(), w, h


@dataclass
class OverlayEntry:
    sid: str
    key: str
    hwnd: int
    x: int
    y: int
    width: int
    height: int
    memdc: int = 0
    hbitmap: int = 0
    old_bitmap: int = 0
    visible: bool = False
    seen_in_frame: bool = False


class OverlayManager:
    """管理所有覆盖层窗口。只应在单一线程（Poller）里调用。"""

    def __init__(self, max_windows: int = 48) -> None:
        self.max_windows = max(4, int(max_windows))
        self.entries: "OrderedDict[str, OverlayEntry]" = OrderedDict()
        self.allowed = False
        self.screen_dc = user32.GetDC(None)
        if not self.screen_dc:
            raise OSError("GetDC(None) 失败")
        self.class_name = f"WmdOverlay_{os.getpid()}"
        self.hinstance = kernel32.GetModuleHandleW(None)
        self._wndproc = WNDPROC(self._static_wndproc)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = 0
        wc.lpfnWndProc = self._wndproc
        wc.cbClsExtra = 0
        wc.cbWndExtra = 0
        wc.hInstance = self.hinstance
        wc.hIcon = None
        wc.hCursor = None
        wc.hbrBackground = None
        wc.lpszMenuName = None
        wc.lpszClassName = self.class_name
        wc.hIconSm = None
        atom = user32.RegisterClassExW(ctypes.byref(wc))
        if not atom:
            err = ctypes.get_last_error()
            raise OSError(f"RegisterClassExW 失败 err={err}")
        self._atom = atom
        self._seen: set[str] = set()
        self._blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        self._closed = False

    # ------------------------------------------------------------------
    @staticmethod
    def _static_wndproc(hwnd, msg, wparam, lparam):  # noqa: ANN001
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    # ------------------------------------------------------------------
    def sample_pixel(self, x: int, y: int) -> Optional[tuple[int, int, int]]:
        """读取屏幕上某点的 RGB（COLORREF 为 0x00BBGGRR）。"""
        if not self.screen_dc:
            return None
        c = gdi32.GetPixel(self.screen_dc, int(x), int(y))
        if c == 0xFFFFFFFF:  # CLR_INVALID
            return None
        return (c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF)

    def set_allowed(self, allowed: bool) -> None:
        """总开关：False 时立刻隐藏所有覆盖层（切到别的应用 / 按住 Alt / 暂停渲染）。"""
        if allowed == self.allowed:
            return
        self.allowed = allowed
        if not allowed:
            self.hide_all()

    def hide_all(self) -> None:
        for e in self.entries.values():
            if e.visible:
                user32.ShowWindow(e.hwnd, SW_HIDE)
                e.visible = False

    # ------------------------------------------------------------------
    def begin_frame(self) -> None:
        self._seen.clear()
        for e in self.entries.values():
            e.seen_in_frame = False

    def touch(self, sid: str, key: str, png_path: str, x: int, y: int) -> bool:
        """声明这一帧该气泡需要覆盖层；必要时创建窗口 / 移动位置 / 显示。"""
        try:
            with Image.open(png_path) as im:
                w, h = im.size
        except Exception as e:  # noqa: BLE001
            log.warning("overlay: PNG 读取失败 %s: %s", png_path, e)
            return False
        x, y, w, h = int(x), int(y), int(w), int(h)
        if w <= 0 or h <= 0:
            return False
        e = self.entries.get(sid)
        if e is not None and (e.key != key or e.width != w or e.height != h):
            self._destroy_entry(sid)
            e = None
        if e is None:
            e = self._create_entry(sid, key, png_path, x, y, w, h)
            if e is None:
                return False
            self.entries[sid] = e
        else:
            if e.x != x or e.y != y:
                if not self._update_window(e, x, y):
                    log.warning("overlay: UpdateLayeredWindow 移动失败 sid=%s", sid)
                else:
                    e.x, e.y = x, y
        self.entries.move_to_end(sid)
        self._seen.add(sid)
        e.seen_in_frame = True
        if self.allowed and not e.visible:
            user32.ShowWindow(e.hwnd, SW_SHOWNOACTIVATE)
            e.visible = True
        return True

    def end_frame(self) -> None:
        # 隐藏本帧没出现的
        for e in self.entries.values():
            if not e.seen_in_frame and e.visible:
                user32.ShowWindow(e.hwnd, SW_HIDE)
                e.visible = False
        # 超出缓存上限时淘汰最久未用的“隐藏”覆盖层
        if len(self.entries) > self.max_windows:
            for sid in list(self.entries.keys()):
                if len(self.entries) <= self.max_windows:
                    break
                e = self.entries[sid]
                if not e.seen_in_frame:
                    self._destroy_entry(sid)

    # ------------------------------------------------------------------
    def _create_entry(self, sid: str, key: str, png_path: str, x: int, y: int, w: int, h: int) -> Optional[OverlayEntry]:
        try:
            raw, pw, ph = _load_premultiplied_bgra(png_path)
        except Exception as e:  # noqa: BLE001
            log.warning("overlay: 预乘转换失败 %s: %s", png_path, e)
            return None
        if (pw, ph) != (w, h):
            w, h = pw, ph

        memdc = gdi32.CreateCompatibleDC(self.screen_dc)
        hbitmap = None
        old = None
        hwnd = None
        try:
            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = w
            bmi.bmiHeader.biHeight = -h  # top-down
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = 0  # BI_RGB
            bits = ctypes.c_void_p()
            hbitmap = gdi32.CreateDIBSection(self.screen_dc, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits), None, 0)
            if not hbitmap or not bits.value:
                raise OSError(f"CreateDIBSection 失败 err={ctypes.get_last_error()}")
            ctypes.memmove(bits.value, raw, len(raw))
            old = gdi32.SelectObject(memdc, hbitmap)

            ex_style = WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_NOACTIVATE
            hwnd = user32.CreateWindowExW(
                ex_style, self.class_name, "wmd-overlay", WS_POPUP,
                x, y, w, h, None, None, self.hinstance, None,
            )
            if not hwnd:
                raise OSError(f"CreateWindowExW 失败 err={ctypes.get_last_error()}")

            if not self._update_window_raw(hwnd, memdc, x, y, w, h):
                raise OSError(f"UpdateLayeredWindow 失败 err={ctypes.get_last_error()}")
        except Exception as e:  # noqa: BLE001
            log.warning("overlay: 创建覆盖层失败 sid=%s: %s", sid, e)
            if hwnd:
                user32.DestroyWindow(hwnd)
            if old and memdc:
                gdi32.SelectObject(memdc, old)
            if hbitmap:
                gdi32.DeleteObject(hbitmap)
            if memdc:
                gdi32.DeleteDC(memdc)
            return None

        return OverlayEntry(
            sid=sid, key=key, hwnd=hwnd, x=x, y=y, width=w, height=h,
            memdc=memdc, hbitmap=hbitmap, old_bitmap=old, visible=False,
        )

    def _update_window_raw(self, hwnd: int, memdc: int, x: int, y: int, w: int, h: int) -> bool:
        dst = POINT(x, y)
        size = SIZE(w, h)
        src = POINT(0, 0)
        return bool(user32.UpdateLayeredWindow(
            hwnd, self.screen_dc, ctypes.byref(dst), ctypes.byref(size),
            memdc, ctypes.byref(src), 0, ctypes.byref(self._blend), ULW_ALPHA,
        ))

    def _update_window(self, e: OverlayEntry, x: int, y: int) -> bool:
        return self._update_window_raw(e.hwnd, e.memdc, x, y, e.width, e.height)

    def _destroy_entry(self, sid: str) -> None:
        e = self.entries.pop(sid, None)
        self._seen.discard(sid)
        if e is None:
            return
        try:
            user32.DestroyWindow(e.hwnd)
        except Exception:
            pass
        try:
            if e.memdc and e.old_bitmap:
                gdi32.SelectObject(e.memdc, e.old_bitmap)
            if e.hbitmap:
                gdi32.DeleteObject(e.hbitmap)
            if e.memdc:
                gdi32.DeleteDC(e.memdc)
        except Exception:
            pass

    def cleanup(self) -> None:
        if self._closed:
            return
        self._closed = True
        for sid in list(self.entries.keys()):
            self._destroy_entry(sid)
        try:
            if self.screen_dc:
                user32.ReleaseDC(None, self.screen_dc)
                self.screen_dc = None
            user32.UnregisterClassW(self.class_name, self.hinstance)
        except Exception:
            pass
