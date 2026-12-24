# 微信 Markdown 气泡渲染器（WeChat MD Bubbles）

把 Windows 微信（3.9.x）当前聊天里**带 Markdown 语法的消息气泡**，就地渲染成排版后的气泡：
标题、加粗/斜体/删除线、行内代码、代码块（语法高亮）、列表、表格、引用、链接、数学公式。
普通文本气泡保持 100% 原样；不注入微信、不改微信文件、不拦截消息。

![Markdown 气泡实测截图](docs/screenshots/wechat-bubble.png)

> 实测环境：Windows 11 · 微信桌面版 3.9.5.81 · 1920×1080 / 100% 缩放 · Chrome 无头渲染。
> 截图来自托盘模式实测：在「文件传输助手」会话发送了一条 Markdown 测试消息，气泡被替换为排版后的效果。
> 另一张更完整的窗口截图见 [docs/screenshots/wechat-bubble-full.png](docs/screenshots/wechat-bubble-full.png)。

## 效果与能力

| 能力 | 说明 |
|---|---|
| 就地替换 | 渲染后的气泡直接盖在原气泡位置上，不是旁边另开一个预览窗口 |
| 两边气泡都支持 | 自己发的（右侧绿气泡）和对方发的（左侧白气泡）都按原底色采样配色 |
| 行内样式 | `**加粗**`、`*斜体*`、`~~删除线~~`、`` `行内代码` ``、`[链接](url)`；与其它 Markdown 同时出现时，裸链接会自动识别（纯 URL 消息保持原生） |
| 块级样式 | `#` 标题、有序/无序列表、嵌套列表、`>` 引用、`---` 分隔线、GFM 表格、围栏代码块 + 语法高亮 |
| 数学公式 | `$E=mc^2$`、`$$...$$`（KaTeX 本地渲染；仅当检测到公式时才启用，避免误伤普通美元符号） |
| 不打断使用 | 覆盖层鼠标穿透、不抢焦点、不出现在任务栏/Alt+Tab；微信切到后台或最小化时自动隐藏 |
| 跟随窗口 | 每 250ms 跟随微信窗口移动、缩放、切换会话和消息滚动 |
| 托盘常驻 | 托盘菜单：暂停/继续渲染、刷新（清缓存重采样）、打开日志目录、退出 |
| 完全本地 | 读取用 Windows UI Automation（只读）；渲染用本机无头 Chrome/Edge + 本地 JS/CSS；无外部资源请求 |

离线样式样张：[行内样式](docs/screenshots/inline-styles.png) · [数学公式](docs/screenshots/math.png)

## 快速开始

### 环境要求

- Windows 10/11（x64）
- 微信桌面版 **3.9.x**（`WeChatMainWndForPC`；实测 3.9.5.81）
  - 微信 4.x 的新界面不在本方案支持范围，原因与替代路线见 [RESEARCH_REPORT.md](RESEARCH_REPORT.md)
- Python **3.11**（已在 3.11.9 验证）
- 本机已安装 **Chrome** 或 **Edge**（用于无头渲染；都没有时可 `python -m playwright install chromium` 回退到内置 Chromium）
- 微信需已登录且主窗口未最小化；本工具在你正常使用微信时后台生效

### 安装依赖

```powershell
cd E:\weixin_md_render
python -m pip install -r requirements.txt
```

依赖清单：`uiautomation`（UI Automation 读取）、`comtypes`、`Pillow`、`playwright`（无头渲染）、`pystray`（托盘）、`markdown-it-py`（Markdown 语法检测）、`numpy`。
渲染用到的 markdown-it / highlight.js / KaTeX 已经放进 `assets/vendor/`，**运行时不需要 Node.js，也不需要联网**。

### 启动

- **推荐**：双击 `run.vbs`（静默启动，无黑框，带托盘图标）。
- 或双击 `run.bat`（逻辑相同）。
- 或命令行：

```powershell
python wechat_md.py              # 托盘模式（推荐配 pythonw.exe 使用）
pythonw wechat_md.py             # 无控制台窗口 + 托盘
python wechat_md.py --no-tray    # 无托盘调试，Ctrl+C 退出
python wechat_md.py --diagnose   # 只读诊断：打印当前会话识别到的气泡与检测结果，不覆盖任何东西
```

退出：右键托盘图标 →「退出」。同一时间只允许一个实例（命名互斥体保护，第二次启动不会重复创建轮询/覆盖层）。

### 验证是否工作

