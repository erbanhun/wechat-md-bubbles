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
SETTINGS_FILE = ROOT / "config.json"   # 本地偏好（当前只有 render_theme；默认不提交）

# 渲染缓存版本：修改 bubble.html 样式 / 渲染逻辑时 +1，旧缓存自动失效
RENDER_VERSION = "v7"

# 气泡几何
TAIL_PX = 5            # 指向头像的小尾巴宽度（同时也是 wrap 侧边 padding）
BUBBLE_RADIUS = 6      # 原生气泡圆角
BUBBLE_SLACK_PX = 4    # 渲染气泡相对原生气泡允许宽出的像素，避免字体度量差导致末字换行
MAX_BODY_WIDTH = 600   # 气泡正文最大宽度（物理像素）
MIN_TABLE_WIDTH = 560
MIN_CODE_WIDTH = 430
MIN_BLOCK_WIDTH = 340

# 文档纸卡（长内容 Markdown 的第二种外观）
#   - 短行内消息仍由短行气泡处理，保持原生观感
#   - 长内容在气泡位置铺一张纸卡；卡片自然尺寸放不下（宽度或高度超限）就自动回退短行气泡样式
#   - 纸卡只覆盖原生气泡周围的安全留白；不截断文字，不覆盖头像/相邻消息
CARD_MODE = os.environ.get("WMD_CARD", "1") != "0"
CARD_MAX_WIDTH = 600        # 纸卡硬上限宽度（px，含卡片内边距）
CARD_MAX_HEIGHT = 560       # 纸卡硬上限高度（px）；超过即回退短行气泡
CARD_SHADOW_PAD = 8         # 渲染画布为阴影预留的透明边（px）
CARD_STYLE = os.environ.get("WMD_CARD_STYLE", "")  # 可选强制样式：card / bubble（调试用，空=自动）

# 轮询
POLL_INTERVAL_MS = 250
# 覆盖层窗口缓存上限（超出后淘汰最久未使用的隐藏窗口）
MAX_OVERLAY_WINDOWS = 48

# 调试 / 行为开关（都可用环境变量覆盖；正常使用不需要设置）
#   WMD_FORCE_ALL=1   不做 Markdown 检测，所有文本气泡都渲染（用于对照测试）
#   WMD_MAX_WIDTH=600 气泡最大宽度
#   WMD_THEME=paper|minimal|ink|night  临时覆盖渲染风格（默认读 config.json）
#   WMD_VK_MENU=0     关闭“按住 Alt 查看原文”
#   WMD_BROWSER=chrome|msedge  指定 Playwright 使用的系统浏览器
FORCE_ALL = os.environ.get("WMD_FORCE_ALL", "") == "1"
MAX_WIDTH_OVERRIDE = int(os.environ.get("WMD_MAX_WIDTH", "0") or 0)
ALT_PEEK = os.environ.get("WMD_VK_MENU", "1") != "0"
BROWSER_CHANNEL = os.environ.get("WMD_BROWSER", "")
WECHAT_CLASS = "WeChatMainWndForPC"
