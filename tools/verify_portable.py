# -*- coding: utf-8 -*-
"""验收 dist/ 下的绿色 zip（不删任何文件/目录，测完恢复项目自身的默认实例与微信窗口状态）。

步骤：校验 SHA256 → 解压到系统 Temp 全新目录 → 校验内置 python.exe 在 -I 隔离模式下可用 →
在「纯净 PATH + 故意注入错误 PYTHONHOME/PYTHONPATH」环境下双击运行包内 run.vbs →
验证拉起的 pythonw.exe 确实来自解压目录、真实微信前台出现纸卡覆盖层并截屏 →
结束后停掉便携实例、恢复原项目 run.vbs 默认实例与微信原始最小化状态。
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from ctypes import wintypes
from pathlib import Path

from PIL import ImageGrab

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = json.loads((ROOT / "dist" / "portable-manifest.json").read_text(encoding="utf-8"))
ZIP_PATH = Path(MANIFEST["zip"])
SHOT_DIR = ROOT / "shots" / "p0_2"
SHOT_DIR.mkdir(parents=True, exist_ok=True)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.c_void_p]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]


def visible_overlays(pid: int) -> list[tuple[int, int, int, int]]:
    prefix = f"WmdOverlay_{pid}"
    found: list[tuple[int, int, int, int]] = []

    def cb(hwnd, lparam):
        buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, buf, 128)
        if buf.value.startswith(prefix) and user32.IsWindowVisible(hwnd):
            rc = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rc))
            found.append((rc.left, rc.top, rc.right, rc.bottom))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return found


def bring_front(hwnd: int) -> None:
    user32.ShowWindow(hwnd, 9)
    fg = user32.GetForegroundWindow()
    cur_tid = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    attached = bool(fg_tid and fg_tid != cur_tid and user32.AttachThreadInput(cur_tid, fg_tid, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(cur_tid, fg_tid, False)


def app_pids() -> list[int]:
    out = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command",
         "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | "
         "Where-Object { $_.CommandLine -like '*wechat_md.py*' } | Select-Object -ExpandProperty ProcessId"],
        capture_output=True, text=True, timeout=20,
    ).stdout
    return [int(x) for x in out.split() if x.strip().isdigit()]


def kill_pids(pids: list[int]) -> None:
    for pid in pids:
        subprocess.run(["taskkill.exe", "/PID", str(pid), "/F"], capture_output=True, timeout=10)
    deadline = time.time() + 6
    while time.time() < deadline:
        if not any(p in app_pids() for p in pids):
            return
        time.sleep(0.3)


def main() -> int:
    sha = hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest()
    assert sha == MANIFEST["sha256"], f"zip SHA256 不匹配: {sha} != {MANIFEST['sha256']}"
    print(f"SHA256 OK: {sha}")

    extract_root = Path(tempfile.mkdtemp(prefix="wmd_portable_verify_"))
    with zipfile.ZipFile(ZIP_PATH) as zf:
        zf.extractall(extract_root)
    pkg = extract_root / "wechat-md-bubbles"
    assert (pkg / "pythonw.exe").exists() and (pkg / "wechat_md.py").exists()
    print(f"解压目录（保留不删）：{pkg}")

    # 1. -I 隔离模式 + 错误 PYTHONHOME 环境下直接测内置 python（-I 本身忽略 PYTHONHOME）
    p = subprocess.run(
        [str(pkg / "python.exe"), "-I", "-c", "import sys,playwright,pystray,uiautomation,markdown_it,PIL;print('ISO_OK', sys.prefix)"],
        capture_output=True, text=True, timeout=30,
        env={**os.environ, "PYTHONHOME": r"C:\nonexistent_bogus_home", "PYTHONPATH": r"C:\bogus"},
    )
    assert p.returncode == 0 and "ISO_OK" in p.stdout, p.stderr
    print("内置 python.exe -I 隔离导入 OK：", p.stdout.strip())

    hwnd = user32.FindWindowW("WeChatMainWndForPC", None)
    assert hwnd, "未找到微信主窗口"

    class POINT(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    class WP(ctypes.Structure):
        _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("showCmd", wintypes.UINT),
                    ("ptMinPosition", POINT), ("ptMaxPosition", POINT), ("rcNormalPosition", wintypes.RECT)]

    wp = WP()
    wp.length = ctypes.sizeof(WP)
    user32.GetWindowPlacement(hwnd, ctypes.byref(wp))
    was_iconic = bool(user32.IsIconic(hwnd))
    orig_normal = (wp.rcNormalPosition.left, wp.rcNormalPosition.top, wp.rcNormalPosition.right, wp.rcNormalPosition.bottom)

    cfg_file = ROOT / "config.json"
    orig_cfg = cfg_file.read_bytes() if cfg_file.exists() else None

    # 贴近「一台没装 Python、但装有 Chrome/Edge 的普通电脑」：保留正常系统环境，只抹掉 PATH 里的 Python
    # 并故意注入错误的 PYTHONHOME/PYTHONPATH，验证便携包只靠自己的内置运行时工作。
    hostile_env = dict(os.environ)
    # Git Bash 下环境变量名可能是大写形式，补齐 Python / Windows 子进程必须的键
    sysroot = next((v for k, v in hostile_env.items() if k.upper() == "SYSTEMROOT"), r"C:\Windows")
    if not any(k.upper() == "SYSTEMROOT" for k in hostile_env):
        hostile_env["SystemRoot"] = sysroot
    if not any(k.upper() == "WINDIR" for k in hostile_env):
        hostile_env["WINDIR"] = sysroot
    hostile_env["PATH"] = r"C:\Windows\System32;C:\Windows"
    hostile_env["PYTHONHOME"] = r"C:\definitely_wrong_python_home"
    hostile_env["PYTHONPATH"] = r"C:\definitely_wrong_python_path"
    for k in list(hostile_env):
        if k.upper() in ("PYTHONIOENCODING", "PYTHONUTF8"):
            hostile_env.pop(k, None)
    print("hostile env: 无 Python 的 PATH + 错误 PYTHONHOME/PYTHONPATH，SystemRoot =", sysroot)

    try:
        kill_pids(app_pids())
        wscript = Path(sysroot) / "System32" / "wscript.exe"
        subprocess.run([str(wscript), str(pkg / "run.vbs")], check=True, timeout=20, env=hostile_env)

        # 找到由解压目录 pythonw.exe 启动的实例
        ps = (
            f"Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | "
            f"Where-Object {{ $_.CommandLine -like '*wechat_md.py*' }} | "
            f"Select-Object ProcessId,ExecutablePath | ConvertTo-Json -Compress"
        )
        raw = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=20).stdout
        procs = json.loads(raw) if raw.strip() else []
        if isinstance(procs, dict):
            procs = [procs]
        matched = [x for x in procs if os.path.normcase(x["ExecutablePath"]) == os.path.normcase(str(pkg / "pythonw.exe"))]
        assert len(matched) == 1, f"未找到来自解压目录的实例: {procs}"
        pid = int(matched[0]["ProcessId"])
        print(f"便携包实例已拉起：PID={pid} exe={matched[0]['ExecutablePath']}")

        bring_front(hwnd)
        time.sleep(0.8)
        rc = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rc))
        wr = (rc.left, rc.top, rc.right, rc.bottom)
        if wr[0] < 0 or wr[1] < 0 or wr[2] > 1920 or wr[3] > 1080:
            user32.SetWindowPos(hwnd, 0, 40, 30, 0, 0, 0x0041)
            time.sleep(0.5)

        log_file = pkg / "logs" / "app.log"
        deadline = time.time() + 45
        ov = []
        tail = ""
        while time.time() < deadline:
            bring_front(hwnd)
            ov = visible_overlays(pid)
            tail = log_file.read_text(encoding="utf-8", errors="replace") if log_file.exists() else ""
            if ov and "allowed=True" in tail and "style=paper" in tail and "cards=" in tail:
                time.sleep(1.0)
                break
            time.sleep(0.6)
        assert ov and "allowed=True" in tail, f"便携包未正常渲染覆盖层，日志：\n{tail[-1500:]}"

        user32.GetWindowRect(hwnd, ctypes.byref(rc))
        ImageGrab.grab(bbox=(rc.left, rc.top, rc.right, rc.bottom), all_screens=True).save(SHOT_DIR / "portable_zip_real_wechat.png")
        errs = [l for l in tail.splitlines() if "ERROR" in l]
        assert not errs, f"便携包日志有 ERROR: {errs}"
        ch_lines = [l for l in tail.splitlines() if "renderer:" in l and ("启动成功" in l or "回退" in l)]
        print("便携包实际使用的浏览器：", ch_lines[-1].strip() if ch_lines else "(未记录)")
        print("便携 zip 在有毒环境下真实微信渲染 OK，覆盖层矩形：", ov)
    finally:
        # 停掉便携包进程（不删其文件），恢复原项目 run.vbs 默认实例与微信初始状态
        for pid in app_pids():
            try:
                ps_exe = subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                                         f"(Get-CimInstance Win32_Process -Filter \"ProcessId={pid}\").ExecutablePath"],
                                        capture_output=True, text=True, timeout=10).stdout.strip()
                if os.path.normcase(ps_exe) == os.path.normcase(str(pkg / "pythonw.exe")):
                    kill_pids([pid])
            except Exception:
                pass
        subprocess.run(["wscript.exe", str(ROOT / "run.vbs")], timeout=20)
        time.sleep(2)
        if orig_cfg is not None:
            cfg_file.write_bytes(orig_cfg)
        try:
            wp.rcNormalPosition.left, wp.rcNormalPosition.top = orig_normal[0], orig_normal[1]
            wp.rcNormalPosition.right, wp.rcNormalPosition.bottom = orig_normal[2], orig_normal[3]
            user32.SetWindowPlacement(hwnd, ctypes.byref(wp))
            if was_iconic:
                user32.ShowWindow(hwnd, 6)
        except Exception as e:
            print("恢复微信窗口状态失败：", e)

    print("VERIFY_PORTABLE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
