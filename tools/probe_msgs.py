# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
import uiautomation as auto

main = auto.WindowControl(searchDepth=1, ClassName='WeChatMainWndForPC')
print("main rect:", main.BoundingRectangle)

lists = []
def find_lists(ctrl, depth=0):
    if depth > 12:
        return
    try:
        kids = ctrl.GetChildren()
    except Exception:
        return
    for k in kids:
        try:
            ct = k.ControlTypeName
        except Exception:
            continue
        if ct in ('ListControl', 'ListItemControl'):
            lists.append((depth, k))
        find_lists(k, depth+1)

find_lists(main)
print("lists/listitems found:", len(lists))
seen = set()
for depth, k in lists:
    key = (k.ControlTypeName, k.ClassName, k.Name[:30], str(k.BoundingRectangle))
    if key in seen:
        continue
    seen.add(key)
    if k.ControlTypeName == 'ListControl':
        kids = k.GetChildren()
        print(f"\n[LIST] depth={depth} class={k.ClassName!r} name={k.Name!r} rect={k.BoundingRectangle} kids={len(kids)}")
        for i, it in enumerate(kids[:25]):
            r = it.BoundingRectangle
            print(f"   item[{i}] type={it.ControlTypeName} class={it.ClassName!r} name={str(it.Name)[:80]!r} rect=({r.left},{r.top},{r.right},{r.bottom}) size=({r.width() if hasattr(r,'width') else r.right-r.left}x{r.bottom-r.top})")
            # show child controls briefly
            try:
                sub = it.GetChildren()
                for s in sub[:6]:
                    sr = s.BoundingRectangle
                    print(f"       sub: type={s.ControlTypeName} class={s.ClassName!r} name={str(s.Name)[:40]!r} rect=({sr.left},{sr.top},{sr.right},{sr.bottom})")
            except Exception as e:
                print("       suberr", e)
