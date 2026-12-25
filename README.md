# 微信 Markdown 气泡渲染器（WeChat MD Bubbles）

把 Windows 微信（3.9.x）当前聊天里**带 Markdown 语法的消息气泡**，就地渲染成排版后的样子：
标题、加粗/斜体/删除线、行内代码、代码块（语法高亮）、列表、表格、引用、链接、数学公式。
普通文本气泡保持 100% 原样；不注入微信、不改微信文件、不拦截消息。

默认按内容自动分两种外观：

- **纸卡模式（复杂/较长 Markdown）**：代码块、表格、多块结构或长消息，在消息位置铺一张浅色纸卡——右侧消息是浅绿纸底 + 绿色书脊线，左侧消息是白纸底 + 灰绿边线；带轻微投影，原气泡被擦除，不再截断排版。
- **原生气泡模式（短 Markdown 与回退）**：只替换文字样式，保留原气泡轮廓和底色（右侧绿 / 左侧白），不打断聊天节奏。纸卡自然尺寸放不下时也自动回退到这种样式。

纸卡另有四套可切换的渲染风格（只作用于纸卡，原生气泡保持原样）：

| 风格 | 配置值 | 外观 |
|---|---|---|
| 纸感（默认） | `paper` | 浅绿右纸卡 + 米白左纸卡，深绿书脊与柔和投影；深色聊天下纸面自动换深色纸感 |
| 极简 | `minimal` | 去掉书脊色与投影，只留近白弱底、细描边和无衬线排版；代码块为浅底深字 |
| 墨白 | `ink` | 米白纸面、细黑描边、方正小圆角与宋体报刊感；标题带双线书眉，代码块为浅米底 |
| 夜间 | `night` | 只把纸卡换成深墨绿底、浅色文字、亮绿书脊与链接；微信界面保持原样 |

![四套纸卡风格总览：纸感（默认）、极简、墨白、夜间](docs/screenshots/theme-overview.png)

> 以上是离线渲染样张（不读取微信窗口）。实测环境：Windows 11 · 微信桌面版 3.9.5.81 · 1920×1080 / 100% 缩放 · Chrome 无头渲染。
> 样张展示纸卡排版本体；在真实微信里它贴在同一条消息的原气泡位置，聊天背景与时间戳保持可见。
>
> [打开本地样张切换页](docs/sample-viewer.html)：五张离线样张 × 四套风格（共 20 个组合）。点顶部「渲染风格」胶囊换风格，点左侧列表或按 `←` `→` 翻样张；支持 `#code/ink`、`#table/night` 这类深链。

## 效果与能力

| 能力 | 说明 |
|---|---|
| 纸卡模式 | 复杂/较长 Markdown 自动铺一张浅色纸卡：右侧浅绿、左侧白纸，圆角 + 轻微投影 + 同侧书脊色线；原气泡被擦除，代码/表格不截断 |
| 四套纸卡风格 | 纸感（默认）/ 极简 / 墨白 / 夜间；托盘右键「渲染风格」即时切换并记住，也可用 `WMD_THEME` 临时覆盖；只改纸卡，短行内消息仍是原生气泡 |
| 原生气泡模式 | 短 Markdown、或纸卡空间不足回退时，只替换文字样式，保留原气泡轮廓和底色 |
| 就地替换 | 渲染后的气泡直接盖在原气泡位置上，不是旁边另开一个预览窗口 |
| 两边气泡都支持 | 自己发的（右侧）和对方发的（左侧）都支持；纸卡按侧别配色，原生气泡按屏幕采样底色配色 |
| 行内样式 | `**加粗**`、`*斜体*`、`~~删除线~~`、`` `行内代码` ``、`[链接](url)`；与其它 Markdown 同时出现时，裸链接会自动识别（纯 URL 消息保持原生） |
| 块级样式 | `#` 标题、有序/无序列表、嵌套列表、`>` 引用、`---` 分隔线、GFM 表格、围栏代码块 + 语法高亮 |
| 数学公式 | `$E=mc^2$`、`$$...$$`（KaTeX 本地渲染；仅当检测到公式时才启用，避免误伤普通美元符号） |
| 自动回退 | 纸卡自然宽高超过可用空间（`CARD_MAX_HEIGHT`、下一行/视口边界、横向溢出）时回退原生气泡模式，不截字、不压相邻消息 |
| 不打断使用 | 覆盖层鼠标穿透、不抢焦点、不出现在任务栏/Alt+Tab；微信切到后台或最小化时自动隐藏 |
| 跟随窗口 | 每 250ms 跟随微信窗口移动、缩放、切换会话和消息滚动 |
| 托盘常驻 | 托盘菜单：暂停/继续渲染、刷新（清缓存重采样）、渲染风格（四套纸卡风格单选）、打开日志目录、退出 |
| 完全本地 | 读取用 Windows UI Automation（只读）；渲染用本机无头 Chrome/Edge + 本地 JS/CSS；无外部资源请求 |

