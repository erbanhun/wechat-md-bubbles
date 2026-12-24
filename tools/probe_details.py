# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
import uiautomation as auto

main = auto.WindowControl(searchDepth=1, ClassName='WeChatMainWndForPC')
msglist = None
def find(ctrl, depth=0):
    global msglist
    if depth > 12 or msglist is not None:
        return
    try:
        kids = ctrl.GetChildren()
    except Exception:
        return
    for k in kids:
        try:
            if k.ControlTypeName == 'ListControl' and k.Name == '消息':
                msglist = k
                return
        except Exception:
            pass
        find(k, depth+1)

find(main)
print("msglist:", msglist.BoundingRectangle, "children:", len(msglist.GetChildren()))
ml = msglist.BoundingRectangle

def dump(ctrl, indent=0, maxdepth=5):
    if indent > maxdepth:
        return
    for c in ctrl.GetChildren():
        r = c.BoundingRectangle
        nm = str(c.Name).replace('\n', '\\n')
        if len(nm) > 60: nm = nm[:60] + '...'
        extra = ''
        try:
            cls = c.ClassName
        except Exception:
            cls = ''
        print("  "*indent + f"<{c.ControlTypeName} cls={cls!r} name={nm!r} rect=({r.left},{r.top},{r.right},{r.bottom}) {r.right-r.left}x{r.bottom-r.top}>")
        if indent < maxdepth:
            dump(c, indent+1, maxdepth)

idx = 0
for it in msglist.GetChildren():
    r = it.BoundingRectangle
    visible = (r.bottom > ml.top and r.top < ml.bottom)
    if visible:
        nm = str(it.Name).replace('\n', '\\n')
        if len(nm) > 70: nm = nm[:70] + '...'
        print(f"\n=== item[{idx}] type={it.ControlTypeName} name={nm!r} rect=({r.left},{r.top},{r.right},{r.bottom}) {r.right-r.left}x{r.bottom-r.top} ===")
        dump(it, 1, 4)
    idx += 1
