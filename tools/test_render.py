# -*- coding: utf-8 -*-
"""渲染样例：不经微信，直接把几段 Markdown 渲染成 PNG，检查视觉效果。"""
from __future__ import annotations

import queue
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config
from app.renderer import RenderRequest, RenderWorker, build_palette

SAMPLES = [
    ("plain_inline", "**加粗**、*斜体*、~~删除线~~、`inline code`、[链接](https://example.com)"),
    ("multiline", "这是一段普通文字，后面跟着较长的说明用来测试自动换行效果，再补充一点点让它超过一行。\n\n第二段包含 **重点** 和 `code`。"),
    ("list", "## 今日待办\n\n1. **第一项**：写周报\n2. 第二项：`code review`\n   - 子项 A\n   - 子项 B\n\n> 引用：这是一段引用文字，用来测试左侧竖线。"),
    ("code", "```python\ndef fib(n: int):\n    a, b = 0, 1\n    for _ in range(n):\n        a, b = b, a + b\n    return a\n```\n\n调用 `fib(10)` 得到 55。"),
    ("table", "| 名称 | 数值 | 说明 |\n|---|---:|---|\n| 苹果 | 12 | 红色 |\n| 香蕉 | 7 | 黄色，较长说明 |\n| 橙子 | 23 | 橙色 |"),
    ("math", "质能方程 $E = mc^2$，以及求和：\n\n$$\\sum_{i=1}^{n} i = \\frac{n(n+1)}{2}$$"),
    ("long", "超长链接 https://github.com/example/very-long-repository-name/blob/main/docs/readme.md 测试 linkify 自动识别。"),
]


def main() -> int:
    out_dir = ROOT / "shots" / "render_samples"
    out_dir.mkdir(parents=True, exist_ok=True)
    req_q: "queue.Queue" = queue.Queue()
    res_q: "queue.Queue" = queue.Queue()
    worker = RenderWorker(req_q, res_q, config.PAGE_FILE, config.BROWSER_CHANNEL)
    worker.start()
    time.sleep(1.0)

    jobs = []
    for name, text in SAMPLES:
        for side in ("left", "right"):
            bg = (255, 255, 255) if side == "left" else (149, 236, 105)
            pal, theme = build_palette(bg)
            out = str(out_dir / f"{name}_{side}.png")
            key = f"{name}_{side}"
            req = RenderRequest(
                key=key, text=text, side=side, palette=pal, theme=theme,
                min_width=180, max_width=600, use_math=("$" in text), out_path=out,
            )
            req_q.put(req)
            jobs.append((key, out))
    results = {}
    t0 = time.time()
    while len(results) < len(jobs) and time.time() - t0 < 60:
        try:
            r = res_q.get(timeout=1.0)
        except queue.Empty:
            continue
        results[r.key] = r
    worker.stop()
    worker.join(timeout=3)

    ok = 0
    for key, out in jobs:
        r = results.get(key)
        if r and r.ok:
            ok += 1
            print(f"OK   {key}: {r.width}x{r.height} {r.elapsed_ms}ms -> {out}")
        else:
            print(f"FAIL {key}: {r.error if r else 'timeout'} worker_failed={worker.failed!r}")
    print(f"done {ok}/{len(jobs)}")
    return 0 if ok == len(jobs) else 1


if __name__ == "__main__":
    sys.exit(main())
