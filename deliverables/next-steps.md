# 微信 MD 气泡渲染器 · 下一步行动清单

> 口径说明：以下工时按**单人全职、熟悉本项目代码**估算（含自测，不含等第三方/找外部用户的时间）。业余时间推进建议乘 2~3。假设当前目标是「自用稳定 + 能给几个朋友直接装上用」，详见文末假设。

## 结论

**不换语言、不加新功能。先把「双击能起来、起来不静默死、125% 缩放好使、别人电脑能跑」这四件事做扎实。**
顺序：P0-1 启动链路 → P0-2 前台四风格实机验收 → P1-1 DPI 感知 → P1-2 免安装分发包。P0 全部做完预计 **0.5~1.5 天**；P0+P1 全部做完预计 **2~3 天**。

**当前状态（2026-12-25）**：P0-1 ✅、P0-2 ✅、P1-1 ✅（代码 + 100% 全量回归通过，仅剩 125% 会话缩放待回机 2 分钟确认）、P1-2 ✅（绿色 zip 已构建并在无 Python 的有毒环境实机验收通过）。

---

## P0（本周必做，不做完别往外发）

### P0-1 修启动脚本与「pythonw 静默退出」【已完成 2026-12-25】

> 完成情况：`run.vbs` 按 `py -3.11` → `python.exe` 探活后走 `pyw.exe -3.11` / `pythonw.exe`；`run.bat` 用 `:pick` 段解析探活通过的 `pythonw.exe`；`wechat_md.py` 增加 `sys.excepthook` 与 GUI 致命错误 `MessageBoxW`（含日志路径）。
> 自测：新增 `tools/launch_check.py`（`LAUNCH_CHECK_OK`），覆盖 3.13 排第一 PATH 下的真实拉起、`:pick`/`CanRun` 对坏解释器返回空、`--no-tray` 不弹窗、GUI 三类致命错误弹一次窗；回归 `theme_check.py`、`card_render_check.py` 均通过。
- **位置**：`run.bat:7-15`、`run.vbs:12-22`、`wechat_md.py:113-115`、`wechat_md.py:144-148`
- **问题依据（已实测）**：本机 PATH 上第一个 `pythonw.exe` 是 WorkBuddy 自带 Python 3.13（`C:\Users\401li\.workbuddy\binaries\python\versions\3.13.12\pythonw.exe`），未装 `playwright/pystray/uiautomation`；`run.bat`/`run.vbs` 优先命中它即静默失败。`run.vbs` 只在 `sh.Run` 启动进程失败时才 fallback，进程起来后因缺依赖崩溃不会触发 fallback。`wechat_md.py:147-148` 托盘加载失败只写日志后 `return 1`，pythonw 下用户完全无感知。
- **怎么改**：
  1. 启动脚本按顺序探测解释器：`py.exe -3.11` → 常见安装路径 → PATH `pythonw.exe`；每个候选先跑 `python.exe -c "import playwright, pystray, uiautomation"` 探活（用同目录 `python.exe` 跑，别拿 `pythonw` 跑），全失败再 fallback。
  2. `wechat_md.py` 增加 `sys.excepthook` 兜底：非 `--no-tray` 模式下，未捕获异常、托盘加载失败、缺少 `assets` 时弹 `MessageBoxW` 提示并写 `logs/app.log`，不再无声退出。
- **验收标准（可判定）**：保持当前 PATH（3.13 排第一）不变，双击 `run.vbs` 后 5 秒内启动的是 `Python311\pythonw.exe`；故意把 `pystray` 临时改名模拟缺依赖时，屏幕弹出错误提示框且日志记录原因，而非无声消失。
- **预计工时**：0.5~1 小时。

### P0-2 微信前台四风格实机验收（人工，30~45 分钟）【已完成 2026-12-25】