短 Markdown 的原生气泡样式样张（离线）：[行内样式](docs/screenshots/inline-styles.png)。公式、代码块、表格等复杂内容现在默认走纸卡；四套风格的样张见 [样张切换页](docs/sample-viewer.html) 与 [四风格总览](docs/screenshots/theme-overview.png)。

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
# 在项目根目录（含 wechat_md.py 的目录）执行
python -m pip install -r requirements.txt
```

依赖清单：`uiautomation`（UI Automation 读取）、`comtypes`、`Pillow`、`playwright`（无头渲染）、`pystray`（托盘）、`markdown-it-py`（Markdown 语法检测）、`numpy`。
渲染用到的 markdown-it / highlight.js / KaTeX 已经放进 `assets/vendor/`，**运行时不需要 Node.js，也不需要联网**。

### 启动

- **推荐**：双击 `run.vbs`（静默启动，无黑框，带托盘图标）。
- 或双击 `run.bat`（逻辑相同）。
- 启动器会先实际探测 `py -3.11` 与 PATH 上的 `python.exe` 能否导入 `playwright/pystray/uiautomation/markdown-it-py/Pillow`，通过后才启动对应的 `pythonw.exe`，不会误用 PATH 上其它没装依赖的 Python（例如 WorkBuddy 自带的 Python）；全部不可用时弹窗提示安装命令。GUI 模式下缺少 `assets`、托盘加载失败或未捕获异常退出时，也会弹错误框并写明日志路径（`logs/app.log`），不会静默消失。
- 或命令行：

```powershell
python wechat_md.py              # 托盘模式（推荐配 pythonw.exe 使用）
pythonw wechat_md.py             # 无控制台窗口 + 托盘
python wechat_md.py --no-tray    # 无托盘调试，Ctrl+C 退出
python wechat_md.py --diagnose   # 只读诊断：打印当前会话识别到的气泡与检测结果，不覆盖任何东西
```

退出：右键托盘图标 →「退出」。同一时间只允许一个实例（命名互斥体保护，第二次启动不会重复创建轮询/覆盖层）。

### 发给别人用：绿色免安装 zip

> 不想自己装 Python：直接到 [Releases](https://github.com/erbanhun/wechat-md-bubbles/releases/latest) 下载 `wechat-md-bubbles-portable-win64.zip`（约 71 MB），解压后双击 `run.vbs` 即可。

不需要对方电脑装 Python。构建（开发机执行）：

```powershell
python tools\build_portable.py       # 产物：dist\wechat-md-bubbles-portable-win64.zip（约 71 MB）+ dist\portable-manifest.json
python tools\verify_portable.py      # 解压到全新临时目录，在「PATH 无 Python + 错误 PYTHONHOME/PYTHONPATH」下实机验收
```

打包内容 = 便携 Python 3.11 运行时 + `requirements.txt` 的精确依赖闭包（约 185 MB，不打包系统里无关的第三方库）+ 项目 `app/`、`assets/` 与修好的启动器，解压后得到 `wechat-md-bubbles\` 目录，双击其中的 `run.vbs` 即用，说明见包内 `使用说明.txt`。

- 启动器会**优先使用同目录的内置运行时**（清掉外部 `PYTHONHOME`/`PYTHONPATH` 干扰），找不到内置运行时才回退系统 Python；`diagnose.bat` 同理。
- **仍然需要本机有 Chrome 或 Edge**（Windows 10/11 自带 Edge），包里不内嵌 Chromium 浏览器（否则 zip 会再大 150~300 MB）；若两者都没有，可在包目录执行 `.\python.exe -m playwright install chromium` 回退内置 Chromium。
- 外部系统要求与源码运行一致：Windows 10/11 x64 + 微信桌面版 3.9.x（4.x 不支持）。
- 构建脚本不使用任何删除调用：每次在系统 Temp 下新建唯一暂存目录；验收脚本同样保留解压目录不删（可事后自行清理 `%TEMP%\wmd_portable_*`）。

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
   上面这条示例包含标题、列表、代码块和表格，会显示为浅绿纸卡；只发一句 `**加粗**` 或 `` `code` `` 则仍是原生气泡。
3. 想看原文：**按住 `Alt`** 临时隐藏覆盖层，松开恢复（`WMD_VK_MENU=0` 可关闭；已在真实微信前台验证按住隐藏、松开恢复且像素一致）。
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
| `WMD_CARD=0` | 开（纸卡开启） | 关闭纸卡模式，所有 Markdown 都按原生气泡样式渲染 |
| `WMD_CARD_STYLE=card\|bubble` | 自动 | 调试用：`card` 强制所有 Markdown 用纸卡，`bubble` 强制原生气泡；留空按内容自动选 |
| `WMD_THEME=paper\|minimal\|ink\|night` | 未设置（读 `config.json`，默认 `paper`） | 临时覆盖纸卡渲染风格；合法值优先于 `config.json`，空值/无效值回退配置与默认 |
| `WMD_VK_MENU=0` | 开 | 关闭「按住 Alt 查看原文」 |
| `WMD_BROWSER=chrome\|msedge` | 自动 | 指定 Playwright 使用的系统浏览器通道 |

### 切换纸卡风格

- **托盘（日常）**：右键托盘图标 →「渲染风格」→ 选择「纸感（默认）/ 极简 / 墨白 / 夜间」。菜单为单选勾选；选中后下一帧生效，当前纸卡按新风格重新渲染，并自动写入本地配置。
- **本地配置**：项目根目录的 `config.json`（已 gitignore，不入库）。在托盘切换时只更新 `render_theme` 并保留其它键：

  ```json
  {
    "render_theme": "ink"
  }
  ```

  可选值 `paper` / `minimal` / `ink` / `night`。手动编辑文件后重启生效；文件缺失、损坏或值无效时回退 `paper`，日志里会有 warning。
- **临时覆盖**：例如 `WMD_THEME=night python wechat_md.py --no-tray`。合法环境变量优先于 `config.json`；若带着 `WMD_THEME` 启动，即使托盘切换已保存到 `config.json`，下次仍在同一环境变量下启动时依然以环境变量为准。日常切换请用托盘或本地配置。
- 切换瞬间会先隐藏旧风格覆盖层一帧并清空调色板缓存，再从微信原生界面重新采样、按新风格渲染（每套风格有独立缓存，避免读到旧风格卡片的像素）。`WMD_CARD=0` 或短行内/回退到原生气泡的消息不会显示主题风格。

常用常量在 `app/config.py`：`POLL_INTERVAL_MS=250`、`TAIL_PX=5`、`BUBBLE_SLACK_PX=4`、`MAX_BODY_WIDTH=600`、`MIN_TABLE_WIDTH=560`、`MIN_CODE_WIDTH=430`、`MIN_BLOCK_WIDTH=340`、`CARD_MAX_WIDTH=600`、`CARD_MAX_HEIGHT=560`、`CARD_SHADOW_PAD=8`、`MAX_OVERLAY_WINDOWS=48`。
`RENDER_VERSION` 当前为 `v7`。修改 `assets/bubble.html` 的样式/主题或渲染逻辑后，请把 `RENDER_VERSION` 加 1，旧缓存才会失效。四套风格的定义与本地配置读写在 `app/themes.py`。

## 渲染规则与已知边界

### 哪些消息会被替换

- **仅当前会话、当前视口内**的文本气泡；由 `markdown-it-py` 按 CommonMark + 表格/删除线扩展解析，**真的包含 Markdown 语法**才替换（标题、列表、引用、代码块、表格、行内样式、链接、公式等）。
- 纯文本、纯链接、图片/语音/文件等占位消息（`[图片]`、`[文件]`……）**保持原生**，不做任何覆盖。
- `WMD_FORCE_ALL=1` 时所有文本气泡都会渲染（包括普通文本），仅用于对照测试。

### 自动切换：纸卡还是原生气泡

`WMD_CARD` 开启时（默认），每条 Markdown 消息单独判断 `should_use_card()`：

- **走纸卡**：含代码块或表格；或含 `$$...$$` 独立公式块；或同时出现至少两类块级结构（标题 / 列表 / 引用 / 分隔线）；或去空白后 ≥ 140 字、或 ≥ 5 个换行。
- **保持原生气泡**：其余短 Markdown，例如只有加粗/行内代码/链接，或单个短标题、短列表、行内公式。
- `WMD_CARD_STYLE=bubble` 或 `WMD_CARD=0` 强制关闭纸卡；`WMD_CARD_STYLE=card` 强制所有 Markdown 走纸卡（仅调试）。
- 纸卡先按常规密度排版，高度不够时尝试紧凑密度；表格优先 560px、代码块优先 530px、其它优先 460px，宽度上限取 `min(CARD_MAX_WIDTH, WMD_MAX_WIDTH, 可用横向空间)`。
- 若纸卡高度仍超过 `CARD_MAX_HEIGHT`（默认 560）或下一行/视口之前的空间，或表格/代码仍然横向溢出，就自动回退原生气泡模式（不会截断文字）。

### 尺寸与外观

- **纸卡风格**：`theme-<id>` 类只挂在纸卡渲染场景上，覆盖配色、圆角、阴影、字体与标题/代码样式；原生气泡分支不挂主题类，因此四套风格下短消息的外观完全一致。四套风格共用同一套几何与回退规则。
- **纸卡**：右侧卡片以原气泡右缘为锚点向左扩展，左侧卡片以原气泡左缘为锚点向右扩展；卡体最大宽度 600px、最大高度 560px，并受当前消息列表、下一行（含时间戳/分隔条）和屏幕边缘约束。覆盖层画布在卡片四周额外保留 8px 透明阴影边，不会压到下一行。
- **纸卡擦除**：纸卡在生效时会把原生气泡（含小尾巴、圆角边缘，最多 5px，不会碰到头像）用实时采样的纯色聊天背景擦除，所以空白处是聊天背景色而不是残留的绿色/白色气泡。若聊天背景是渐变、图片壁纸或带纹理，平涂的采样色可能有轻微矩形色差（已知限制）。
- **原生气泡模式**：简单行内样式宽度 = 原生气泡宽度 + 4px（防测量误差导致末字换行），高度至少覆盖原气泡；标题/列表/引用/公式至少 340px 宽，代码块至少 430px 宽，表格至少 560px 宽，上限 600px 且不超过当前会话可用空间。
- **原生气泡底色**从屏幕像素实时采样（右侧绿 / 左侧白 / 主题色），文字颜色按背景对比度自动选深色或浅色；暗色主题有对应调色板，但**未在深色微信上实测**。
- 原生气泡覆盖层高度取 `max(渲染高度, 原生气泡高度)`：如果原生气泡被很长的 Markdown 源码撑高、又回退到了原生气泡模式，渲染后底部会留有一段同色空白。纸卡模式不继承原气泡高度，会按内容自然排布（见上一条擦除说明）。
- 原生气泡覆盖层向气泡外侧多画 5px 作头像侧小尾巴；右侧气泡以原气泡右缘为锚点向左扩展（避开右侧头像），左侧气泡以原气泡左缘为锚点向右扩展。
- 只处理与消息列表视口相交的文本气泡；完全滚出视口的消息不会被处理（滚动时由轮询自动隐藏/重建覆盖层）。

### 明确的限制

- 只支持 **Windows 微信 3.9.x** 的经典 `WeChatMainWndForPC` 界面；微信 4.x 新架构不兼容。
- 只处理**当前打开的会话**，不支持消息搜索页、聊天记录弹窗、图片查看器等其它窗口。
- 不能真正改变微信原生气泡的布局/高度，也不能让文字在自然排版后把原生气泡缩小：纸卡只是为了排版另画的覆盖层，靠擦除原气泡 + 平涂聊天背景来「腾地方」。因此纸卡不能向头像侧或相邻消息方向无限扩展，超高内容会回退原生气泡模式。
- 纸卡平涂的聊天背景是采样得到的纯色；渐变/图片壁纸下可能出现颜色边界（见上）。
- 链接不可点击（覆盖层鼠标穿透，点击会落到微信原生层；请直接查看文本里的 URL）。
- Markdown 中的图片语法（`![alt](url)`）**不会加载图片**：只显示为 `[图片: alt]` + 链接文字，避免触发外部网络请求。HTML 标签也被禁用（`html: false`）。
- 不支持 LaTeX 宏包、Mermaid、脚注等 Markdown 扩展；公式支持 KaTeX 能解析的标准 LaTeX 子集。
- 入口已显式声明 `Per Monitor V2` DPI 感知（`wechat_md.py` `_set_dpi_awareness()`，抢在 `uiautomation` 导入前设置，覆盖层线程与窗口上下文保持 V2）；100% 缩放实机回归通过。非 100% 会话缩放（125%/150%）实测需手动在系统设置切预设档位后验证，未做多显示器 / 高对比度主题验证；如遇错位，先在 `--diagnose` 里确认 `dpi_awareness=` 与矩形。
- 微信窗口在屏幕边缘被截断时，超出屏幕的部分不可见（覆盖层窗口无法画到屏幕外）。
- 覆盖层不抢焦点；但渲染首个 Markdown 气泡时要启动无头浏览器，约 1 秒延迟。
- 托盘模式实测了启动与覆盖渲染；「渲染风格」四项用 `tools/theme_check.py` 的真实 pystray 菜单对象验证了菜单结构、单选勾选、回调切换、写入配置与重启读取（调用菜单回调模拟点击，未用鼠标点系统托盘的二级菜单）；暂停/刷新/退出由标准回调实现，未逐一做自动化点击验证（等价逻辑：刷新 = 清缓存重采样，暂停 = 隐藏全部覆盖层）。
- 自动化实测覆盖了：右侧纸卡（列表 + 代码块 + 表格 + 引用 + 公式混排）、纸卡回退（离线强制超限）、`WMD_CARD_STYLE=bubble` 强制原生气泡（真实微信环境）、短行内不升级纸卡的准入判断（离线断言）、四套纸卡风格的离线渲染与调色板对比度（纸感/极简/墨白/夜间 × 右侧/左侧/代码/表格/短行内）。真实微信 3.9.5.81 前台已实测四套风格（纸感/极简/墨白/夜间）：纸卡渲染、原生气泡擦除（无残留、不压时间戳/头像/输入框）、紧凑密度自适应与 `Alt` 按住隐藏/松开恢复均通过（`python tools\foreground_theme_check.py`，会自动还原/置前微信窗口并截屏比对）。左侧气泡与短行内气泡的多风格实机组合未逐一发送测试（左侧纸卡与短行内不挂主题类已有离线断言）。

## 工作原理

```
微信 3.9.x (WeChatMainWndForPC)
        │  UI Automation 只读轮询（uiautomation，每 250ms）
        ▼