1. 打开微信，进入任意聊天，给「文件传输助手」发一条带 Markdown 的消息，例如：

   ````markdown
   ## 测试

   **加粗** 与 `code`，[链接](https://example.com)

   - 第一项
   - 第二项

   ```python
   print("hello")
   ```

   | 列A | 列B |
   | --- | --- |
   | 1 | 2 |

   > 引用一句
   ````

2. 发送后约 0.3~1 秒（首次渲染需启动无头浏览器，稍慢），气泡会变成排版后的样子；之后同一消息使用本地缓存，秒显。
3. 想看原文：**按住 `Alt`** 临时隐藏覆盖层，松开恢复（`WMD_VK_MENU=0` 可关闭；该快捷键未单独做自动化按键验证）。
4. 切换会话 / 滚动 / 拖动窗口，覆盖层自动跟随。

> ⚠️ 发送快捷键取决于你的微信设置：本机微信是 **Ctrl+Enter 发送、Enter 换行**；若你的微信是 Enter 发送，请按自己的习惯操作。
> 本工具只负责**显示**，不会自动发送消息。

## 命令行与配置

| 参数 / 环境变量 | 默认 | 作用 |
|---|---|---|
| `--no-tray` | 关 | 不创建托盘，控制台调试；Ctrl+C 退出 |
| `--diagnose` | 关 | 只读诊断后退出，适合排查「为什么没渲染」 |
| `--log-level DEBUG` | `INFO` | 更详细的日志（`WARNING` 更安静） |
| `WMD_FORCE_ALL=1` | 关 | 不做 Markdown 检测，所有文本气泡都渲染（对照/调试用） |
| `WMD_MAX_WIDTH=600` | 600 | 气泡正文最大宽度（物理像素） |
| `WMD_VK_MENU=0` | 开 | 关闭「按住 Alt 查看原文」 |
| `WMD_BROWSER=chrome\|msedge` | 自动 | 指定 Playwright 使用的系统浏览器通道 |

常用常量在 `app/config.py`：`POLL_INTERVAL_MS=250`、`TAIL_PX=5`、`BUBBLE_SLACK_PX=4`、`MAX_BODY_WIDTH=600`、`MIN_TABLE_WIDTH=560`、`MIN_CODE_WIDTH=430`、`MIN_BLOCK_WIDTH=340`、`MAX_OVERLAY_WINDOWS=48`。
修改 `assets/bubble.html` 的样式或渲染逻辑后，请把 `RENDER_VERSION` 加 1，旧缓存才会失效。

## 渲染规则与已知边界

### 哪些消息会被替换

- **仅当前会话、当前视口内**的文本气泡；由 `markdown-it-py` 按 CommonMark + 表格/删除线扩展解析，**真的包含 Markdown 语法**才替换（标题、列表、引用、代码块、表格、行内样式、链接、公式等）。
- 纯文本、纯链接、图片/语音/文件等占位消息（`[图片]`、`[文件]`……）**保持原生**，不做任何覆盖。
- `WMD_FORCE_ALL=1` 时所有文本气泡都会渲染（包括普通文本），仅用于对照测试。

### 尺寸与外观

- 简单行内样式：宽度 = 原生气泡宽度 + 4px（防测量误差导致末字换行），高度至少覆盖原气泡。
- 标题/列表/引用/公式：至少 340px 宽；代码块至少 430px 宽；表格至少 560px 宽；上限 600px，并且不超过当前会话可用空间。
- 气泡底色从屏幕像素实时采样（右侧绿 / 左侧白 / 主题色），文字颜色按背景对比度自动选深色或浅色；暗色主题有对应调色板，但**未在深色微信上实测**。
- 覆盖层高度取 `max(渲染高度, 原生气泡高度)`：如果原生气泡因为 Markdown 源码很长而被撑得较高，渲染后底部会留有一段同色空白（因为必须用不透明覆盖层遮住底下的原文）。这是当前「不注入微信」路线的固有限制，见下。
- 覆盖层向气泡外侧多画 5px 作头像侧小尾巴；右侧气泡以原气泡右缘为锚点向左扩展（避开右侧头像），左侧气泡以原气泡左缘为锚点向右扩展。
- 只处理与消息列表视口相交的文本气泡；完全滚出视口的消息不会被处理（滚动时由轮询自动隐藏/重建覆盖层）。

### 明确的限制

- 只支持 **Windows 微信 3.9.x** 的经典 `WeChatMainWndForPC` 界面；微信 4.x 新架构不兼容。
- 只处理**当前打开的会话**，不支持消息搜索页、聊天记录弹窗、图片查看器等其它窗口。
- 不能改变微信原生气泡的布局/高度，也不能让文字在自然排版后把原生气泡缩小；覆盖层只是「同位置盖住」。
- 链接不可点击（覆盖层鼠标穿透，点击会落到微信原生层；请直接查看文本里的 URL）。
- Markdown 中的图片语法（`![alt](url)`）**不会加载图片**：只显示为 `[图片: alt]` + 链接文字，避免触发外部网络请求。HTML 标签也被禁用（`html: false`）。
- 不支持 LaTeX 宏包、Mermaid、脚注等 Markdown 扩展；公式支持 KaTeX 能解析的标准 LaTeX 子集。
- 未做多显示器 / 非 100% DPI 缩放 / 高对比度主题的自动化验证；如遇错位，先在 `--diagnose` 里确认矩形。
- 微信窗口在屏幕边缘被截断时，超出屏幕的部分不可见（覆盖层窗口无法画到屏幕外）。
- 覆盖层不抢焦点；但渲染首个 Markdown 气泡时要启动无头浏览器，约 1 秒延迟。
- 托盘模式实测了启动与覆盖渲染；托盘的暂停/刷新/退出菜单由 pystray 标准回调实现，未逐一做自动化点击验证（等价逻辑：刷新 = 清缓存重采样，暂停 = 隐藏全部覆盖层）。

## 工作原理

```
微信 3.9.x (WeChatMainWndForPC)
        │  UI Automation 只读轮询（uiautomation，每 250ms）
        ▼
WeChatReader：定位窗口/当前会话/消息列表 → 提取可见气泡的 rect、左右侧、文本
        │
        ▼
detect_markdown()（markdown-it-py）→ 是否 Markdown + 特性 + 复杂度 0~3
        │
        ▼
Poller：采样气泡底色/聊天背景 → 选调色板与目标宽度 → 生成内容哈希 key
        │  （未命中 PNG 缓存时入队）
        ▼
RenderWorker：常驻无头 Chromium 加载本地 assets/bubble.html
        │  markdown-it + highlight.js + KaTeX → 透明 PNG（元素截图，omitBackground）
        ▼
OverlayManager：每个气泡一个 Win32 分层窗口
   WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_NOACTIVATE
   UpdateLayeredWindow 贴 PNG（逐像素 alpha），SetWindowPos 跟随矩形
   微信不在前台 / 最小化 / 托盘暂停 / 按住 Alt → 全部隐藏
```

- **为什么用外部覆盖层**：不注入、不 Hook、不发消息，微信升级/崩溃风险最低；Win32 分层窗口鼠标穿透且不抢焦点，可以「无感」贴在气泡上。
- **为什么用无头浏览器渲染**：Markdown 生态（markdown-it / highlight.js / KaTeX）最成熟、最好维护；本地 `file://` 页面、资源全离线。
- **缓存**：`cache/<sha1前24位>.png` 按「渲染版本 + 气泡侧 + 底色 + 主题 + 宽度 + 最小高度 + 是否公式 + 原文」做 key；重启后仍有效，同名图片直接复用。
- **单实例**：命名互斥体 `Local\WeChatMdBubble_SingleInstance_6767`。

更完整的选型对比（注入方案、外部覆盖、截图回显、输入框预览等路线）与 GitHub 生态调研见：
- [RESEARCH_REPORT.md](RESEARCH_REPORT.md) —— 调研总结与推荐路线
- [notes_approach.md](notes_approach.md) —— 「自己做」技术路线笔记
- [notes_github.md](notes_github.md) —— GitHub 现有项目盘点

## 目录结构

```
weixin_md_render/
├─ wechat_md.py              启动入口（托盘 / --no-tray / --diagnose）
├─ run.vbs / run.bat         双击启动（run.vbs 静默无黑框）
├─ diagnose.bat              只读诊断
├─ requirements.txt
├─ app/
│  ├─ config.py              路径、几何/轮询常量、环境变量开关
│  ├─ wechat_reader.py       UI Automation 读取微信窗口、会话列表、消息气泡
│  ├─ markdown_detect.py     Markdown 检测 + 复杂度分级 + 宽度策略
│  ├─ renderer.py            Playwright 渲染线程 + 调色板/对比度
│  ├─ overlay.py             分层窗口池、像素采样、UpdateLayeredWindow、前台/Alt 处理
│  ├─ main.py                Poller（轮询 → 缓存 → 覆盖层调度）
│  └─ tray.py                系统托盘菜单
├─ assets/
│  ├─ bubble.html            气泡渲染页（markdown-it + highlight.js + KaTeX）
│  └─ vendor/                本地 JS/CSS/字体（离线）+ licenses/
├─ cache/                    渲染 PNG 缓存（可删，自动重建）
├─ logs/                     app.log（单文件 2MB、保留 3 个备份）
├─ shots/                    离线检查 / 样例渲染的输出（可删，自动重建）
├─ docs/screenshots/         README 截图
├─ tools/                    开发/维护脚本（离线渲染检查、气泡读取调试、UIA 探针）
├─ RESEARCH_REPORT.md / notes_*.md   前期调研文档
├─ package.json / node_modules/     仅用于升级 assets/vendor（运行不依赖）
```

## 故障排查

| 现象 | 排查 |
|---|---|
| 完全没有覆盖层 | 先 `python wechat_md.py --diagnose` 看能否读到当前会话与 `MD` 气泡；确认微信 3.9.x、已登录、主窗口可见、无其他实例占用 |
| 日志里 `渲染请求` 后失败 | 看 `logs/app.log` 的 `renderer` 行：系统 Chrome/Edge 不可用时可 `python -m playwright install chromium`，或设置 `WMD_BROWSER=msedge` |
| 气泡出现了一小会儿又消失 | 正常行为：切到别的应用或微信最小化时会自动隐藏；托盘处于「暂停渲染」时也不会显示（右键托盘 → 继续渲染/刷新） |
| 位置偏了 | 确认系统缩放为 100%（本机实测环境）；运行 `python wechat_md.py --diagnose` 对照气泡 rect 与微信实际位置；如移动过任务栏/多屏请重新启动程序 |
| 换行/宽度不理想 | 调整 `app/config.py` 的 `MAX_BODY_WIDTH` 或 `BUBBLE_SLACK_PX`（改样式后记得把 `RENDER_VERSION` 加 1，或删 `cache/`） |
| 想回到原生样式 | 右键托盘 →「暂停渲染 / 继续渲染」；或退出程序（关掉覆盖层即恢复原生） |
| 怀疑微信升级导致失效 | 看 `--diagnose`；新版本若改了控件类/结构，`app/wechat_reader.py` 的解析需要相应调整 |

## 开发与维护

```powershell
# 语法检查
python -m compileall -q app wechat_md.py

# 离线渲染检查（不操作微信窗口）：行内样式 / 数学公式 / 图片占位 + 确认无外部请求
python tools\offline_render_check.py

# 当前聊天气泡诊断（只读）
python wechat_md.py --diagnose
```

- 升级前端渲染库：`package.json` 里固定了 markdown-it / highlight.js / KaTeX 的版本；`npm install` 后把对应的 `dist` 文件与 KaTeX 字体重新拷到 `assets/vendor/`（当前版本：markdown-it 14.1.0、highlight.js 11.11.1、KaTeX 0.16.22；以 `package-lock.json` 为准），同时更新 `assets/vendor/licenses/` 与 `RENDER_VERSION`。
- 微信 UI 结构变化：`tools/probe_reader.py`、`tools/test_render.py` 与 `tools/probe_*.py`（前期 UIA 探针）可用于重新查看 UIA 树/气泡结构；正文解析逻辑集中在 `app/wechat_reader.py` 的 `_parse_item`。
- `cache/` 与 `logs/` 都是可清理的运行数据；`notes_*.md` 和 `RESEARCH_REPORT.md` 是前期调研存档，不影响运行。

## 隐私与安全

- 只在本机通过 UI Automation 读取前台微信会话的可见文本与控件矩形；**不注入微信、不读写微信数据库、不自动发送任何消息**。
- 渲染页只加载 `assets/` 下的本地文件；`bubble.html` 禁用了 HTML，并对 Markdown 图片语法做了文字化处理（不加载远程图片）。离线检查里实测页面请求全部是本地 `file://`。
- 需要注意：`logs/app.log` 会记录渲染请求的消息预览（前 24 个字符），`cache/*.png` 会保存渲染后的气泡图片。介意的话可随时删除 `cache/`、`logs/`，或退出程序后清理。
- 请仅在遵守微信软件许可与当地法律法规的前提下用于个人效率场景。

## 第三方组件

- [markdown-it](https://github.com/markdown-it/markdown-it)（MIT）— 页面端 Markdown 渲染
- [highlight.js](https://github.com/highlightjs/highlight.js)（BSD-3-Clause）— 代码语法高亮
- [KaTeX](https://github.com/KaTeX/KaTeX)（MIT）— 数学公式
- 许可证副本见 `assets/vendor/licenses/`
- Python 侧：uiautomation、Playwright、Pillow、pystray、markdown-it-py、numpy 等，均遵循各自的开源许可证。
