# -*- coding: utf-8 -*-
"""P0-2 真实微信前台四风格验收脚本（需要本机未锁屏，微信 3.9.x 已登录）。

会自动：结束旧的 wechat_md 进程 → 对 paper/minimal/ink/night 各起一个实例 →
还原并置前微信窗口 → 校验 WmdOverlay 可见窗口与状态日志 → 截全窗与气泡特写 →
模拟按住/松开 Alt 验证隐藏与恢复 → 最后用 run.vbs 拉起默认 paper 验证真实启动器。
结束后把微信恢复到进入脚本前的窗口状态（原本最小化则恢复最小化）。不发任何微信消息。
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

# 必须在任何窗口/截图坐标读取前设为物理像素感知
try:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    pass

from PIL import Image, ImageChops, ImageStat  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "shots" / "p0_2"
OUT.mkdir(parents=True, exist_ok=True)
LOG_FILE = ROOT / "logs" / "app.log"

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.c_void_p]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [
        ("length", wintypes.UINT),
        ("flags", wintypes.UINT),
        ("showCmd", wintypes.UINT),
        ("ptMinPosition", POINT),
        ("ptMaxPosition", POINT),
        ("rcNormalPosition", wintypes.RECT),
    ]


def rect_of(hwnd: int) -> tuple[int, int, int, int]:
    rc = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rc))
    return (rc.left, rc.top, rc.right, rc.bottom)


def visible_overlays(pid: int) -> list[tuple[int, tuple[int, int, int, int]]]:
    prefix = f"WmdOverlay_{pid}"
    found: list[tuple[int, tuple[int, int, int, int]]] = []

    def cb(hwnd, lparam):
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        if buf.value.startswith(prefix) and user32.IsWindowVisible(hwnd):
            found.append((int(hwnd), rect_of(hwnd)))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return found


def bring_front(hwnd: int) -> None:
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    fg = user32.GetForegroundWindow()
    cur_tid = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    # 模拟一次极短 Alt 点击解除 Windows 前台锁；松开后再等覆盖层判定非 Alt 状态
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    attached = bool(fg_tid and fg_tid != cur_tid and user32.AttachThreadInput(cur_tid, fg_tid, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(cur_tid, fg_tid, False)


def grab(rect: tuple[int, int, int, int]) -> Image.Image:
    return ImageGrab.grab(bbox=rect, all_screens=True)  # type: ignore[name-defined]


from PIL import ImageGrab  # noqa: E402


def mean_diff(a: Image.Image, b: Image.Image) -> float:
    if a.size != b.size:
        return 999.0
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3.0


def running_app_pids() -> list[int]:
    ps = (
        "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | "
        "Where-Object { $_.CommandLine -like '*wechat_md.py*' } | "
        "Select-Object -ExpandProperty ProcessId"
    )
    out = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", ps],
        capture_output=True, text=True, timeout=20,
    ).stdout
    return [int(x) for x in out.split() if x.strip().isdigit()]


def kill_pids(pids: list[int]) -> None:
    for pid in pids:
        subprocess.run(["taskkill.exe", "/PID", str(pid), "/F"], capture_output=True, timeout=10)
    deadline = time.time() + 6
    while time.time() < deadline:
        if not any(p in running_app_pids() for p in pids):
            return
        time.sleep(0.3)


def log_tail_from(offset: int) -> str:
    if not LOG_FILE.exists():
        return ""
    with LOG_FILE.open("rb") as f:
        f.seek(offset)
        return f.read().decode("utf-8", "replace")


def wait_for_overlay(pid: int, theme: str, log_offset: int, timeout: float = 40.0) -> tuple[list, str]:
    deadline = time.time() + timeout
    tail = ""
    while time.time() < deadline:
        ov = visible_overlays(pid)
        tail = log_tail_from(log_offset)
        if ov and f"style={theme}" in tail and "allowed=True" in tail:
            # 再稳定 1 秒，确认覆盖层位置/尺寸不再变
            r1 = sorted(r for _, r in ov)
            time.sleep(1.2)
            r2 = sorted(r for _, r in visible_overlays(pid))
            if r1 and r1 == r2:
                return visible_overlays(pid), tail
        time.sleep(0.5)
    raise AssertionError(f"主题 {theme} 等待覆盖层超时；日志尾部：\n{tail[-1500:]}")


def main() -> int:
    hwnd = user32.FindWindowW("WeChatMainWndForPC", None)
    if not hwnd:
        print("FAIL: 未找到微信主窗口")
        return 2

    wp = WINDOWPLACEMENT()
    wp.length = ctypes.sizeof(WINDOWPLACEMENT)
    user32.GetWindowPlacement(hwnd, ctypes.byref(wp))
    was_iconic = bool(user32.IsIconic(hwnd))
    orig_normal_rect = (wp.rcNormalPosition.left, wp.rcNormalPosition.top, wp.rcNormalPosition.right, wp.rcNormalPosition.bottom)
    print(f"初始微信状态：iconic={was_iconic} normal_rect={orig_normal_rect}")

    cfg_file = ROOT / "config.json"
    orig_cfg = cfg_file.read_bytes() if cfg_file.exists() else None

    report: dict = {"themes": {}, "runvbs": {}}
    clean_env = {k: v for k, v in os.environ.items() if k != "WMD_THEME"}
    pythonw311 = str(Path(sys.executable).with_name("pythonw.exe"))
    if sys.version_info[:2] != (3, 11) or not Path(pythonw311).exists():
        pythonw311 = subprocess.check_output(
            ["py", "-3.11", "-c", "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))"],
            text=True,
        ).strip()

    try:
        kill_pids(running_app_pids())
        bring_front(hwnd)
        time.sleep(0.6)
        wr = rect_of(hwnd)
        # 若还原后超出屏幕或太贴边，移到 (40, 30) 便于截图，结束时由 SetWindowPlacement 恢复原位
        if wr[0] < 0 or wr[1] < 0 or wr[2] > 1920 or wr[3] > 1080:
            user32.SetWindowPos(hwnd, 0, 40, 30, 0, 0, 0x0041)  # NOSIZE|NOZORDER|NOACTIVATE
            time.sleep(0.4)
        wr = rect_of(hwnd)
        print(f"测试用微信窗口矩形：{wr}")

        for theme in ("paper", "minimal", "ink", "night"):
            log_offset = LOG_FILE.stat().st_size if LOG_FILE.exists() else 0
            env = dict(clean_env, WMD_THEME=theme)
            proc = subprocess.Popen(
                [pythonw311, str(ROOT / "wechat_md.py")],
                cwd=ROOT, env=env,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            try:
                bring_front(hwnd)
                ov, tail = wait_for_overlay(proc.pid, theme, log_offset)
                bring_front(hwnd)
                time.sleep(0.8)
                assert user32.GetForegroundWindow() == hwnd, f"{theme}: 微信不在前台 fg={user32.GetForegroundWindow()}"
                wr = rect_of(hwnd)
                full_img = grab(wr)
                full_path = OUT / f"{theme}_full.png"
                full_img.save(full_path)

                # 覆盖层矩形并集区域截图特写（含外扩 16px 看边缘擦除与相邻行）
                rs = [r for _, r in ov]
                x1 = max(0, min(r[0] for r in rs) - wr[0] - 16)
                y1 = max(0, min(r[1] for r in rs) - wr[1] - 16)
                x2 = min(wr[2] - wr[0], max(r[2] for r in rs) - wr[0] + 16)
                y2 = min(wr[3] - wr[1], max(r[3] for r in rs) - wr[1] + 16)
                crop_box = (x1, y1, x2, y2)
                crop_img = full_img.crop(crop_box)
                crop_path = OUT / f"{theme}_crop.png"
                crop_img.save(crop_path)

                # Alt 按住 → 覆盖层应全部隐藏；松开 → 恢复
                user32.keybd_event(0x12, 0, 0, 0)
                alt_hidden = False
                for _ in range(20):
                    if not visible_overlays(proc.pid):
                        alt_hidden = True
                        break
                    time.sleep(0.1)
                time.sleep(0.3)
                alt_img = grab(wr)
                user32.keybd_event(0x12, 0, 2, 0)
                restored_ok = False
                for _ in range(20):
                    if visible_overlays(proc.pid):
                        restored_ok = True
                        break
                    time.sleep(0.1)
                time.sleep(0.6)
                restored_img = grab(wr)

                alt_crop = alt_img.crop(crop_box)
                restored_crop = restored_img.crop(crop_box)
                d_alt = mean_diff(crop_img, alt_crop)
                d_restored = mean_diff(crop_img, restored_crop)
                alt_img.save(OUT / f"{theme}_alt.png")
                alt_crop.save(OUT / f"{theme}_crop_alt.png")
                restored_crop.save(OUT / f"{theme}_crop_restored.png")

                status_lines = [l for l in tail.splitlines() if "状态 chat=" in l]
                win_aware = int(user32.GetAwarenessFromDpiAwarenessContext(user32.GetWindowDpiAwarenessContext(ov[0][0])))
                ok = alt_hidden and restored_ok and d_alt > 3.0 and d_restored < 2.0 and "DPI 感知模式：per_monitor_v2" in tail and win_aware == 2
                report["themes"][theme] = {
                    "ok": ok,
                    "visible_overlays": len(ov),
                    "overlay_rects": rs,
                    "alt_hidden": alt_hidden,
                    "alt_restored": restored_ok,
                    "diff_alt": round(d_alt, 2),
                    "diff_restored": round(d_restored, 2),
                    "status_line": status_lines[-1] if status_lines else "",
                    "errors_in_log": [l for l in tail.splitlines() if "ERROR" in l or "WARNING" in l],
                }
                print(f"[{theme}] ok={ok} overlays={len(ov)} diff_alt={d_alt:.2f} diff_restored={d_restored:.2f} status={status_lines[-1] if status_lines else ''}")
            finally:
                kill_pids([proc.pid] + [p for p in running_app_pids() if p == proc.pid])
                time.sleep(0.5)

        # 新版 run.vbs 真实拉起默认 paper（不设置 WMD_THEME）
        log_offset = LOG_FILE.stat().st_size if LOG_FILE.exists() else 0
        subprocess.run(["wscript.exe", str(ROOT / "run.vbs")], check=True, timeout=20)
        new_pids = running_app_pids()
        assert len(new_pids) == 1, f"run.vbs 拉起进程数异常: {new_pids}"
        app_pid = new_pids[0]
        # 确认进程可执行路径确实是 3.11 pythonw
        ps_path = (
            f"(Get-CimInstance Win32_Process -Filter \"ProcessId={app_pid}\").ExecutablePath"
        )
        exe_path = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps_path], capture_output=True, text=True, timeout=15).stdout.strip()
        bring_front(hwnd)
        ov, tail = wait_for_overlay(app_pid, "paper", log_offset)
        time.sleep(0.8)
        wr = rect_of(hwnd)
        grab(wr).save(OUT / "runvbs_paper_full.png")
        report["runvbs"] = {
            "ok": os.path.normcase(os.path.normpath(exe_path)) == os.path.normcase(os.path.normpath(pythonw311)) and len(ov) >= 1,
            "pid": app_pid,
            "exe": exe_path,
            "visible_overlays": len(ov),
            "status_line": [l for l in tail.splitlines() if "状态 chat=" in l][-1:] or [],
        }
        print(f"[run.vbs] {report['runvbs']}")
    finally:
        # 恢复 config.json 与微信原始窗口状态（最小化/原位）
        if orig_cfg is not None:
            cfg_file.write_bytes(orig_cfg)
        elif cfg_file.exists():
            cfg_file.unlink()
        try:
            wp2 = WINDOWPLACEMENT()
            wp2.length = ctypes.sizeof(WINDOWPLACEMENT)
            user32.GetWindowPlacement(hwnd, ctypes.byref(wp2))
            wp.rcNormalPosition.left, wp.rcNormalPosition.top = orig_normal_rect[0], orig_normal_rect[1]
            wp.rcNormalPosition.right, wp.rcNormalPosition.bottom = orig_normal_rect[2], orig_normal_rect[3]
            user32.SetWindowPlacement(hwnd, ctypes.byref(wp))
            if was_iconic:
                user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
        except Exception as e:
            print("恢复微信窗口状态失败：", e)

    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    all_ok = all(v["ok"] for v in report["themes"].values()) and report["runvbs"]["ok"]
    print("FOREGROUND_THEME_CHECK_OK" if all_ok else "FOREGROUND_THEME_CHECK_PARTIAL")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
