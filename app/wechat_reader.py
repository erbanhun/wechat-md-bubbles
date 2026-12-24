# -*- coding: utf-8 -*-
"""通过 Windows UI Automation 读取微信 3.9.x 当前聊天窗口里的文本气泡。

只读，不注入、不修改微信。识别的结构（WeChatMainWndForPC）：
    消息列表 ListControl "消息"
      └─ ListItemControl（一条消息，Name = 完整纯文本）
           ├─ ButtonControl 头像（可选，连续消息可能没有）
           ├─ PaneControl 容器 → PaneControl 包裹层 → PaneControl 气泡（叶子，无子节点）
           └─ PaneControl 占位（撑满行剩余宽度）

气泡矩形 = 叶子 PaneControl 的屏幕矩形；头像位置/气泡相对行中心的位置决定左右。
"""
from __future__ import annotations

import ctypes
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from .config import WECHAT_CLASS
from .markdown_detect import is_non_text_placeholder

log = logging.getLogger("wmd.reader")

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.IsWindow.argtypes = [ctypes.c_void_p]
_user32.IsWindow.restype = ctypes.c_int
_user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
_user32.IsWindowVisible.restype = ctypes.c_int
_user32.IsIconic.argtypes = [ctypes.c_void_p]
_user32.IsIconic.restype = ctypes.c_int
_user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
_user32.GetWindowThreadProcessId.restype = ctypes.c_uint32

Rect = tuple[int, int, int, int]

# 时间戳 / 系统提示等非消息文本（快速预筛，避免为它们做深层 GetChildren）
_TIME_RE = re.compile(r"^(?:\d{1,2}:\d{2}|昨天\s*\d{1,2}:\d{2}|(?:星期|周)[一二三四五六日天]\s*\d{1,2}:\d{2}|\d{4}年\d{1,2}月\d{1,2}日(?:\s*\d{1,2}:\d{2})?|\d{1,2}月\d{1,2}日(?:\s*\d{1,2}:\d{2})?|\d{4}[/-]\d{1,2}[/-]\d{1,2}(?:\s*\d{1,2}:\d{2})?)$")
_SYSTEM_SUBSTR = ("以下是新消息", "以上是历史消息", "撤回了一条消息", "拍了拍", "以下为新消息", "已添加", "消息已发出", "对方已拒收")


@dataclass
class Bubble:
    identity: str            # 消息项 RuntimeId（稳定标识，用于覆盖层 sid）
    chat: str
    side: str                # 'left' | 'right'
    text: str
    bubble_rect: Rect
    item_rect: Rect
    avatar_rect: Optional[Rect] = None
    index: int = 0

    @property
    def bubble_width(self) -> int:
        return self.bubble_rect[2] - self.bubble_rect[0]

    @property
    def bubble_height(self) -> int:
        return self.bubble_rect[3] - self.bubble_rect[1]


@dataclass
class Snapshot:
    hwnd: int
    pid: int
    chat: str
    viewport: Rect
    window_rect: Rect
    bubbles: list[Bubble] = field(default_factory=list)
    total_items: int = 0
    row_rects: list[Rect] = field(default_factory=list)   # 所有可见性有效的顶层消息行矩形（含时间/系统行），用于找相邻行边界


def _rect(obj: Any) -> Rect:
    r = obj.BoundingRectangle
    return (int(r.left), int(r.top), int(r.right), int(r.bottom))


def _rect_size(r: Rect) -> tuple[int, int]:
    return (r[2] - r[0], r[3] - r[1])


def looks_like_system_text(text: str) -> bool:
    t = text.strip()
    if not t:
        return True
    if _TIME_RE.match(t):
        return True
    if len(t) <= 30 and any(s in t for s in _SYSTEM_SUBSTR):
        return True
    return False


