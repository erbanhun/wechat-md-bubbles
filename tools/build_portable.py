# -*- coding: utf-8 -*-
"""构建绿色免安装 zip（便携 Python 3.11 + 精确依赖闭包 + 项目文件）。

用依赖发行版的 RECORD 文件清单拷贝，避免把系统 Python 里 1GB 无关第三方库打进去。
打包前在隔离模式（python -I，忽略外部 PYTHONPATH 与用户 site-packages）里实测导入、
Playwright 驱动与无头浏览器渲染，确认包自包含后再压 zip。
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as md
import json
import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import time
import zipfile
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parent.parent
PKG_DIR_NAME = "wechat-md-bubbles"

LIB_EXCLUDE_DIRS = {
    "site-packages", "__pycache__", "test", "idlelib", "turtledemo",
    "ensurepip", "venv", "pydoc_data", "distutils",
}

README_TXT = """微信 Markdown 气泡渲染器（绿色免安装版）
================================================

一、运行要求
1. Windows 10 / 11（64 位），微信桌面版 3.9.x（已登录、主窗口可正常显示）。
   微信 4.x 新架构不支持。
2. 本机装有 Chrome 或 Edge 浏览器（Windows 11 自带 Edge，无需另外安装）。
3. 不需要安装 Python：本目录已内置 Python 3.11 及全部依赖。

二、启动与退出
- 双击 run.vbs（推荐，无黑框静默启动）或 run.bat。
- 启动后看屏幕右下角系统托盘：出现绿色圆角 M 图标即正在运行。
- 右键托盘图标可：
  · 渲染风格：纸感（默认）/ 极简 / 墨白 / 夜间 四套切换（作用于纸卡）
  · 暂停渲染 / 继续渲染、刷新（重新检测）、退出
- 想临时看消息原文：按住键盘 Alt 键不放，松开自动恢复渲染。
- 只改显示不改微信、不发送消息、链接不点击（覆盖层鼠标穿透）。

三、目录说明
- 首次切换渲染风格后会在本目录生成 config.json（只记录所选风格）。
- logs/app.log：运行日志（排查问题时看这个文件，或双击 diagnose.bat 做只读诊断）。
- cache/：渲染图片缓存（可直接删除，会自动重建）。
- assets/：Markdown 渲染页面与离线字体/脚本，请勿删除。
"""


def resolve_dists() -> dict[str, md.Distribution]:
    names: list[str] = []
    for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            names.append(Requirement(line).name)

    seen: dict[str, md.Distribution] = {}

    def visit(pkg_name: str) -> None:
        key = pkg_name.lower().replace("_", "-").replace(".", "-")
        if key in seen:
            return
        dist = md.distribution(pkg_name)
        seen[key] = dist
        for raw in dist.requires or []:
            try:
                req = Requirement(raw)
                if req.marker and not req.marker.evaluate({"extra": ""}):
                    continue
            except Exception:
                continue
            visit(req.name)

    for n in names:
        visit(n)
    return seen


def copy_tree_filtered(src: Path, dst: Path, exclude_names: set[str] | None = None) -> None:
    exclude_names = exclude_names or set()

    def ignore(_dir: str, entries: list[str]) -> list[str]:
        out = []
        for e in entries:
            if e in exclude_names or e == "__pycache__" or e.endswith((".pyc", ".pyo")):
                out.append(e)
        return out

    shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=True)


def build(python_dir: Path, out_dir: Path) -> dict:
    # 不删除任何旧目录：每次在系统 Temp 下新建唯一目录（同时避开工作区低完整性 ACL 标签）
    staging_parent = Path(tempfile.mkdtemp(prefix="wmd_portable_build_"))
    staging = staging_parent / PKG_DIR_NAME
    staging.mkdir(parents=True)

    purelib = Path(sysconfig.get_path("purelib")).resolve()

    # 1. Python 核心运行时（根目录二进制 + DLLs + 精简 Lib）
    for pattern in ("python.exe", "pythonw.exe", "python3*.dll", "vcruntime*.dll", "LICENSE.txt"):
        for f in python_dir.glob(pattern):
            shutil.copy2(f, staging / f.name)
    copy_tree_filtered(python_dir / "DLLs", staging / "DLLs")
    copy_tree_filtered(python_dir / "Lib", staging / "Lib", LIB_EXCLUDE_DIRS)
    assert not list(staging.glob("python*._pth")), "发现 ._pth 隔离文件，会导致找不到 site-packages"

    # 2. 精确依赖闭包（按各发行版 RECORD 文件拷贝）
    dists = resolve_dists()
    site_dst = staging / "Lib" / "site-packages"
    copied, skipped_outside = 0, 0
    dist_summary = []
    for key, dist in sorted(dists.items()):
        count = 0
        for rel in dist.files or []:
            src = Path(dist.locate_file(rel))
            if not src.is_file():
                continue
            try:
                rel_in_site = src.resolve().relative_to(purelib)
            except ValueError:
                skipped_outside += 1
                continue
            if "__pycache__" in rel_in_site.parts or src.suffix.lower() in (".pyc", ".pyo"):
                continue
            dst = site_dst / rel_in_site
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            copied += 1
            count += 1
        dist_summary.append({"name": dist.metadata["Name"], "version": dist.version, "files": count})

    # 3. 项目文件
    copy_tree_filtered(ROOT / "app", staging / "app")
    copy_tree_filtered(ROOT / "assets", staging / "assets")
    for name in ("wechat_md.py", "run.vbs", "run.bat", "diagnose.bat", "requirements.txt", "README.md"):
        shutil.copy2(ROOT / name, staging / name)
    (staging / "使用说明.txt").write_text(README_TXT, encoding="utf-8-sig")

    # 4. 打包前隔离模式自包含测试（-I 忽略 PYTHONPATH 与用户级 site-packages）
    isolated_test = r"""
