# -*- coding: utf-8 -*-
"""启动链路与致命错误弹窗离线自测（不读取/不操作微信窗口，不影响正在运行的实例）。

覆盖：
1. run.bat 在 PATH 优先命中缺依赖 Python 时，仍选中带依赖的 Python 3.11 pythonw；
2. run.bat 的 :pick 探活段对缺依赖解释器返回空（不启动坏解释器）；
3. run.vbs 同理（wscript 真实执行隔离目录里的副本），CanRun 对坏解释器返回 False；
4. wechat_md.py GUI 模式缺页面/托盘导入失败/未捕获异常均弹 MessageBoxW，--no-tray 不弹窗。
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "shots" / "launch_check"
sys.path.insert(0, str(ROOT))

DUMMY_APP = (
    "import sys, pathlib\n"
    "pathlib.Path(__file__).with_name('result.txt').write_text(\n"
    "    sys.executable, encoding='utf-8')\n"
)


def _norm(p: str) -> str:
    return os.path.normcase(os.path.normpath(p))


def _wait_file(path: Path, timeout: float = 12.0) -> str:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if path.exists() and path.read_text(encoding="utf-8").strip():
            return path.read_text(encoding="utf-8").strip()
        time.sleep(0.2)
    raise AssertionError(f"超时未生成结果文件: {path}")


def _resolve_pythonw311() -> str:
    """定位 Python 3.11 的 pythonw.exe：优先当前解释器同目录，其次 py -3.11 启动器。"""
    if sys.version_info[:2] == (3, 11):
        cand = Path(sys.executable).with_name("pythonw.exe")
        if cand.exists():
            return str(cand)
    try:
        return subprocess.check_output(
            ["py", "-3.11", "-c", "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))"],
            text=True, timeout=20,
        ).strip()
    except Exception as e:  # noqa: BLE001
        raise SystemExit(f"未找到 Python 3.11（请用 Python 3.11 运行本脚本，或安装 py -3.11 启动器）：{e}") from e


def _bad_python() -> str:
    """找一个存在但没装本项目依赖的 Python 解释器用于负例探活；找不到返回空串（跳过负例）。"""
    py311w = _resolve_pythonw311()
    skip = {_norm(sys.executable), _norm(py311w), _norm(str(Path(py311w).with_name("python.exe")))}
    try:
        out = subprocess.check_output(["py", "-0p"], text=True, errors="replace", timeout=10)
    except Exception:
        return ""
    for line in out.splitlines():
        exe = next((p for p in line.split() if p.lower().endswith("python.exe")), "")
        if not exe or not Path(exe).exists() or _norm(exe) in skip:
            continue
        r = subprocess.run([exe, "-c", "import playwright, pystray, uiautomation"], capture_output=True, timeout=20)
        if r.returncode != 0:
            return exe
    return ""


def check_bat(pythonw311: str) -> None:
    d = WORK / "bat_ok"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    shutil.copy2(ROOT / "run.bat", d / "run.bat")
    (d / "wechat_md.py").write_text(DUMMY_APP, encoding="utf-8")
    cp = subprocess.run(["cmd.exe", "/c", "run.bat"], cwd=d, capture_output=True, timeout=30)
    assert cp.returncode == 0, cp.stderr.decode("gbk", "replace")
    got = _wait_file(d / "result.txt")
    assert _norm(got) == _norm(pythonw311), f"run.bat 选错解释器: {got} != {pythonw311}"

    # 直接抽出 run.bat 里的 :pick 代码段测正/负例，不改真实文件
    lines = (ROOT / "run.bat").read_text(encoding="utf-8").splitlines()
    body = "\n".join(l for l in lines[lines.index(":pick") + 1 :] if l.strip().lower() != "exit /b 0")
    probe_bat = d / "probe_only.bat"
    probe_bat.write_text(
        '@echo off\nset "PYW="\n' + body + '\nif defined PYW (echo PICKED:%PYW%) else (echo EMPTY_OK)\n',
        encoding="ascii",
    )
    ok_out = subprocess.run(
        ["cmd.exe", "/c", str(probe_bat), "py.exe -3.11"],
        capture_output=True, timeout=30, stdin=subprocess.DEVNULL,
    ).stdout.decode("gbk", "replace")
    assert "PICKED:" in ok_out and _norm(pythonw311) in _norm(ok_out), ok_out

    bad_py = _bad_python()
    if bad_py:
        bad_out = subprocess.run(
            ["cmd.exe", "/c", str(probe_bat), bad_py],
            capture_output=True, timeout=30, stdin=subprocess.DEVNULL,
        ).stdout.decode("gbk", "replace")
        assert "EMPTY_OK" in bad_out, f":pick 对缺依赖解释器不应返回路径: {bad_out}"
    print(f"ok run.bat：正例选中 3.11 ({Path(got).name})，负例对缺依赖解释器返回空")


def check_vbs(pythonw311: str) -> None:
    d = WORK / "vbs_ok"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    shutil.copy2(ROOT / "run.vbs", d / "run.vbs")
    (d / "wechat_md.py").write_text(DUMMY_APP, encoding="utf-8")
    wscript = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "wscript.exe"
    subprocess.run([str(wscript), str(d / "run.vbs")], check=True, timeout=20)
    got = _wait_file(d / "result.txt")
    assert _norm(got) == _norm(pythonw311), f"run.vbs 选错解释器: {got} != {pythonw311}"

    vbs_text = (ROOT / "run.vbs").read_text(encoding="ascii")
    func_block = vbs_text[vbs_text.index("probeCode = ") : vbs_text.index("Dim launched")]
    probe_vbs = d / "canrun_probe.vbs"
    bad_py = _bad_python()
    probe_vbs.write_text(
        'Dim sh\nSet sh = CreateObject("WScript.Shell")\n'
        + func_block
        + 'WScript.Echo "py311=" & CanRun("py.exe -3.11")' + "\n"
        + 'WScript.Echo "py399=" & CanRun("py.exe -3.99")' + "\n"
        + f'WScript.Echo "badpy=" & CanRun("{bad_py}")' + "\n",
        encoding="ascii",
    )
    cp = subprocess.run(["cscript.exe", "//nologo", str(probe_vbs)], capture_output=True, timeout=60)
    out = cp.stdout.decode("gbk", "replace")
    assert "py311=True" in out and "py399=False" in out, out
    if bad_py:
        assert "badpy=False" in out, out
    print("ok run.vbs：正例选中 Python 3.11 pythonw；CanRun 对 3.11=True、不存在版本=False、缺依赖解释器=False")


def check_fatal_dialogs() -> None:
    import app.main as main_mod
    import wechat_md

    orig_hook = sys.excepthook
    orig_page = wechat_md.config.PAGE_FILE
    orig_log_dir = wechat_md.config.LOG_DIR
    wechat_md.config.LOG_DIR = WORK / "logs"  # 测试日志不污染真实 app.log
    orig_poller = main_mod.Poller
    orig_acquire = wechat_md._acquire_single_instance
    user32 = ctypes.windll.user32
    orig_msgbox = user32.MessageBoxW

    boxes: list[tuple[str, str]] = []

    class FakePoller:
        def __init__(self, stop):
            self.stop = stop

    wechat_md._acquire_single_instance = lambda: 123  # 绕过真实互斥体，不影响在跑的实例
    user32.MessageBoxW = lambda hwnd, text, title, flags: boxes.append((title, text)) or 1  # type: ignore[assignment]

    try:
        # 1. --no-tray 缺页面：返回 1，不弹窗
        boxes.clear()
        main_mod.Poller = FakePoller
        wechat_md.config.PAGE_FILE = ROOT / "shots" / "__missing_for_launch_check__" / "bubble.html"
        assert wechat_md.main(["--no-tray"]) == 1 and boxes == [], boxes

        # 2. GUI 缺页面：返回 1，弹一次窗且带日志路径
        boxes.clear()
        assert wechat_md.main([]) == 1
        assert len(boxes) == 1 and "缺少渲染页面" in boxes[0][1] and "app.log" in boxes[0][1], boxes

        # 3. GUI 托盘导入失败（sys.modules 置 None 触发 ImportError）：返回 1，弹一次窗
        import app.tray  # noqa: F401

        orig_tray_entry = sys.modules.get("app.tray")
        sys.modules["app.tray"] = None  # type: ignore[assignment]
        boxes.clear()
        wechat_md.config.PAGE_FILE = orig_page
        try:
            assert wechat_md.main([]) == 1
        finally:
            if orig_tray_entry is not None:
                sys.modules["app.tray"] = orig_tray_entry
        assert len(boxes) == 1 and "无法加载系统托盘" in boxes[0][1], boxes

        # 4. GUI 未捕获异常：注入 poller.start() 抛错，按解释器规则触发 sys.excepthook
        class BoomPoller:
            def __init__(self, stop):
                pass

            def start(self):
                raise RuntimeError("injected-boom")

        boxes.clear()
        main_mod.Poller = BoomPoller
        wechat_md.config.PAGE_FILE = orig_page
        try:
            wechat_md.main([])
        except RuntimeError:
            sys.excepthook(*sys.exc_info())
        assert len(boxes) == 1 and "injected-boom" in boxes[0][1] and "异常退出" in boxes[0][0], boxes
    finally:
        wechat_md.config.PAGE_FILE = orig_page
        wechat_md.config.LOG_DIR = orig_log_dir
        main_mod.Poller = orig_poller
        wechat_md._acquire_single_instance = orig_acquire
        user32.MessageBoxW = orig_msgbox  # type: ignore[assignment]
        sys.excepthook = orig_hook

    print("ok 致命错误弹窗：--no-tray 不弹，GUI 缺页面/缺托盘/未捕获异常均弹 1 次且含日志路径")


def check_dpi_subprocess() -> None:
    # 必须在干净子进程里测：主测试进程已 import uiautomation，进程级 DPI 感知只能设一次
    code = r"""
