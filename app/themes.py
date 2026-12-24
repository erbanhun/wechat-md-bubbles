# -*- coding: utf-8 -*-
"""渲染风格（卡片主题）目录与本地配置读写。

渲染风格只改变「纸卡模式」的外观；短行内消息仍保留原生气泡。
优先级：环境变量 WMD_THEME（合法时）> config.json 的 render_theme > 默认 paper。
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import Optional

from . import config

log = logging.getLogger("wmd.themes")

DEFAULT_THEME_ID = "paper"
ENV_THEME = "WMD_THEME"
CONFIG_KEY = "render_theme"


@dataclass(frozen=True)
class ThemeOption:
    id: str
    label: str
    note: str
    code_theme: str  # 卡片内代码块使用的语法高亮基调：dark / light


THEMES: tuple[ThemeOption, ...] = (
    ThemeOption(
        "paper",
        "纸感（默认）",
        "浅绿右纸卡 + 白纸左卡；随聊天深浅自动切换明暗，保留书脊色与柔和投影。",
        "dark",
    ),
    ThemeOption(
        "minimal",
        "极简",
        "去掉书脊色与投影，只留轻描边、近白弱底和无衬线字；代码块改为浅底深字。",
        "light",
    ),
    ThemeOption(
        "ink",
        "墨白",
        "白底细黑线、方正小圆角与宋体报刊感；标题带双线书眉，代码块改为浅米底。",
        "light",
    ),
    ThemeOption(
        "night",
        "夜间",
        "只把卡片换成深色：深墨底、浅色文字、亮绿书脊与链接；微信号界面保持原样。",
        "dark",
    ),
)

_BY_ID = {item.id: item for item in THEMES}


def theme_ids() -> tuple[str, ...]:
    return tuple(item.id for item in THEMES)


def is_valid_theme(theme_id: object) -> bool:
    return isinstance(theme_id, str) and theme_id in _BY_ID


def normalize_theme(theme_id: Optional[str]) -> str:
    """把任意输入收敛成合法主题 id；未知值回退默认（不抛异常）。"""
    if isinstance(theme_id, str):
        key = theme_id.strip().lower()
        if key in _BY_ID:
            return key
    return DEFAULT_THEME_ID


def theme_option(theme_id: Optional[str]) -> ThemeOption:
    return _BY_ID[normalize_theme(theme_id)]


def theme_label(theme_id: Optional[str]) -> str:
    return theme_option(theme_id).label


def _as_theme_id(raw: object) -> Optional[str]:
    """严格解析配置/环境变量值：只接受已知 id（允许大小写/空白）。"""
    if not isinstance(raw, str):
        return None
    key = raw.strip().lower()
    return key if key in _BY_ID else None


def _read_json_file(path) -> Optional[dict]:
    """读取 JSON 对象；文件不存在返回 {}；损坏/非对象返回 None（并记日志）。"""
    try:
        if not path.exists():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # 损坏的配置不能让应用起不来
        log.warning("读取配置 %s 失败（%s），忽略该文件", path, exc)
        return None
    if not isinstance(data, dict):
        log.warning("配置 %s 不是 JSON 对象，忽略该文件", path)
        return None
    return data


def load_theme(path=None) -> str:
    """解析当前应使用的主题：环境变量 > 本地配置 > 默认 paper。"""
    env_raw = os.environ.get(ENV_THEME, "")
    if env_raw.strip():
        env_theme = _as_theme_id(env_raw)
        if env_theme is not None:
            return env_theme
        log.warning(
            "忽略无效的环境变量 %s=%r（可选：%s）",
            ENV_THEME, env_raw, ", ".join(theme_ids()),
        )

    target = path if path is not None else config.SETTINGS_FILE
    data = _read_json_file(target)
    if not data or CONFIG_KEY not in data:
        return DEFAULT_THEME_ID
    raw = data.get(CONFIG_KEY)
    parsed = _as_theme_id(raw)
    if parsed is None:
        log.warning(
            "配置 %s 中的 %s=%r 无效（可选：%s），回退默认 %s",
            target, CONFIG_KEY, raw, ", ".join(theme_ids()), DEFAULT_THEME_ID,
        )
        return DEFAULT_THEME_ID
    return parsed


def save_theme(theme_id: str, path=None) -> bool:
    """原子写入本地配置；保留其它键。失败只记 warning 并返回 False。"""
    if not is_valid_theme(theme_id):
        log.warning("拒绝保存未知的渲染风格：%r（可选：%s）", theme_id, ", ".join(theme_ids()))
        return False
    target = path if path is not None else config.SETTINGS_FILE
    data = _read_json_file(target)
    if data is None:
        # 原文件损坏：不静默吞掉，覆盖前留下明确告警
        log.warning("现有配置 %s 无法解析，将用新的主题设置覆盖", target)
        data = {}
    data[CONFIG_KEY] = theme_id
    tmp = target.with_name(target.name + ".tmp")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, target)
        return True
    except Exception as exc:
        log.warning("保存渲染风格到 %s 失败（%s）；本次切换仍在内存中生效", target, exc)
        try:
            tmp.unlink(missing_ok=True)
        except Exception:
            pass
        return False