WeChatReader：定位窗口/当前会话/消息列表 → 提取可见气泡的 rect、左右侧、文本
        │
        ▼
detect_markdown()（markdown-it-py）→ 是否 Markdown + 特性 + 复杂度 0~3
should_use_card() → 纸卡 or 原生气泡；Poller 计算纸卡可用宽高、擦除边、聊天背景色
        │
        ▼
themes.load_theme()：WMD_THEME > config.json > paper；托盘切换下一帧生效
Poller：读取当前风格 → 采样气泡底色/聊天背景 → 选调色板与目标宽度 → 生成内容哈希 key（含 style/theme）
        │  （未命中 PNG + .json 缓存时入队）
        ▼
RenderWorker：常驻无头 Chromium 加载本地 assets/bubble.html
        │  markdown-it + highlight.js + KaTeX
        │  纸卡：renderCard(style=theme_id) 测量自然尺寸/密度，超限返回 fits=false 并回退气泡渲染
        │  scene 挂 theme-<id>；短行内分支不挂主题类
        │  → 透明 PNG（元素截图，omitBackground）+ 几何元数据
        ▼
OverlayManager：每个气泡一个 Win32 分层窗口
   WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_NOACTIVATE
   UpdateLayeredWindow 贴 PNG（逐像素 alpha），按 mode/originDx/originDy 定位到气泡
   微信不在前台 / 最小化 / 托盘暂停 / 按住 Alt → 全部隐藏