import ctypes
import wechat_md
mode = wechat_md._set_dpi_awareness()
u = ctypes.windll.user32
u.GetThreadDpiAwarenessContext.restype = ctypes.c_void_p
u.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
v2_ctx = u.GetThreadDpiAwarenessContext()
u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-3))
v1_ctx = u.GetThreadDpiAwarenessContext()
u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
import uiautomation
post_ctx = u.GetThreadDpiAwarenessContext()
awareness = u.GetAwarenessFromDpiAwarenessContext(post_ctx)
assert mode == "per_monitor_v2", mode
assert awareness == 2 and post_ctx == v2_ctx and v2_ctx != v1_ctx, (mode, awareness, v2_ctx, v1_ctx, post_ctx)
print("DPI_SUBPROCESS_OK")
"""
    cp = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=30)
    assert cp.returncode == 0 and "DPI_SUBPROCESS_OK" in cp.stdout, cp.stdout + cp.stderr
    print("ok DPI 感知：子进程入口设为 Per Monitor V2，后续 import uiautomation 不会降级为 V1")


def main() -> int:
    py311 = _resolve_pythonw311()
    WORK.mkdir(parents=True, exist_ok=True)
    check_bat(py311)
    check_vbs(py311)
    check_fatal_dialogs()
    check_dpi_subprocess()
    print("LAUNCH_CHECK_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
