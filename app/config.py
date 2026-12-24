# -*- coding: utf-8 -*-
"""全局路径、常量与可选环境变量配置。"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
CACHE_DIR = ROOT / "cache"
LOG_DIR = ROOT / "logs"
SHOTS_DIR = ROOT / "shots"
PAGE_FILE = ASSETS_DIR / "bubble.html"

# 渲染缓存版本：修改 bubble.html 样式 / 渲染逻辑时 +1，旧缓存自动失效
RENDER_VERSION = "v5"

# 气泡几何
TAIL_PX = 5            # 指向头像的小尾巴宽度（同时也是 wrap 侧边 padding）
BUBBLE_RADIUS = 6      # 原生气泡圆角
BUBBLE_SLACK_PX = 4    # 渲染气泡相对原生气泡允许宽出的像素，避免字体度量差导致末字换行
MAX_BODY_WIDTH = 600   # 气泡正文最大宽度（物理像素）
MIN_TABLE_WIDTH = 560
MIN_CODE_WIDTH = 430
MIN_BLOCK_WIDTH = 340

# 轮询
POLL_INTERVAL_MS = 250
# 覆盖层窗口缓存上限（超出后淘汰最久未使用的隐藏窗口）
MAX_OVERLAY_WINDOWS = 48

# 调试 / 行为开关（都可用环境变量覆盖；正常使用不需要设置）
#   WMD_FORCE_ALL=1   不做 Markdown 检测，所有文本气泡都渲染（用于对照测试）
#   WMD_MAX_WIDTH=600 气泡最大宽度
#   WMD_VK_MENU=0     关闭“按住 Alt 查看原文”
#   WMD_BROWSER=chrome|msedge  指定 Playwright 使用的系统浏览器
FORCE_ALL = os.environ.get("WMD_FORCE_ALL", "") == "1"
MAX_WIDTH_OVERRIDE = int(os.environ.get("WMD_MAX_WIDTH", "0") or 0)
ALT_PEEK = os.environ.get("WMD_VK_MENU", "1") != "0"
BROWSER_CHANNEL = os.environ.get("WMD_BROWSER", "")
WECHAT_CLASS = "WeChatMainWndForPC"