```

- **为什么用外部覆盖层**：不注入、不 Hook、不发消息，微信升级/崩溃风险最低；Win32 分层窗口鼠标穿透且不抢焦点，可以「无感」贴在气泡上。
- **为什么用无头浏览器渲染**：Markdown 生态（markdown-it / highlight.js / KaTeX）最成熟、最好维护；本地 `file://` 页面、资源全离线。
- **为什么纸卡用擦除 + 平涂**：微信原生气泡的布局不在外部程序控制内；不注入就只能把原气泡盖掉，再在腾出来的区域里按 Markdown 自然排版。纸卡只在安全范围内向空白侧/下方扩展，超出上限就回退原生气泡模式。
- **四套纸卡风格怎么切换**：`app/themes.py` 定义四套风格（`paper` / `minimal` / `ink` / `night`）并读写 `config.json` 的 `render_theme`；`app/tray.py` 的「渲染风格」单选菜单调用 `Poller.set_theme()`。`Poller._tick` 发现风格变化后清空调色板缓存、隐藏旧覆盖层并跳过一帧，让下一次采样从微信原生界面读取气泡与背景，再按新风格重渲染。`assets/bubble.html` 用 `scene.className = "mode-card theme-<id> side-<side>"` 切换样式；`minimal`、`ink`、`night` 的差异全部由 `#scene.theme-*` CSS 控制，纸感是默认基线。
- **缓存**：`cache/<sha1前24位>.png` 和同名 `.json` 元数据一起保存。key 包含「渲染版本 + 纸卡风格 id + 气泡模式（原生气泡或纸卡的宽高上限、原生宽高、擦除边、阴影边、聊天背景色）+ 气泡侧 + 底色 + 调色板主题 + 目标宽度 + 最小高度 + 是否公式 + 原文」；元数据记录 `mode`、`style` 与纸卡偏移 `originDx/originDy`。缺 `.json` 或版本不符视为未命中，自动重渲染；重启后仍有效。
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
├─ config.json               本机偏好 render_theme（首次托盘切换时生成；已 gitignore）
├─ requirements.txt
├─ app/
│  ├─ config.py              路径、几何/轮询常量、环境变量开关
│  ├─ themes.py              四套纸卡风格目录、WMD_THEME/config.json 读写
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
├─ docs/sample-viewer.html   五张样张 × 四套风格的本地切换预览页
├─ docs/screenshots/         README / 样张柜用图
├─ tools/                    开发/维护脚本（气泡/纸卡/风格/查看器离线检查、样张合成、气泡读取调试、UIA 探针）
│                            含 theme_check.py、build_theme_screenshots.py、check_sample_viewer.py、
│                            launch_check.py、foreground_theme_check.py、build_portable.py、verify_portable.py
├─ dist/                     绿色免安装包产物（已 gitignore）：wechat-md-bubbles-portable-win64.zip + portable-manifest.json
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
| 复杂消息没有变成纸卡 | 看 `logs/app.log` 的 `渲染请求` / `渲染完成`：`mode=card` 是纸卡，`mode=bubble` 可能是短消息不满足条件、纸卡空间不足回退（看 `fits=false` 或 `fallback`），或已用 `WMD_CARD=0` / `WMD_CARD_STYLE=bubble`。可临时设 `WMD_CARD_STYLE=card` 强制并重启，确认是否尺寸上限导致回退；然后调 `CARD_MAX_HEIGHT` / `CARD_MAX_WIDTH` |
| 纸卡周围有矩形色差 | 聊天背景是渐变/图片壁纸，而纸卡擦除用的是单一采样色。暂时可用 `WMD_CARD=0` 或 `WMD_CARD_STYLE=bubble` 回退原生气泡样式 |
| 切换了风格但纸卡没变化 | 风格只作用于纸卡：短行内消息与回退后的原生气泡不受影响。看托盘「渲染风格」是否有勾选，日志里的 `切换渲染风格` / `渲染风格生效`；`python wechat_md.py --diagnose` 会打印 `style=` 与 `dpi_awareness=`。若设置了 `WMD_THEME`，它优先于 `config.json`；手动改 `config.json` 需重启，用托盘切换无需重启 |
| `config.json` 写坏了 | 文件损坏、不是 JSON 对象或 `render_theme` 值未知时会记 warning 并回退 `paper`；删掉 `config.json` 或在托盘重新选择即可重建。其它键会保留 |
| 换行/宽度不理想 | 调整 `app/config.py` 的 `MAX_BODY_WIDTH`、`CARD_MAX_WIDTH`、`CARD_MAX_HEIGHT` 或 `BUBBLE_SLACK_PX`（改样式后记得把 `RENDER_VERSION` 加 1，或删 `cache/`） |
| 想回到原生样式 | 右键托盘 →「暂停渲染 / 继续渲染」；退出程序恢复微信原始消息；或设置 `WMD_CARD=0` 只关闭纸卡（保留原生气泡样式） |
| 怀疑微信升级导致失效 | 看 `--diagnose`；新版本若改了控件类/结构，`app/wechat_reader.py` 的解析需要相应调整 |
| 绿色 zip 解压后双击没反应 | 确认 zip 是完整解压（不是压缩包内直接双击）；到解压出的 `wechat-md-bubbles\` 里看 `logs\app.log`，或运行 `.\python.exe wechat_md.py --diagnose`；若日志显示 Chrome/Edge 不可用，执行 `.\python.exe -m playwright install chromium`。注意绿色包启动器优先用包内运行时，不受系统里其它 Python 影响 |

## 开发与维护

```powershell
# 语法检查
python -m compileall -q app wechat_md.py

