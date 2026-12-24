# -*- coding: utf-8 -*-
"""离线验证：Markdown 检测分类、行内样式渲染、KaTeX 数学公式渲染（不操作微信窗口）。"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import Image
from playwright.sync_api import sync_playwright
from app.markdown_detect import detect_markdown, choose_body_width
from app.renderer import build_palette

OUT = ROOT / 'shots'
OUT.mkdir(exist_ok=True)
TESTS = {
    'inline': '**重点**看 `app/main.py`，~~旧方案~~ 换 [新方案](https://example.com)，*斜体*。',
    'math': '质能方程 $E=mc^2$，以及定积分：\n\n$$\\int_0^1 x^2\\,dx=\\frac{1}{3}$$\n\n其中 `code` 保持等宽。',
    'plain': '晚上降温了，记得多穿点衣服，路上注意安全。',
    'image': '预览：![示意图](https://example.com/a.png) 完。',
}
for name, text in TESTS.items():
    info = detect_markdown(text)
    print(name, 'is_md=', info.is_markdown, 'lvl=', info.complex_level, 'feat=', sorted(info.features), flush=True)

pal, theme = build_palette((149, 236, 105), False)
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True, args=['--hide-scrollbars', '--force-color-profile=srgb', '--disable-lcd-text', '--font-render-hinting=none'])
    ctx = b.new_context(viewport={'width': 900, 'height': 800}, device_scale_factor=1)
    page = ctx.new_page()
    requests = []
    page.on('request', lambda r: requests.append(r.url))
    page.goto((ROOT / 'assets' / 'bubble.html').as_uri(), wait_until='load')
    page.wait_for_function('window.__ready === true')
    for name, minw, maxw, minh in (('inline', 334, 334, 52), ('math', 360, 420, 60), ('image', 334, 334, 52)):
        info = detect_markdown(TESTS[name])
        opts = {'text': TESTS[name], 'side': 'right', 'palette': pal, 'theme': theme,
                'minWidth': minw, 'maxWidth': maxw, 'minHeight': minh, 'tailWidth': 5,
                'useMath': 'math' in info.features}
        dims = page.evaluate('(o) => window.renderMarkdown(o)', opts)
        w, h = int(dims['width']), int(dims['height'])
        page.set_viewport_size({'width': max(w + 8, 64), 'height': max(h + 8, 64)})
        page.evaluate('() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(null))))')
        png = OUT / ('offline_%s.png' % name)
        page.locator('#wrap').screenshot(path=str(png), omit_background=True, type='png')
        im = Image.open(png).convert('RGBA')
        bg = Image.new('RGBA', im.size, (245, 245, 245, 255)); bg.alpha_composite(im)
        bg.convert('RGB').save(OUT / ('offline_%s_view.png' % name))
        print(name, 'dims', dims, 'png', im.size, flush=True)
    bad = [u for u in requests if not u.startswith('file:')]
    print('non-file requests:', bad, 'total_requests=', len(requests), flush=True)
    b.close()