class WeChatReader:
    def __init__(self) -> None:
        import uiautomation as auto  # 延迟导入：--help 等路径不加载 COM

        self.auto = auto
        try:
            auto.SetGlobalSearchTimeout(0.4)
        except Exception:
            pass
        self.hwnd: int = 0
        self.pid: int = 0
        self._main: Any = None
        self._msglist: Any = None
        self._edit: Any = None
        self._chat_title: str = ""
        self._warned_not_found = 0

    # ------------------------------------------------------------------ locate
    def locate(self, force: bool = False) -> bool:
        """定位微信主窗口、消息列表、输入框；缓存失效时自动重新查找。"""
        if not force and self._is_cache_valid():
            return True
        self._main = None
        self._msglist = None
        self._edit = None
        try:
            main = self.auto.WindowControl(searchDepth=1, ClassName=WECHAT_CLASS)
            hwnd = int(main.NativeWindowHandle)
        except Exception:
            hwnd = 0
        if not hwnd:
            if self._warned_not_found < 3:
                log.warning("未找到微信主窗口（WeChatMainWndForPC）——请确认微信 3.9.x 已登录且主窗口已打开")
                self._warned_not_found += 1
            return False
        self._main = main
        self.hwnd = hwnd
        pid = ctypes.c_uint32(0)
        _user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
        self.pid = int(pid.value)

        msglist, edit = self._find_controls(main)
        if msglist is None:
            log.warning("未在微信窗口中找到消息列表（ListControl '消息'）")
            self._main = None
            return False
        self._msglist = msglist
        self._edit = edit
        try:
            self._chat_title = edit.Name if edit is not None else ""
        except Exception:
            self._chat_title = ""
        log.info("已定位微信窗口 hwnd=%s pid=%s 列表=%s 标题=%r", hwnd, self.pid, _rect_size(_rect(msglist)), self._chat_title)
        return True

    def _is_cache_valid(self) -> bool:
        if not self.hwnd or self._main is None or self._msglist is None:
            return False
        try:
            if not _user32.IsWindow(ctypes.c_void_p(self.hwnd)):
                return False
            _ = self._msglist.BoundingRectangle
            if self._edit is not None:
                _ = self._edit.Name
            return True
        except Exception:
            return False

    def _find_controls(self, main: Any) -> tuple[Any, Any]:
        """BFS 查找消息列表与输入框（所有 EditControl 中宽度最大者）。"""
        from collections import deque

        queue: deque[tuple[Any, int]] = deque()
        queue.append((main, 0))
        visited = 0
        msglist = None
        edits: list[Any] = []
        while queue and visited < 500:
            node, depth = queue.popleft()
            visited += 1
            if depth >= 16:
                continue
            try:
                children = node.GetChildren()
            except Exception:
                continue
            for ch in children:
                try:
                    ct = ch.ControlTypeName
                    name = ch.Name or ""
                except Exception:
                    continue
                if ct == "ListControl" and name == "消息":
                    msglist = ch
                elif ct == "EditControl":
                    edits.append(ch)
                if ct in ("PaneControl", "ToolBarControl", "ListControl", "GroupControl"):
                    queue.append((ch, depth + 1))
        edit = None
        if edits:
            # 聊天输入框最宽；搜索框只有 190px 左右
            def _w(e: Any) -> int:
                try:
                    return _rect_size(_rect(e))[0]
                except Exception:
                    return 0
            edits.sort(key=_w, reverse=True)
            if _w(edits[0]) >= 300:
                edit = edits[0]
            else:
                # 窗口极窄时退而求其次
                edit = edits[0]
        return msglist, edit

    # ------------------------------------------------------------------ snapshot
    def get_window_rect(self) -> Optional[Rect]:
        if not self._main:
            return None
        try:
            return _rect(self._main)
        except Exception:
            return None

    def read(self) -> Optional[Snapshot]:
        """读取当前聊天窗口的可见文本气泡。返回 None 表示窗口/控件暂不可用。"""
        if not self.locate():
            return None
        try:
            vp = _rect(self._msglist)
            win = _rect(self._main)
            chat = self._edit.Name if self._edit is not None else self._chat_title
            items = self._msglist.GetChildren()
        except Exception as e:  # noqa: BLE001
            log.debug("读取消息列表失败，重新定位: %s", e)
            if self.locate(force=True):
                try:
                    vp = _rect(self._msglist)
                    win = _rect(self._main)
                    chat = self._edit.Name if self._edit is not None else ""
                    items = self._msglist.GetChildren()
                except Exception as e2:  # noqa: BLE001
                    log.warning("重新定位后仍读取失败: %s", e2)
                    return None
            else:
                return None

        snap = Snapshot(hwnd=self.hwnd, pid=self.pid, chat=chat or "当前聊天", viewport=vp, window_rect=win)
        snap.total_items = len(items)
        for idx, item in enumerate(items):
            try:
                ir = _rect(item)
                iw, ih = _rect_size(ir)
                if iw < 20 or ih < 16:
                    continue
                snap.row_rects.append(ir)
                # 只处理完全落在消息视口内的消息（部分可见的等滚进来再处理）
                if ir[1] < vp[1] or ir[3] > vp[3]:
                    continue
                if ir[3] <= vp[1] or ir[1] >= vp[3]:
                    continue
                name = item.Name or ""
            except Exception:
                continue
            if not name or is_non_text_placeholder(name) or looks_like_system_text(name):
                continue
            try:
                bubble = self._parse_item(item, ir, vp, chat or "当前聊天", idx)
            except Exception as e:  # noqa: BLE001
                log.debug("解析消息项 #%s 失败: %s", idx, e)
                bubble = None
            if bubble is not None:
                snap.bubbles.append(bubble)
        return snap

    # ------------------------------------------------------------------ parse
    def _parse_item(self, item: Any, ir: Rect, vp: Rect, chat: str, idx: int) -> Optional[Bubble]:
        item_l, item_t, item_r, item_b = ir
        item_w = item_r - item_l
        avatar = None
        avatar_rect: Optional[Rect] = None
        panes: list[tuple[Any, Rect]] = []
        # 有些消息项（实测：较长的多行消息）在行与内容之间多包了一层“整行 Pane”，
        # 尺寸与 item 完全一致。先剥掉这层外壳，再去识别头像/占位/气泡。
        row_node: Any = item
        try:
            kids = item.GetChildren()
            for _ in range(3):
                if len(kids) == 1 and kids[0].ControlTypeName == "PaneControl":
                    wr = _rect(kids[0])
                    if (abs(wr[0] - item_l) <= 3 and abs(wr[1] - item_t) <= 3
                            and abs(wr[2] - item_r) <= 3 and abs(wr[3] - item_b) <= 3):
                        row_node = kids[0]
                        kids = row_node.GetChildren()
                        continue
                break
        except Exception:
            return None
        for k in kids:
            try:
                ct = k.ControlTypeName
                if ct == "ButtonControl":
                    kr = _rect(k)
                    kw, kh = _rect_size(kr)
                    if kw >= 16 and kh >= 16 and kw <= 120 and kh <= 120:
                        if avatar is None or kw * kh > _rect_size(avatar_rect or (0, 0, 0, 0))[0] * _rect_size(avatar_rect or (0, 0, 0, 0))[1]:
                            avatar = k
                            avatar_rect = kr
                elif ct == "PaneControl":
                    pr = _rect(k)
                    pw, ph = _rect_size(pr)
                    if pw >= 4 and ph >= 4:
                        panes.append((k, pr))
            except Exception:
                continue
        if not panes:
            return None

        container: Any = None
        cr: Optional[Rect] = None
        side: Optional[str] = None

        if avatar_rect is not None:
            ar = avatar_rect
            acx = (ar[0] + ar[2]) / 2
            side = "left" if acx < (item_l + item_r) / 2 else "right"
            cands: list[tuple[int, Any, Rect]] = []
            for p, pr in panes:
                if side == "left":
                    gap = pr[0] - ar[2]
                else:
                    gap = ar[0] - pr[2]
                if -2 <= gap <= 40:
                    cands.append((max(gap, 0), p, pr))
            if not cands:
                return None
            cands.sort(key=lambda x: x[0])
            container, cr = cands[0][1], cands[0][2]
        else:
            # 无头像（连续消息）：容器不贴行左右边缘；占位 Pane 会贴住某一侧边缘
            cands2: list[tuple[int, Any, Rect]] = []
            for p, pr in panes:
                pw = pr[2] - pr[0]
                if pw >= item_w * 0.88:
                    continue  # 占位/整行 Pane
                left_gap = pr[0] - item_l
                right_gap = item_r - pr[2]
                cands2.append((min(left_gap, right_gap), p, pr))
            if not cands2:
                return None
            cands2.sort(key=lambda x: x[0])
            container, cr = cands2[0][1], cands2[0][2]
            side = "left" if (cr[0] - item_l) < (item_r - cr[2]) else "right"

        # 沿单子节点 Pane 链下钻。
        #   短文本：container → wrapper(同 rect) → 气泡 Pane(无子节点)
        #   多行文本：… → 气泡 Pane → 内容 Pane(内缩一圈) → TextControl
        # 两种都要定位到真正的“气泡 Pane”，不能把内缩的内容 Pane 当气泡。
        chain: list[tuple[Any, Rect]] = [(container, cr)]
        leaf = container
        leaf_children: list[Any] = []
        for _ in range(10):
            try:
                ch = leaf.GetChildren()
            except Exception:
                return None
            if len(ch) == 1 and ch[0].ControlTypeName == "PaneControl":
                leaf = ch[0]
                try:
                    chain.append((leaf, _rect(leaf)))
                except Exception:
                    return None
                continue
            leaf_children = ch
            break

        final_rect = chain[-1][1]
        if not leaf_children:
            # 纯文本短气泡：叶 Pane 本身就是气泡
            br = final_rect
        elif all(c.ControlTypeName == "TextControl" for c in leaf_children) and len(chain) >= 2:
            # 含 TextControl 的气泡：叶 Pane 是内容区，其父 Pane 才是气泡
            parent_rect = chain[-2][1]
            full_row = parent_rect[1] <= item_t + 1 and parent_rect[3] >= item_b - 1
            br = final_rect if full_row else parent_rect
        else:
            # 非纯文本气泡：引用回复、合并转发、图片/文件卡片等，暂不覆盖
            return None

        bl, bt, brr, bb = br
        bw, bh = brr - bl, bb - bt
        if bw < 16 or bh < 16:
            return None
        # 气泡必须完整位于消息视口内
        if bl < vp[0] - 2 or brr > vp[2] + 2 or bt < vp[1] - 2 or bb > vp[3] + 2:
            return None
        if bt < item_t - 3 or bb > item_b + 3:
            return None

        # 用气泡中心相对行中心再确认一次左右
        side = "left" if (bl + brr) / 2 < (item_l + item_r) / 2 else "right"

        try:
            rid = item.GetRuntimeId()
            identity = ".".join(str(x) for x in rid) if rid else ""
        except Exception:
            identity = ""
        if not identity:
            identity = f"pos:{item_l}:{item_r}:{bw}:{bh}"

        text = item.Name or ""
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        return Bubble(
            identity=identity, chat=chat, side=side, text=text,
            bubble_rect=br, item_rect=ir, avatar_rect=avatar_rect, index=idx,
        )