# 离线渲染检查（不操作微信窗口）：行内样式 / 数学公式 / 图片占位 + 确认无外部请求
python tools\offline_render_check.py

# 纸卡离线检查：右侧纸卡 / 左侧纸卡 / 代码块 / 表格 / 短行内准入 / fits=false 回退 / 透明性与 selector 定位
python tools\card_render_check.py

# 四套渲染风格离线检查（不操作微信）：配置优先级/非法值、调色板对比度、托盘菜单单选与落盘、四套风格渲染 + 短行内不受影响
python tools\theme_check.py

# 从 shots/theme_check/report.json 重新合成 docs/screenshots/theme-<style>-<slot>.png 与 theme-overview.png
python tools\build_theme_screenshots.py

# 样张切换页检查（纯离线 HTML）：五张 × 四风格切换 / 键盘 / 深链 hash / 减动效 / 手机视口 / 仅本地资源
python tools\check_sample_viewer.py

# 启动链路离线检查（不操作微信）：run.bat/run.vbs 依赖探活选解释器、故障注入弹窗（拦截 MessageBoxW）
python tools\launch_check.py

# 真实微信前台四风格验收（需本机未锁屏、微信 3.9.x 已登录；会重启本工具实例并截屏到 shots/p0_2/，不发消息）
python tools\foreground_theme_check.py