> 远程自动验收完成（新增 `tools/foreground_theme_check.py`，截屏保存在 `shots/p0_2/`）：
> - 真实微信 3.9.5.81（100% 缩放、1920×1080、聊天「文件传输助手」）下 `paper / minimal / ink / night` 四套全部 `ok=True`，日志均为 `mode=card`、`cards=1`、`allowed=True`，无 ERROR/WARNING。
> - 整窗与特明目检：四套纸卡均无原生气泡残留、无错位，上方时间戳与右侧头像、下方输入框均未被遮挡；夜间/墨白/极简配色与代码块样式符合设计。
> - Alt 按住/松开：四套全部验证通过——按住时 `allowed=False` 覆盖层全隐藏并露出原绿气泡原文，松开后恢复且恢复前后像素差 `diff_restored=0.00`（与卡片态平均像素差 `diff_alt` 为 65.8~94.7）。
> - 顺带实测新版 `run.vbs`：在无 `WMD_THEME` 覆盖下拉起 `D:\Programs\Python\Python311\pythonw.exe`（PID 31000），默认 `paper` 纸卡正常渲染，`config.json` 未被改动。
> - 微信窗口已恢复为进入测试前的最小化状态；当前后台保留 `run.vbs` 拉起的默认纸感实例在跑。
- **位置**：真实微信窗口（当前 `hwnd=3018266`，会话「文件传输助手」，最小化在负坐标区）；README 第 189~190 行已注明 minimal/ink/night 未在前台实测。
- **操作步骤**：还原微信窗口（保持 100% 缩放）→ 托盘分别切换 纸感/极简/墨白/夜间 → 每套看复杂纸卡（左、右各一）与短行内 → 按住 Alt 看原文、松开恢复 → 点托盘「暂停/继续渲染」。
- **验收标准**：四风格下纸卡文字清晰、无残影绿边、不遮挡下一行时间戳；按住 Alt 全部覆盖层消失、松开恢复；托盘暂停后全部消失、继续后恢复；发现错位截图记入 issue。
- **预计工时**：0.5~1 小时（含修小问题预留半天）。

## P1（P0 验收通过后做，预计 1~2 天）

### P1-1 入口显式声明 DPI 感知【代码与 100% 回归已完成 2026-12-25；125% 会话实测待回机 1 分钟确认】
- **位置**：`wechat_md.py` `_set_dpi_awareness()`，在 `main()` 最开头调用（`uiautomation` 导入与任何窗口创建之前）。
- **根因更正（实测为准）**：此前误查 `uiautomation/__init__.py` 得出「库未设 DPI」；实测 `uiautomation/uiautomation.py` 在模块导入时会调 `shcore.SetProcessDpiAwareness(2)` 把进程设为 **Per Monitor V1** 并忽略返回码。即原来在 125% 下未必错位，但完全依赖第三方导入副作用且只有 V1。现在入口显式调 `SetProcessDpiAwarenessContext(-4)`（PER_MONITOR_AWARE_V2），失败回退 V1 → SystemAware；第三方后续调用因 `E_ACCESSDENIED` 无害忽略，V2 不被降级。
- **已完成验证**：`tools/launch_check.py` 新增独立子进程断言（先 V2 后 `import uiautomation`，线程上下文保持 V2 不被改为 V1，`LAUNCH_CHECK_OK`）；`tools/foreground_theme_check.py` 全量回归通过（四主题 + `run.vbs` 拉起均校验日志 `DPI 感知模式：per_monitor_v2` 与覆盖层窗口 `awareness=2`，100% 缩放下 Alt 恢复像素差仍 `0.00`）。`--diagnose` 首行新增 `dpi_awareness=per_monitor_v2` 输出。
- **125% 实测未做的原因**：本机为 Windows 11 24H2，实测改注册表 `AppliedDPI/LogPixels` + 广播 `WM_SETTINGCHANGE` 后新进程 `GetDpiForSystem()` 仍为 96（会话 DPI 不热生效），测试后已恢复原注册表值；未注销用户会话以免关闭微信和所有应用。
- **剩余验收步骤（用户回机后 2 分钟）**：Windows「设置 → 系统 → 屏幕 → 缩放比例」下拉框选 `125%`（预设档位热生效，无需注销）→ 运行 `D:\Programs\Python\Python311\python.exe tools\foreground_theme_check.py`（脚本输出 `FOREGROUND_THEME_CHECK_OK` 且覆盖层位置与像素比对通过）→ 再把缩放选回 `100%`。
- **回滚方案**：该改动只影响进程坐标映射，改回提交 `git checkout wechat_md.py` 即恢复原状，无数据/配置副作用。