import sys
from pathlib import Path
expected = Path(sys.argv[1]).resolve()
assert Path(sys.prefix).resolve() == expected, (sys.prefix, str(expected))
import playwright, pystray, uiautomation, markdown_it, PIL, numpy, comtypes, greenlet, pyee, mdurl
from playwright.sync_api import sync_playwright
from app.main import Poller
page_file = expected / "assets" / "bubble.html"
with sync_playwright() as p:
    b = None
    for ch in ("chrome", "msedge"):
        try:
            b = p.chromium.launch(channel=ch, headless=True, args=["--disable-gpu", "--no-first-run"])
            print("ISOLATED_BROWSER_CHANNEL=" + ch)
            break
        except Exception:
            pass
    assert b is not None, "chrome/msedge launch failed"
    pg = b.new_page()
    pg.goto(page_file.as_uri())
    dims = pg.evaluate("(o) => window.renderMarkdown(o)", {
        "text": "## 便携自测\n\n**加粗** 与 `code`", "side": "right",
        "theme": "light", "maxWidth": 560, "palette": {}, "style": "paper"
    })
    assert dims and dims.get("width", 0) > 100, dims
    b.close()
print("PORTABLE_ISOLATED_SMOKE_OK")
"""
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")}
    cp = subprocess.run(
        [str(staging / "python.exe"), "-I", "-c", isolated_test, str(staging)],
        cwd=staging, env=env, capture_output=True, text=True, timeout=90,
    )
    if cp.returncode != 0:
        raise RuntimeError(f"隔离模式自包含测试失败：\n{cp.stdout}\n{cp.stderr}")
    print(cp.stdout.strip())

    # 5. 压 zip（统一放在 wechat-md-bubbles/ 根目录下，解压不散落）
    zip_path = out_dir / "wechat-md-bubbles-portable-win64.zip"
    files = sorted(p for p in staging.rglob("*") if p.is_file())
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in files:
            zf.write(p, arcname=f"{PKG_DIR_NAME}/{p.relative_to(staging).as_posix()}")

    sha = hashlib.sha256()
    with zip_path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            sha.update(chunk)

    raw_size = sum(p.stat().st_size for p in files)
    manifest = {
        "zip": str(zip_path),
        "zip_bytes": zip_path.stat().st_size,
        "zip_mb": round(zip_path.stat().st_size / 1024 / 1024, 1),
        "uncompressed_mb": round(raw_size / 1024 / 1024, 1),
        "files": len(files),
        "sha256": sha.hexdigest(),
        "python_dir": str(python_dir),
        "dists": dist_summary,
        "copied_site_files": copied,
        "skipped_outside_site_files": skipped_outside,
        "staging_dir": str(staging),
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (out_dir / "portable-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"ZIP OK: {zip_path} ({manifest['zip_mb']} MB, {len(files)} files, uncompressed {manifest['uncompressed_mb']} MB)")
    print(f"SHA256: {manifest['sha256']}")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="构建绿色免安装 zip")
    parser.add_argument("--python-dir", default=sys.base_prefix, help="Python 3.11 安装根目录（默认当前解释器 sys.base_prefix）")
    parser.add_argument("--out-dir", default=str(ROOT / "dist"), help="输出目录（默认 dist/）")
    args = parser.parse_args()
    py_dir = Path(args.python_dir).resolve()
    if py_dir.name.lower() != "python311" and not (py_dir / "python311.dll").exists():
        print(f"警告：{py_dir} 下未找到 python311.dll，请用 Python 3.11 运行本脚本或指定 --python-dir", file=sys.stderr)
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    build(py_dir, out_dir)
    print("BUILD_PORTABLE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
