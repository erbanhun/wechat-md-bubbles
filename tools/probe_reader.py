# -*- coding: utf-8 -*-
"""调试：读取当前微信聊天窗口的气泡，打印结构。"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from app.wechat_reader import WeChatReader


def main() -> int:
    r = WeChatReader()
    for i in range(3):
        t0 = time.perf_counter()
        snap = r.read()
        dt = (time.perf_counter() - t0) * 1000
        if snap is None:
            print(f"[{i}] no snapshot ({dt:.0f}ms)")
            time.sleep(0.3)
            continue
        print(f"[{i}] {dt:.0f}ms chat={snap.chat!r} hwnd={snap.hwnd} pid={snap.pid} viewport={snap.viewport} items={snap.total_items} bubbles={len(snap.bubbles)}")
        if i == 0:
            for b in snap.bubbles:
                txt = b.text.replace("\n", "\\n")
                if len(txt) > 56:
                    txt = txt[:56] + "…"
                print(f"   id={b.identity!r:38} {b.side:5} bubble={b.bubble_rect} item={b.item_rect} | {txt}")
        time.sleep(0.25)
    return 0


if __name__ == "__main__":
    sys.exit(main())
