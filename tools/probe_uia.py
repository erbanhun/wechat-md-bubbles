# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
import uiautomation as auto

print("uiautomation version:", getattr(auto, 'VERSION', '?'))
main = auto.WindowControl(searchDepth=1, ClassName='WeChatMainWndForPC')
print("main exists:", main.Exists(1), "Name:", main.Name, "Rect:", main.BoundingRectangle)
print("children count:", len(main.GetChildren()))
for i, c in enumerate(main.GetChildren()):
    print(f"  child[{i}] type={c.ControlTypeName} class={c.ClassName!r} name={c.Name!r} rect={c.BoundingRectangle} children={len(c.GetChildren()) if c.ControlTypeName != 'ListItemControl' else '-'}")

# Try to find ListControl anywhere
def walk(ctrl, depth=0, maxdepth=6, limit=[0]):
    if depth > maxdepth or limit[0] > 80:
        return
    try:
        kids = ctrl.GetChildren()
    except Exception as e:
        return
    for k in kids:
        limit[0] += 1
        try:
            r = k.BoundingRectangle
            print("  "*depth + f"- [{k.ControlTypeName}] class={k.ClassName!r} name={str(k.Name)[:50]!r} rect=({r.left},{r.top},{r.right},{r.bottom})")
        except Exception as e:
            print("  "*depth + f"- [err] {e}")
        walk(k, depth+1, maxdepth, limit)

walk(main)
