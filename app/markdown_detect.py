# -*- coding: utf-8 -*-
"""Markdown 检测与特征识别。

用 markdown-it-py 做真正的语法解析（而不是脆弱的正则猜），
检测结果与浏览器端 markdown-it 的渲染保持一致：
只有当一条消息包含 Markdown 语法时，才把它气泡替换成渲染后的 HTML。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .config import (
    BUBBLE_SLACK_PX,
    MAX_BODY_WIDTH,
    MIN_BLOCK_WIDTH,
    MIN_CODE_WIDTH,
    MIN_TABLE_WIDTH,
)

try:
    from markdown_it import MarkdownIt
except Exception:  # pragma: no cover - 容错分支
    MarkdownIt = None  # type: ignore

# 基础 token：不算“用了 Markdown”
_BASIC_TOKENS = {
    "paragraph_open", "paragraph_close", "inline",
    "text", "softbreak", "hardbreak",
}

# token 类型 -> 特性标签
_FEATURE_BY_TOKEN = {
    "strong_open": "strong",
    "em_open": "em",
    "s_open": "strike",
    "code_inline": "inline_code",
    "link_open": "link",
    "image": "image",
    "heading_open": "heading",
    "bullet_list_open": "list",
    "ordered_list_open": "list",
    "table_open": "table",
    "fence": "code_block",
    "code_block": "code_block",
    "blockquote_open": "blockquote",
    "hr": "hr",
    "html_block": "html",
    "html_inline": "html",
    "math_inline": "math",
    "math_block": "math",
}

_DISPLAY_MATH_RE = re.compile(r"(?<!\\)\$\$(.+?)(?<!\\)\$\$", re.S)
_INLINE_MATH_RE = re.compile(r"(?<![\\$])\$(?![\s$])([^$\n]+?)(?<![\s\\])\$(?![\$\d])")
_TEXISH_RE = re.compile(r"[A-Za-z\\^_{}=+\-*/<>()\[\]]")

# 文本型非普通文本气泡（图片、语音、文件等占位提示）不做覆盖
_NON_TEXT_NAMES = {
    "[图片]", "[语音]", "[视频]", "[文件]", "[表情]", "[动画表情]", "[位置]",
    "[名片]", "[链接]", "[小程序]", "[音乐]", "[聊天记录]", "[转账]", "[红包]",
    "[视频号]", "[直播]", "[拍一拍]", "[合并转发]", "[聊天记录]", "[引用]",
    "[回复]", "[窗口抖动]", "[语音通话]", "[视频通话]",
}


@dataclass
class DetectInfo:
    is_markdown: bool = False
    features: set[str] = field(default_factory=set)

    @property
    def complex_level(self) -> int:
        """0=纯行内/纯文本；1=标题/列表等块级；2=代码块；3=表格。"""
        if "table" in self.features:
            return 3
        if "code_block" in self.features:
            return 2
        if self.features & {"heading", "list", "blockquote", "hr", "math"}:
            return 1
        return 0


_md = None
if MarkdownIt is not None:
    try:
        _md = MarkdownIt("commonmark", {"breaks": True, "linkify": False, "html": False})
        # commonmark 预设默认不带 GFM 表格 / 删除线；两个规则在库里都存在
        _md.enable(["table", "strikethrough"])
    except Exception:  # pragma: no cover
        _md = None


def detect_markdown(text: str) -> DetectInfo:
    """解析整段文本，返回是否 Markdown 以及包含哪些语法特性。"""
    info = DetectInfo()
    if not text or not text.strip():
        return info
    if _md is not None:
        try:
            tokens = _md.parse(text)
        except Exception:
            tokens = []
        for tok in tokens:
            tp = tok.type
            if tp not in _BASIC_TOKENS:
                info.is_markdown = True
                feat = _FEATURE_BY_TOKEN.get(tp)
                if feat:
                    info.features.add(feat)
                elif tp.endswith("_open") or tp in ("fence", "code_block", "hr", "image"):
                    info.features.add(feat or tp.replace("_open", ""))
            children = tok.children or []
            for ch in children:
                ctp = ch.type
                if ctp in _BASIC_TOKENS:
                    continue
                info.is_markdown = True
                feat = _FEATURE_BY_TOKEN.get(ctp)
                if feat:
                    info.features.add(feat)
                elif ctp.endswith("_open") or ctp in ("image",):
                    info.features.add(feat or ctp.replace("_open", ""))
    else:  # pragma: no cover - markdown-it-py 缺失时的兜底
        regexes = [
            r"^\s{0,3}#{1,6}\s+\S", r"^\s*[-*+]\s+\S", r"^\s*\d+[.)]\s+\S",
            r"^\s*>", r"^\s*```", r"^\s*~~~", r"\*\*[^*\s][^*]*\*\*",
            r"`[^`\n]+`", r"~~[^~\n]+~~", r"\[[^\]]+\]\([^)]+\)",
            r"^\s*\|.*\|\s*$",
        ]
        if any(re.search(p, text, re.M) for p in regexes):
            info.is_markdown = True

    # 公式（markdown-it 默认不解析 $...$，交给页面里的 KaTeX auto-render）
    if _DISPLAY_MATH_RE.search(text):
        info.features.add("math")
        info.is_markdown = True
    for m in _INLINE_MATH_RE.finditer(text):
        body = m.group(1)
        if _TEXISH_RE.search(body):
            info.features.add("math")
            info.is_markdown = True
            break
    return info


def is_non_text_placeholder(name: str) -> bool:
    """图片/文件/语音等非文本消息的 Name 占位符（跳过，不覆盖）。"""
    return name.strip() in _NON_TEXT_NAMES


def should_use_card(info: DetectInfo, text: str) -> bool:
    """是否值得从原生短行气泡升级为“文档纸卡”。

    原则：只有复杂（代码块/表格/多块结构/公式块）或较长、原生小绿气泡放不下的
    Markdown 才用纸卡；短的行内样式消息继续走原生气泡，避免杀鸡用牛刀。
    """
    if not info.is_markdown:
        return False
    if info.complex_level >= 2:
        return True  # 代码块 / 表格
    if "math" in info.features and "$$" in text:
        return True  # 独立公式块
    block_feats = info.features & {"heading", "list", "blockquote", "hr"}
    if len(block_feats) >= 2:
        return True  # 例如标题 + 列表 + 引用
    stripped = text.strip()
    if len(stripped) >= 140 or stripped.count("\n") >= 5:
        return True  # 长文本
    return False


def choose_body_width(
    bubble_width_px: int,
    info: DetectInfo,
    max_width_px: int = MAX_BODY_WIDTH,
    avail_px: int | None = None,
) -> int:
    """根据原生气泡宽度、Markdown 复杂度与可用空间，决定渲染气泡的宽度（物理像素）。

    保证：new_width >= 原生气泡宽度（覆盖住原气泡），且不超过 max_width 与可用空间。
    """
    native = max(16, int(bubble_width_px))
    base = native + BUBBLE_SLACK_PX
    lvl = info.complex_level
    if lvl == 3:
        target = max(base, MIN_TABLE_WIDTH)
    elif lvl == 2:
        target = max(base, MIN_CODE_WIDTH)
    elif lvl == 1:
        target = max(base, MIN_BLOCK_WIDTH)
    else:
        target = base
    # 上限：配置上限、至少不小于原生宽度（否则露边）；有可用空间时再受它约束
    cap = max(60, int(max_width_px), native)
    if avail_px is not None:
        cap = min(cap, max(native, int(avail_px)))
    return int(max(native, min(target, cap)))


def pick_bubble_bg(side: str, sampled_rgb: tuple[int, int, int] | None, dark: bool) -> tuple[int, int, int]:
    """确定气泡底色：优先用屏幕采样值，缺省用微信默认配色。"""
    if sampled_rgb is not None:
        return sampled_rgb
    if dark:
        return (44, 44, 44) if side == "left" else (62, 125, 86)
    return (255, 255, 255) if side == "left" else (149, 236, 105)