# 构建绿色免安装 zip（系统 Temp 新建唯一暂存目录，不删旧目录）与毒环境实机验收
python tools\build_portable.py
python tools\verify_portable.py

# 当前聊天气泡诊断（只读）
python wechat_md.py --diagnose
```

- 纸卡、风格和气泡检查都会在 `shots/` 写离线样张与报告；`shots/` 是生成物（已忽略），可随时删除并重跑。`card_render_check.py`、`theme_check.py` 不读取也不操作微信窗口；`theme_check.py` 会读写临时 `config.json` 并恢复 `config.SETTINGS_FILE`，不会改动你的真实本地配置。
- `docs/sample-viewer.html` 只加载 `docs/screenshots/` 下的本地图片，无外部请求；四套风格共 20 个组合。换图后同步更新页内 `themes` / `samples` 的宽高与说明，再跑 `tools/check_sample_viewer.py`。`build_theme_screenshots.py` 直接读取 `theme_check` 的透明渲染结果，合成时保留纸卡阴影边与对应侧的原生气泡位置。
- 升级前端渲染库：`package.json` 里固定了 markdown-it / highlight.js / KaTeX 的版本；`npm install` 后把对应的 `dist` 文件与 KaTeX 字体重新拷到 `assets/vendor/`（当前版本：markdown-it 14.1.0、highlight.js 11.11.1、KaTeX 0.16.22；以 `package-lock.json` 为准），同时更新 `assets/vendor/licenses/` 与 `RENDER_VERSION`。
- 微信 UI 结构变化：`tools/probe_reader.py`、`tools/test_render.py` 与 `tools/probe_*.py`（前期 UIA 探针）可用于重新查看 UIA 树/气泡结构；正文解析逻辑集中在 `app/wechat_reader.py` 的 `_parse_item`。
- `cache/` 与 `logs/` 都是可清理的运行数据；`notes_*.md` 和 `RESEARCH_REPORT.md` 是前期调研存档，不影响运行。

## 隐私与安全

- 只在本机通过 UI Automation 读取前台微信会话的可见文本与控件矩形；**不注入微信、不读写微信数据库、不自动发送任何消息**。
- 渲染页只加载 `assets/` 下的本地文件；`bubble.html` 禁用了 HTML，并对 Markdown 图片语法做了文字化处理（不加载远程图片）。离线检查里实测页面请求全部是本地 `file://`。
- 需要注意：`logs/app.log` 会记录渲染请求的消息预览（前 24 个字符）与尺寸/模式等调试信息，`cache/*.png`、`shots/*.png` 会保存渲染后的气泡/纸卡图片。介意的话可随时删除 `cache/`、`logs/`、`shots/`，或退出程序后清理。
- 本地 `config.json` 只保存所选纸卡风格（`render_theme`），不含聊天内容，并已加入 `.gitignore`。
- 纸卡为了擦除原气泡，只会采集气泡/聊天背景附近的屏幕像素颜色，不额外读取聊天内容；`docs/screenshots/` 里的样张是离线渲染或测试消息生成，不包含个人聊天记录。
- 请仅在遵守微信软件许可与当地法律法规的前提下用于个人效率场景。

## 第三方组件

- [markdown-it](https://github.com/markdown-it/markdown-it)（MIT）— 页面端 Markdown 渲染
- [highlight.js](https://github.com/highlightjs/highlight.js)（BSD-3-Clause）— 代码语法高亮
- [KaTeX](https://github.com/KaTeX/KaTeX)（MIT）— 数学公式
- 许可证副本见 `assets/vendor/licenses/`
- Python 侧：uiautomation、Playwright、Pillow、pystray、markdown-it-py、numpy 等，均遵循各自的开源许可证。

## 许可证

本项目采用 [MIT License](LICENSE) 开源。