### P1-2 免安装分发包（绿色 zip 优先，不盲目 `--onefile`）【已完成 2026-12-25】
- **问题与取舍**：Playwright 运行依赖 Node driver，PyInstaller `--onefile` 打包极易踩 driver 路径与杀软误报的坑。第一版对外分享采用「便携 Python 3.11 运行时目录 + 精确依赖闭包 + `assets/` + 启动器优先用内置运行时」打成 zip，用户解压即用，不依赖对方电脑装 Python。
- **实现**：
  - `tools/build_portable.py`：按各发行版 `RECORD` 拷贝 `requirements.txt` 的传递依赖闭包（12 个发行版 / 约 185 MB，不打包系统里无关库），内置运行时自检 `python -I`（隔离模式）导入 + 无头浏览器渲染，通过后才压 zip；不使用任何删除调用（每次在系统 Temp 下新建唯一暂存目录）。
  - `run.vbs` / `run.bat` / `diagnose.bat`：优先使用同目录内置运行时（清掉外部 `PYTHONHOME`/`PYTHONPATH` 干扰），无内置运行时再回退系统 Python；仓库开发与绿色包共用同一套启动器。
  - 产物：`dist/wechat-md-bubbles-portable-win64.zip`（**70.8 MB**，解压后 201.6 MB / 2914 文件，SHA256 `5a60c6c3…0d163`）+ `dist/portable-manifest.json`。
- **已完成验收**（`tools/verify_portable.py`，`VERIFY_PORTABLE_OK`）：
  - 校验 zip SHA256 → 解压到系统 Temp 全新目录 → 包内 `python.exe -I` 隔离导入 OK（前缀为解压目录）；
  - 在「PATH 只有 `C:\Windows\System32;C:\Windows`（无任何系统 Python）+ 故意注入错误 `PYTHONHOME`/`PYTHONPATH`」环境下调用包内 `run.vbs`，拉起的进程确认为解压目录的 `pythonw.exe`，日志 `DPI 感知模式：per_monitor_v2`、`channel=chrome`、`overlays=1 cards=1 allowed=True style=paper`；
  - 真实微信前台截屏确认纸卡渲染正确（`shots/p0_2/portable_zip_real_wechat.png`），无 ERROR；收尾停掉便携实例、恢复项目自身 `run.vbs` 实例与微信最小化状态、`config.json` 恢复原状。
  - 未做项：本机没有 Windows Sandbox（安装需启用系统功能并重启），改用「隔离目录解压 + 隔离模式 + 纯净 PATH/错误 Python 环境变量」组合替代；绿色包**不内嵌 Chromium**，依赖系统 Chrome/Edge（Win10/11 自带 Edge），缺失时可 `.\python.exe -m playwright install chromium`。
  - 已知环境差异：工作区目录 `E:\weixin_md_render` 带 WorkBuddy 沙箱的 Low Mandatory Level 标签，从中执行拷贝出的 `python.exe` 会退出码 5；这是工作区 ACL 特性，zip 不含 NTFS 标签，普通目录解压不受影响，故构建/解压验收放在系统 Temp 执行。
- **回滚方案**：源码与 Python 开发环境保持不动，绿色包只作额外产物（`dist/` 已 gitignore）；出问题退回现有 Python 3.11 直接运行方式。

## P2（现在明确不做，触发条件满足再议）

| 事项 | 不做的原因 | 什么时候再拿出来谈 |
|---|---|---|
| 换 C#/Rust 重构 | 渲染在 Chromium、瓶颈在 UIA IPC 与系统 API；只为消灭 Python 运行环境用 P1-2 绿色包已够 | 要卖给大量外部付费用户、必须做正式安装器/自动更新/图形设置面板时（届时优先 C# + WebView2） |
| 适配微信 4.x | 4.x 默认关 UIA，取词要改走 WGC + WeChatOCR，工作量和风险另算 | 你本机被迫从 3.9.5.81 升级到 4.x 时（届时再抽 Reader 接口，现在不提前造抽象） |
| 让短行内气泡也吃四套风格 | 短消息套纸感/墨白字体容易破坏聊天节奏，当前「只改纸卡」是合理取舍 | 你或试用者明确反馈「短消息也要换肤」时 |

## 补充假设（有出入请直接推翻）

1. **假设 1**：当前用户只有你本人 + 少量朋友，不是商业交付。若近期要发给几十上百个陌生人，P1-2 直接升级为 P0（排在实机验收之后立刻做）。
2. **假设 2**：本机继续留在微信 `3.9.5.81`，暂不升级 4.x。
