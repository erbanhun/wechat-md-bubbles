# GitHub 调研清单：PC / Mac 微信聊天气泡 Markdown 渲染相关项目

> 调研时间（本机时钟）：2026-12-24。所有 star 数、`pushed_at` 均通过 GitHub API 实时查询核实。
> 结论先行：**GitHub 上没有完全对口的现成项目**——即开箱支持「在 Windows / Mac PC 微信原生聊天消息气泡里渲染 Markdown（粗体、代码块高亮、列表、表格、LaTeX）」的项目不存在。
> 但找到了**在原生 Qt 气泡上追加/修改富文本与自绘内容的直接先例**（尤其 `HaoyuJiangdasak/jev-wechat-native` 和 `MustangYM/SovietExtension`），以及可复用的 Markdown 渲染栈（QQNT Electron 插件）与跨版本地址定位工具。

---

## 一、最接近「改微信聊天气泡显示内容」的项目（按接近程度排序）

### 1. `HaoyuJiangdasak/jev-wechat-native` —— Windows 微信 4.1 Qt 原生气泡内追加文本卡片（最对口的技术底座）
- URL：https://github.com/HaoyuJiangdasak/jev-wechat-native
- 指标：~0 star（个人本地适配版），默认分支 `main`，最近 push `2026-09-26`；语言 Python + Frida JS + C/C++ 逆向脚本。上游判断内核为 `jev-chat/jev-chat-windows`（https://github.com/jev-chat/jev-chat-windows ，924★，OCR 读屏+悬浮辅助回复，本身**不改原生**气泡）。
- 平台/版本：Windows 10/11 x64，PC 微信 4.x（Qt5 MMUI）。`app/native_anchors.json` 当前适配 **4.1.15.13**（`dll_sha256 = 10f8e995453e2da46d4f2b5080cd6da1f13cc5147746adc119ceae38cb039de5`，`setText` RVA `0x1E80D40`）；静态数据流文档 `docs/QT-TEXT-DATAFLOW.md` 基于 **4.1.15.11**（`Weixin.dll` SHA-256 `7d056cf7fb834b5558d6646bfb4e0036aae93568e3f9a04cf1dfc5e79032bcac`，`setText` RVA 同为 `0x1E80D40`）。
- 它做了什么：不发消息、不写 DB，通过 **Frida 注入 `Weixin.exe`**，在对方文字消息气泡**内部把原生 `XTextView` 的文字改为「原文 + `\n\n` + 结构化分析文本」**，让微信原生 Qt 布局自动撑高气泡并跟随滚动，退出时全量恢复原文。已有托盘入口、哈希+函数序言字节 fail-closed 校验、43 项留底测试 / 11 项几何测试 / 19 项适配器测试（JS 测试全绿；README 说明 Python 调度测试有 11 项已知红）。
- 实现原理与关键原生结构（已核对源码与逆向文档）：
  - `Weixin.dll` 使用 **Qt 5.15.14 + 私有 MMUI Widgets 库**（QWidget 体系，**非 QML、非 CEF、无 DOM/CSS**）。
  - 类继承链：`mmui::ChatTextItemView → ChatBubbleReferItemView → ChatBubbleItemView → ChatItemView → XTableCell → QFReuseWidget → QFWidget → QWidget`；聊天列表 `mmui::XRecyclerTableView`。
  - 文字控件是 `mmui::XTextView`（`QWidget` 子类，有 `Q_PROPERTY` `Text`/`TextSize`/`AutoWrap`/`PreferTextWidth`），位于 `ChatTextItemView+0x508`（父容器 `+0x500` objectName `label_xvbox_view`），反向指针 `XTextView+0x410 == owner`；`owner+0x250` 是 shared source binding；`owner+0x378` 是 `ChatBubbleFrame*`（不是消息模型）。
  - 文字更新链：`ChatTextItemView+0x250` binding → `TextInterface vtable+0x28` 取 `QString` → `ChatTextItemView` 更新入口 `0x1BC6490(this, QString*)` → 普通分支调 `XTextView::setText` `0x1E80D40(XTextView*, QString*)`。
  - **重要线索：富文本分支**：`0x1BC6490` 除普通 QString 分支外**还有富文本分支，经过 `0x1E80CB0` 或 `XTextView` vtable `+0x180`**（文档注明只观察普通 setter 不保证覆盖所有富文本状态）。这意味着 MMUI 文本控件原生存在非纯文本的富文本路径，值得优先逆向验证能否直接喂 HTML/富文本。
  - `QString` 生命周期：`fromUtf8`（`0x27F80`）与析构（`0x14E0`）在 `Weixin.dll` 内部调用（不依赖导出符号）。
  - 会话键（conversation key）静态证据链：`binding+0x120` 内嵌 UIMessage（type 在 `+8`，正文 UTF-8 `std::string` 在 `+0xE0`，sender 在 `+0x10`，`+0x70` 字符串）与 `binding+0xD0` listener（vtable `0x95884E8`）的 `listener+0xA0` `std::string` 相等（程序自身的会话过滤谓词就是这么比较的）。`source vtable+0x20 → 0x5C41810` 判断是否自己发送。
  - 复用安全：缓存 key 必须带 `owner`/`binding`/正文指纹/`generation`，在 GUI 线程重验 `owner+0x508==label && label+0x410==owner`（Qt 的 `QTableView`/`QRecyclerTableView` 回收 cell 复用非常频繁，不校验会串气泡）。
  - 线程安全：注入后通过 Hook 主窗口 `WndProc` + `RegisterWindowMessageW`/`PostMessageW` 把文本修改投递到 GUI 线程执行。
- 跨版本重定位工具：`tools/resolve_anchors.py`、`tools/reanchor.py`、`tools/reanchor_vtables.py`、`tools/emit_adapter_anchors.py`，配 `tools/records/` 反汇编记录，改版本只需重新解 `native_anchors.json`。
- 缺什么：只把文本塞进原生纯文本 `setText`（没做粗体/代码块高亮/表格/LaTeX 排版，也没调用富文本分支）；绑定特定 `Weixin.dll` SHA-256。

### 2. `MustangYM/SovietExtension` —— Mac Apple Silicon 微信 4.x 原生气泡 `QPainter` 自绘（自绘路线最佳参考）
- URL：https://github.com/MustangYM/SovietExtension
- 指标：612★，MIT，pushed `2026-11-19`，Objective-C++，分支 `main`。
- 平台/版本：Mac Apple Silicon（ARM64）微信 **>4.0**，针对特定版本（如 4.1.11.23 / 4.1.10.53 / 4.2.0.17）的 Build 硬编码 RVA 表；Intel 不支持。注入方式：`insert_dylib` 注入 framework/dylib。
- 它做了什么：防撤回、多开、群成员角色角标、主题美化，以及 **`SovietExtension/SovietExtension/MessageTimestamp.mm` 在原生 Qt 聊天气泡 cell 的 paint 流程里用 `QPainter` 自绘逐条时间戳文字**。不碰 Markdown 排版。
- 可复用点（对想「自绘气泡内容」而非改 `setText` 的路线价值极高）：
  - Hook Qt widget 的事件/paint vtable 槽（`widgetEvent`、`paintSlotOffset`），在气泡绘制时构造 `QPainter`，调用 `QPainter::drawText`（参数带 `0x84` 对齐 flag）和 `qStringUTF8`/`qStringDestruct` 画自定义文本；`NativeLayout` 结构体集中管理 `messageTable`、`paintSlotOffset`、`painterConstruct` 等 RVA。
  - 从 widget 模型（`widget+0x230` → `+0x120`/`+0x130` 且校验 vtable==`messageTable`）拿到消息数据；遍历 Qt `QObjectPrivate` children 与 `metaObject()->isA("mmui::ContactHeadView")` 等定位头像与气泡几何。
  - 处理裁剪问题：在祖先 clip 之外会用挂到 `QNSView` 上的 `NSView` 画 `NSAttributedString` 并限制区域，避免画进会话列表或群资料面板。
  - 其他文件：`ModernThemeHook.mm` 做 Qt `paintBackground` 与 `QNSView` 的绘制 hook（毛玻璃背景/圆角头像等）。
- 借鉴意义：如果 `XTextView` 的富文本/HTML 分支不够用，可以仿照它在 Windows `Weixin.dll` 的 cell paint 回调里调用 Qt `QPainter` / `QTextDocument::drawContents`（或预渲染成图片后 `drawPixmap`）画出真正的 Markdown 富文本，**并 Hook 高度计算接口把气泡高度撑大到渲染高度**（高度自适应是这条路线最大的额外工作）。

### 3. `MustangYM/WeChatExtension-ForMac`、`sunnyyoung/WeChatTweak`、`TKkk-iOSer/WeChatPlugin-MacOS` —— 老牌 Mac 插件（均无 Markdown 气泡）
- https://github.com/MustangYM/WeChatExtension-ForMac ：22465★，MIT，pushed `2026-12-21`（近年维护状态有变动，核心适配停留在 Mac 微信 3.x），Objective-C。Mac 微信 3.x 插件（防撤回/多开/免扫码/功能开关），Objective-C runtime hook UI 类，**无聊天气泡 Markdown**。对理解 Mac 3.x Objective-C 视图结构有参考价值，Windows 不适用。
- https://github.com/sunnyyoung/WeChatTweak ：13830★，AGPL-3.0，Swift，pushed `2026-02-08`，CLI 二进制补丁工具（`wechattweak patch`），功能仅防撤回、禁更新、多开，**不改聊天气泡渲染**。
- https://github.com/TKkk-iOSer/WeChatPlugin-MacOS ：14277★，MIT，Objective-C，pushed `2024-06-09`（适配 Mac 微信 3.7.0，2023 年后基本停更），dylib 注入 + Method Swizzling，自动回复/防撤回/多开/免认证等，**无气泡富文本 Markdown**。

### 4. `zetaloop/BetterWX`（BetterWX v2）—— Windows/macOS 微信 4.x 静态补丁框架（有 MMUI ViewModel 与 QRC 资源定位能力）
- URL：https://github.com/zetaloop/BetterWX
- 指标：1411★，Unlicense，Rust，pushed `2026-12-02`，支持 Windows 与 macOS，已跟进至约 **微信 4.2.1**。
- 它做了什么：直接对 `Weixin.dll`（Windows PE / macOS Mach-O）做离线二进制补丁 + QRC 资源表改写。功能：自动登录、防撤回、多开共存、系统通知（Windows 含 `src/notify/bootstrap.rs` 通知辅助 DLL 注入）、时间格式、**逐条显示时间**、图片查看器、表情复制图片、防文件过期、**开启/增强无障碍 UIA（`src/uia.rs`）**等。**没有 Markdown 气泡渲染**。
- 可复用点：
  - **跨版本函数定位**：利用 `Weixin.dll` 内嵌 `xlog` 日志里的源文件名（如 `"chat_message_viewmodel.cc"`）和函数名定位 `mmui::ChatMessageViewModel::OnMessageLoaded` / `OnOlderPageMessageLoaded` / `OnNewerPageMessageLoaded` / `AddNormalMessage` / `TryAddFriendMessage`（见 `src/timestamps.rs`）。「逐条显示时间」就是把消息时间间隔判断 `cmp reg, 301`（秒）原位改成 `cmp reg, 0`，让微信自己为每条消息生成原生时间行。
  - 说明微信 4.x 消息列表项的生成在 `mmui::ChatMessageViewModel`（ViewModel 层）驱动，适合做「插入自定义消息行/卡片」的研究；`src/qrc.rs` 可改 Qt QRC 资源（图标/主题等），但改不了气泡排版逻辑本身。

### 5. `Ikaleio/LiteLoaderQQNT-Markdown` —— QQNT 聊天气泡 Markdown 渲染插件（气泡渲染效果最完整的现成代码，但宿主是 QQ Electron）
- URL：https://github.com/Ikaleio/LiteLoaderQQNT-Markdown
- 指标：147★，WTFPL，分支 `v4`，pushed `2024-10-22`（最近半年未大动，但代码完整可用），JS/TS + React。另有早期分支/衍生 `Flysoft-Studio/QQNTim-Plugin-Markdown`（https://github.com/Flysoft-Studio/QQNTim-Plugin-Markdown ，2★，2023-07）、`MoeSnowyFox/LiteLoaderQQNT-Better-Markdown-it`（0★）。
- 它做了什么：在 QQNT（Electron/Chromium + React）聊天窗口**真实渲染气泡内 Markdown**：粗斜体、列表、引用、行内/块级代码与 highlight.js 语法高亮（带复制按钮）、LaTeX 行内/块级公式（KaTeX，`markdown-it-katex`）、HTML；提供「查看原文」按钮、链接 `openExternal` 跳转确认、自定义 CSS 主题。表格走 markdown-it 默认 HTML `<table>` + CSS（无专门表格增强组件）。
- 实现原理（对微信若采用 WebView/悬浮层路线 100% 可搬）：
  - 渲染进程注入 JS，`MutationObserver`（50ms 防抖）监听 `document.body`，查找 `.message-content` 节点，用 `markdown-rendered` class 防重复渲染。
  - `src/render/msgpiece_processor.tsx` 按片段处理 QQ 富媒体片段（文本 span、表情、图片）再交给 `markdown-it`（`src/lib/markdown-it.js`）解析，生成的 DOM 替换原 span；资源包括 `markdown.css`、`katex.css`、`hljs-*.css`；`src/components/code_block.jsx` 画代码块工具栏。
- 对微信的借鉴边界：**微信 PC 4.x 原生聊天列表是 Qt Widgets 而不是 Chromium DOM**，所以它的 DOM 替换代码不能直接用在 PC 微信原生窗口；但它的 **Markdown→HTML 解析配置 + KaTeX + highlight.js + CSS** 可以直接用在「悬浮 WebView 层 / 独立气泡预览窗 / 本地库气泡渲染」方案中（需加 DOMPurify 防 XSS）。NapCat/QQ 机器人圈（如 `AQiaoYo/napcat-plugin-puppeteer`，https://github.com/AQiaoYo/napcat-plugin-puppeteer ）则是把 Markdown 用 Puppeteer 渲染成图片发给对方，属于改发送内容不改本地气泡。

### 6. `mengyunqwq/wechat-hook` 与 `aixed/WeChat-Hook` —— Windows 4.x 消息层 Hook（只解决收发/DB，不改气泡绘制）
- https://github.com/aixed/WeChat-Hook ：2286★，C++，pushed `2026-12-15`，**无 LICENSE（默认保留所有权利）**。支持 PC 微信 3.9.10.16 与 4.1.10.27，`version.dll` 代理注入，提供本地 HTTP 接口收发消息、查库；`src/wx_send.cpp` 构造 type=1 文本消息（4.1.10.27 偏移如 `txt_message_ctr=0x6B2C30`、`send_message=0x1677A30`）调内部发消息函数。只发纯文本，**不渲染气泡 Markdown**。
- https://github.com/mengyunqwq/wechat-hook ：7★，C++ MinHook，pushed `2026-11-15`，衍生自 aixed（README 明确声明无再分发授权，仅供学习）。针对 **4.1.10.27 x64**。README 里的「真语音气泡（type 34）」指发送原生语音消息，不是修改气泡 UI。
  - 可借鉴：`include/offset_patterns.h` + `src/offset_resolver.cpp` 有运行时特征码扫描解析 `Weixin.dll` 偏移的框架；`docs/reverse-notes.md` 有逆向与崩溃分析记录（如绕过 sqlite 锁导致崩溃的教训）。`mengyunqwq/wechat-bot`（https://github.com/mengyunqwq/wechat-bot ，59★）是架在其上的 AI 机器人。

### 7. `EEEEhex/RevokeHook` —— 本地 DB 写消息路线参考（插入撤回提示到本地库）
- URL：https://github.com/EEEEhex/RevokeHook （4.x 分支配置见仓库内 Config2.json / Config3.json，支持 4.1.1–4.1.10.x 多个版本区间）。
- 它做了什么：防撤回，并在本地数据库插入「撤回了一条消息」类提示；研究笔记指出该路线通过 `.rdata` 加密字符串 → `.text` LEA 引用 → `.pdata` 异常表函数边界搜索 `CoAddMessageToDB` 等内部函数偏移。
- 借鉴与局限：证明「本地伪造一条 type=1 文本记录入库」在 4.x 可行（`HaoyuJiangdasak/jev-wechat-native` 的 `research/WINDOWS4-LOCAL-INSERT-LEADS.md` 专门比较过这条路线）。但微信文本消息原生按纯文本绘制，**本地插入 Markdown 字符串只会显示为纯文本符号**；且作者笔记提到本地撤回提示有「不会实时刷新、需重进会话才显示」的已知问题，不适合需要即时渲染气泡的方案。

### 8. 移动端气泡美化/卡片注入参考（换皮为主，原理可借，代码不可直接用）
- `Blankeer/MDWechat`（https://github.com/Blankeer/MDWechat ，954★，GPL-3.0，分支 `v3.0`，最后 push 2019-05-04，README 说明微信 8.0.27 后气泡更改失效）：老牌 Xposed 微信 Material 主题模块，自定义气泡背景/颜色/字体。是「换气泡皮肤」，不做 Markdown 富文本。
- `dostume/wcx`（https://github.com/dostume/wcx ，8★）：安卓微信美化模块，文档 `docs/features/beautify/custom-message-bubbles.md` 支持自定义气泡文字颜色/背景色与 `.9.png` 九宫格背景图（`left_bubble.9.png`/`right_bubble.9.png`），不改文字排版引擎。其他 LSPosed 气泡模块（如 NewMiko `im.mingxi.miko`、EytleBB/wxglass https://github.com/EytleBB/wxglass ）同理只替换 `.9` 背景资源。
- `E1Byte/wechat-jev-android`（https://github.com/E1Byte/wechat-jev-android ，12★，MIT，pushed `2026-09-27`）：安卓 LSPosed 模块，在对方气泡下方本地注入仿引用卡片 View（`hook/ChatInjector.kt`、`hook/QuoteCardBuilder.kt`、`hook/WeChatHook.kt`），只读不发、不写库——与 PC 端 `jev-wechat-native` 思路同源。
- iOS 越狱模块（如 `Nisaka520/JevIntent` 使用 FkWeChat 插件长按消息弹本地提示，https://github.com/Nisaka520/JevIntent ，73★）：弹窗提示而非气泡内渲染。

### 9. 公众号排版与小程序 Markdown（一句话带过，非 PC 聊天气泡，均不符合目标）
- `doocs/md`（https://github.com/doocs/md ，13668★）、`mdnice`、`wechat-formatter` 等只是把 Markdown 转成带内联样式的 HTML 粘贴进**微信公众号后台编辑器**，与 PC 客户端聊天消息气泡无关（其 Markdown 解析器本身无特殊壁垒，不必为此引用）。
- `icindy/wxParse`（7694★）、`TooBug/wemark`（1310★）是**微信小程序**内渲染 Markdown 的组件，与 PC 微信 Qt 客户端无关。

---

## 二、横向对比：为什么现成方案不能直接「拼出来」

| 方案路线 | 现成可借鉴项目 | 能直接复用的部分 | 缺口 / 风险 |
| --- | --- | --- | --- |
| A. 改原生 `XTextView` 走富文本分支 | `jev-wechat-native`（含 `docs/QT-TEXT-DATAFLOW.md`） | Frida 注入、QString ABI、GUI 线程投递、`ChatTextItemView`/`XTextView` 布局偏移、跨版本重定位脚本 | `XTextView` 富文本分支（`0x1E80CB0` / vtable `+0x180`）具体接收什么结构（HTML 字符串？`QTextDocument*`？自定义 span list？）尚未公开验证；版本升级需重解锚点 |
| B. Qt paint 自绘 + 撑高气泡 | `MustangYM/SovietExtension`（Mac `MessageTimestamp.mm`）、`BetterWX`（MMUI 类名与 xlog 定位） | Qt `QPainter`/`QTextDocument` 绘制 hook 思路、气泡 cell 模型与几何定位 | Windows `Weixin.dll` 中 paint/高度计算（`sizeHint`）函数偏移需自行逆向；Markdown→QTextDocument HTML 可转换（代码高亮/KaTeX 需自绘图片或 `QTextDocument` 样式） |
| C. 外挂透明/悬浮 WebView 覆盖气泡区 | `Ikaleio/LiteLoaderQQNT-Markdown`（Markdown 渲染栈）、`jev-wechat-native`（`native_geometry.js` 几何计算） | 完整的 markdown-it + KaTeX + highlight.js 渲染管线与 CSS | 滚动/切换会话/窗口缩放时悬浮层与气泡对齐复杂，体验不如原生；需处理点击、选中和遮挡 |
| D. 只发图 / 机器人侧转换 | QQNT puppeteer 图片渲染类项目 | 无客户端修改风险 | 只美化「自己发出去」的消息，对方或本机收到的历史消息气泡不变，不符合「本机聊天气泡渲染」 |

---

## 三、重点补充：目标版本为微信 3.9.5.81（Windows）时的专门证据与可复用资产

> **平台分界（极其重要）**：`3.9.5.81` 属于 **微信 3.9.x 旧架构**：进程 `WeChat.exe`、主模块 **`WeChatWin.dll`**，界面用 **Duilib（自绘 C++ 界面库，XML 布局）**，不是 4.x 的 Qt MMUI（`Weixin.exe`/`Weixin.dll`/`ChatTextItemView`）。因此第一节里 4.x 的 `QWidget`/`QString`/`setText` 方法**不能照搬到 3.9.5.81**；3.9.5.81 要用下面的 Duilib XML / `WeChatWin.dll` 路线，或者外挂覆盖层路线。

### 1. 3.9.x Duilib 界面 XML 资源解密与运行时替换（最贴近 3.9.5.81 原生气泡改造的证据链）
- **相关仓库/资料**：
  - `KongKong20/WeChatPCHook`（https://github.com/KongKong20/WeChatPCHook ，892★，MIT，最后 push 2020-07-06，x86 C++）：早期 Hook `CDialogBuilder::Create`/`LoadFromMem` 后 `MultiByteToWideChar` 位置 dump Duilib XML（当时偏移针对 2.8/3.0，不兼容 3.9.5.81，但原理一致）。
  - 腾讯 TIMSDK 同源 Duilib 源码：`https://github.com/tencentyun/TIMSDK/tree/master/cross-platform/Windows/IMApp/Basic/duilib`（用于查 `CMarkup::LoadFromMem` / `CDialogBuilder` / `WindowImplBase` 的源码逻辑与属性名如 `linkhoverfontcolor`）。
  - 完整逆向文章（非独立 GitHub 项目，含可运行 Frida 脚本与加解密 C++ 代码）：
    - CSDN `For_John`《微信界面逆向分析》：https://blog.csdn.net/For_John/article/details/129532612 （对应 3.9.0.28 x86，与看雪 `https://bbs.kanxue.com/thread-276479.htm` 同源研究）
    - CSDN / 博客园 Dump Duilib XML：https://blog.csdn.net/weixin_42194433/article/details/106059523 、https://www.cnblogs.com/wwgk/p/12870690.html
    - 深色模式与 XML 颜色属性定位（被看雪验证码挡住全文，只有摘要可用）：https://bbs.kanxue.com/thread-282584.htm 、https://bbs.kanxue.com/thread-286442.htm
- **核心机制**：
  - 界面 XML 打包在 **`WeChatResource.dll`**（部分资源在 `WeUIResource.dll`）的 **`wxz`** 类型资源中。
  - 每个 XML 压缩块以字节 **`1B FF`** 开头 → **逐字节 XOR `0x63`**（作者还原出微信内部是 SSE `_mm_xor_si128` 实现）→ **标准 zlib 流（`78 9C`）inflate 解压**。重打包就是 `zlib compress` → `XOR 0x63` → 加 `1B FF` 头。
  - 加载链：`WindowImplBase::OnCreate`（字符串 `"Duilib"`、`"加载资源文件失败"` 定位）→ `CDialogBuilder::Create` → `stream2xmlbuf`（读资源+XOR+zlib 解压出 XML 明文缓冲区，参数里有 XML 文件名）→ `CMarkup::LoadFromMem` → `MultiByteToWideChar` 转 UTF-16。
  - **内存改 XML 而不改磁盘资源包**：Hook `stream2xmlbuf` 返回处（或 `LoadFromMem` 调用前），拿到已解密的 XML 明文缓冲区（作者 3.9.0.28 的 Frida 示例在入口读 `ptr(this.context.esp).readPointer().readUtf16String()` 拿文件名、`ptr(ptr(this.context.eax).add(0x3)).readByteArray(this.context.eax.add(0x2004).readU32() - 0x3)` 读内容），可以在此导出全部 XML 研究聊天气泡布局结构；若在内存里替换该缓冲区内容（注意跨版本长度/字符串分配），就能让 Duilib 按修改后的 XML 创建控件。3.9.5.81 是 **x64**，RVA `0x1C9D5C3` 只对 3.9.0.28 x86 有效，参数寄存器为 `RCX/RDX`，必须重找 `stream2xmlbuf`。
- **能做到与不能做到**：改 XML 能改气泡背景、颜色、边距、字体属性、控件排布；但原生 `CTextUI`/`CRichEditUI` 只按普通文本/简单内联样式绘制，**没有原生 Markdown 解析器**。要实现 Markdown 仍需在 XML 骨架基础上叠加自定义绘制（如改文字内容或自绘）或外挂渲染。

### 2. 防撤回 / 撤回提示类补丁在 3.9.5.81 上的实际边界（对气泡原生条目机制的侧面印证）
- `huiyadanli/RevokeMsgPatcher`（https://github.com/huiyadanli/RevokeMsgPatcher ，GitHub 知名防撤回补丁，`.NET Framework`，C#）：
  - 对 3.9.x `WeChatWin.dll` 采用**在线更新的特征码匹配**（非写死版本号），官方 wiki 说明 2.8.0.112 到最新版都支持防撤回与多开，故 3.9.5.81 的防撤回可用。
  - **但对 3.9.5.81 默认不带原位撤回提示**：wiki 明确写「`3.3.5.15` 版本后暂时不支持显示撤回提示」（例外只有 `3.7.0.0 ~ 3.7.6.0` 可选“防撤回带提示(新)”，以及 release 更新里从 **`3.9.9.43`** 起恢复支持部分版本带提示）。在 3.9.5.81 上默认效果是撤回后**在聊天最下方追加一条“xxx 撤回了一条消息”文本**，而**不是**在原气泡位置显示提示。
  - 这印证了一个底层事实：**PC 微信的“撤回提示气泡”是服务端下发的独立 `sysmsg type="revokemsg"` 条目**，不是把原消息气泡文字换掉。
- `aakk007/wechat-antirevoke`（https://github.com/aakk007/wechat-antirevoke ，Python 特征码/代码洞内存补丁工具，主针对 4.x `Weixin.dll`，思路与踩坑可借鉴）：
  - **§9.2 实测教训：Hook 消息中间层字段赋值（如 `std::string::operator=`）写自造文字，UI 界面根本不显示改动内容**——「界面显示的是从消息列表/数据库来的内容，不是这个中间字段。要改显示只能改条目，不是改字段。」
  - MSVC `std::string` ABI：`+0x10` 是 `size`，`+0x18` 是 `capacity`（不可混用），`<16` 内联、否则 `+0` 堆指针；`operator=` 是移动语义会偷走指针并在析构时 free，**喂给它的缓冲区必须用目标进程自己的 malloc 分配**，不能指向只读常量区（否则堆损坏 `0xC0000374`）。
  - x64 注入 shellcode 注意：微信自身会置方向标志 `DF=1`，用 `rep movsb` 前必须 `cld` 并用 `pushfq/popfq` 恢复；保持 16 字节栈对齐；`call` 替换不要写成错误 `jmp`/`ret` 破坏返回栈。
  - 提供 `src/pe.py`、特征码正则、`.pdata` 函数边界解析、扫描 `.text` 内 `cc{96,}` 代码洞、`--mem` 内存补丁/PySide6 GUI 等成熟代码可复用。
- `MiniMangosteen/WeChatRevMsg`（https://github.com/MiniMangosteen/WeChatRevMsg ，0★，最后更新 2024-02-28）：只发 README 和截图的闭源插件，宣称适配 3.9.8.15 / 3.9.9.43 带提示，**不适配 3.9.5.81、无源码不可借鉴**。
- 支持 `3.9.5.81` 的 Hook 框架（`miloira/wxhook` 423★ https://github.com/miloira/wxhook 、`lyx102/WeChatHook` 304★ https://github.com/lyx102/WeChatHook 、`Wenboo333/wxhookapi` 17★、`aixed/WeChat-Hook` 仅 3.9.10.16/4.1.10.27）：全部只做收发消息/查库/机器人接口，**没有任何聊天气泡 UI 绘制或 Markdown 渲染模块**。

### 3. 3.9.x / 4.x 通用的「读屏/取坐标 + 悬浮层覆盖气泡」现成开源项目（不注入也能做美化显示层）
- **重要证伪（来自 `jev-chat/jev-chat-windows` 的 `probe/` 实测）**：微信聊天消息区画布类名是 **`MMUIRenderSubWindowHW`**（自绘合成画布），**UIA（UIAutomation / LegacyIAccessible）树只有 2 个节点、没有控件树和文字**。所以**「靠 Windows 辅助功能/UIA 树读取气泡文本和坐标」在 PC 微信走不通**——只能走 **WGC 截图 + OCR**（或 Hook 内部模型/绘制函数）。
- 可直接复用的 OCR / 定位库：
  - **`ZGGSONG/WeChatOcr`**（https://github.com/ZGGSONG/WeChatOcr ，223★，C#，MIT/学习声明，pushed 2026-06-28，NuGet 包 `WeChatOcr`）：直接调用本机已安装微信自带的 `WeChatOCR.exe` 离线 OCR 引擎（无需登录微信、无需联网、中文识别质量高），返回 `result.OcrResult.SingleResult`，每项有 `SingleStrUtf8` 文字和 `Left/Top/Right/Bottom` 精确像素坐标（正是按气泡文字行定位覆盖框所需！）。Windows 3.9.5.81 与 4.x 都可借用其本机 OCR 能力。
  - `STranslate/STranslate`（https://github.com/STranslate/STranslate ，WPF 划词翻译，有 `src/Plugins/STranslate.Plugin.Ocr.WeChatBuiltIn` 插件专门封装 `WeChatOcr` 并演示如何由 `Left/Top/Right/Bottom` 组装文本框区域）。本身不渲染 Markdown 气泡。
  - `RapidOCR`（RapidAI/RapidOCR）+ `jev-chat/jev-chat-windows`（https://github.com/jev-chat/jev-chat-windows ，924★，MIT）：WGC 窗口截图（**被遮挡也能截**、GPU 合成画布也能截；Win10 有去不掉的系统黄框，Win11 无黄框；窗口最小化不渲染无法截）+ RapidOCR（按气泡颜色分 me/her、过滤灰字引用/时间戳/发言人名、滚动去重）+ PySide6 置顶悬浮窗（`app/overlay.py`）。其 `app/capture.py`、`app/ocr.py` 可直接复用做 3.9.5.81 聊天气泡文字与位置的采集层。注意 Python 必须 3.10–3.12（`rapidocr` 1.4.x 不支持 3.13），WGC 也可用 `PrintWindow(PW_RENDERFULLCONTENT)` 尝试替代（作者未验证）。
- 开源「原位覆盖翻译」项目（把识别到的原文位置用色块/修补背景盖住再画新文本，与「在气泡原位置覆盖渲染后的 Markdown」结构同构）：
  - `Hon-Lu/OverTranslate`（https://github.com/Hon-Lu/OverTranslate ，547★，C# WPF `net8.0-windows10.0.26100.0`，MIT，pushed 2026-12-22）：实时覆盖原文模式，用 `RapidOcrNet` + `OnnxRuntime.DirectML`（GPU 加速 OCR）。最有价值的是它的**背景抹除/修补模块**（`src/OverTranslate/Services/Realtime/Background/` 下 `CpuHoleRepair`/`CpuTextMask`/`PatternFill`/`SeamBlend` 等）和气泡尺寸/贴合计算（`CaptureBubbleBackdrop.cs`、`OverlayBubbleHeight.cs`、`OverlayPlacement.cs`），专门解决「盖掉原文又不留残影、背景纹理融合」的问题。无 Markdown 解析（只画纯文本），需自接渲染器。
  - `baoxin1100/TranslatorX`（https://github.com/baoxin1100/TranslatorX ，83★，Python 3.12 PySide6，pushed 2026-09-17）：WGC 抓窗口（失败回退 Qt 截图）+ PP-OCRv5（`onnxocr`/OpenVINO），每 ~900ms 一轮，译文层鼠标穿透，支持把译文画在**原文下方或右侧**而不完全遮死原文，空 OCR 帧保留上一帧减少闪烁。适合借鉴「气泡下方附加卡片」或「非完全遮盖式叠加」交互。
  - `CH-DONG77/FloatTranslate`（https://github.com/CH-DONG77/FloatTranslate ，2★，Python，MIT）：用 `transparentcolor` 做鼠标穿透透明洞、`mss` 截图穿透自身悬浮窗拿到下层画面（解决悬浮窗盖住目标导致截图递归包含自己的经典坑），OCR 用 Windows 自带 `Windows.Media.Ocr`，内容哈希不变不重翻 + 缓存译文。规模小但「透明洞+截图自穿透」技巧实用。
  - `pot-app/pot-desktop`（约 19.2k★，Tauri）与 `HIllya51/LunaTranslator`（14.8k★，https://github.com/HIllya51/LunaTranslator ）：后者的渲染层支持 Qt `QTextBrowser` 富文本与 WebView（`src/LunaTranslator/gui/rendertext/webview.py` + `github-markdown-css/template.html` 通过 JS 注入正文和 CSS、支持透明背景），可参考做带 CSS 的悬浮 Markdown 卡片。

### 4. 轻量公式/Markdown 前端组件补充（用于悬浮层或 WebView 渲染 Markdown）
- `LilycleHeart/qqnt-liuli-theme`（https://github.com/LilycleHeart/qqnt-liuli-theme ，344★，QQNT 主题插件）：`renderer/markdown.js` 与 `renderer/latex.js`——后者是**纯 JS 手写轻量 TeX→MathML 转换器**，不依赖整套 KaTeX 字体文件，非常适合嵌入轻量悬浮 WebView 或定制气泡页面。
- `Ikaleio/LiteLoaderQQNT-Markdown`（147★，完整 markdown-it + KaTeX + highlight.js + DOMPurify）与移动端 `WeKit` 文档（Android LSPosed 模块，文档提到支持「微信原生 / markdown-rs + Html / Markwon」三种引擎渲染 Markdown 气泡，https://docs.wekit.ujhhgtg.dev/features/chat/markdown-rendering 抓取超时未核实全文；模块发布仓 `Xposed-Modules-Repo/com.fkzhang.wechatxposed` 1767★ 仅作存在性参考）——说明「在原生 IM 气泡里做 Markdown 渲染」目前主要在 Android Xposed 生态有实现，Windows 微信客户端侧没有。

### 5. 结论（针对 Windows 微信 3.9.5.81 落地）
- **仍然没有现成项目能直接在 Windows PC 微信（含 3.9.5.81）聊天气泡里渲染 Markdown**。
- 若坚持 **3.9.5.81 原生改造**，GitHub 上没有可直接搬的气泡 Markdown 代码；能借鉴的是：
  1. `For_John`/`KongKong20/WeChatPCHook` 的 Duilib XML 解密（`1B FF` + XOR `0x63` + zlib）与 `stream2xmlbuf`/`LoadFromMem` Hook 方法（拿/改气泡 XML 骨架）；
  2. `RevokeMsgPatcher` / `wechat-antirevoke` 的特征码定位与内存补丁工程方法（注意 `wechat-antirevoke` 实测证明改中间消息字段字符串不会改变气泡显示，必须改 UI 层/条目层）；
  3. 自绘 `GDI`/Duilib `CRenderEngine` 层或渲染成位图贴入（Markdown→HTML/位图可由 `markdown-it`+headless Chromium 或 Skia/Qt 完成），但气泡高度计算与选择复制需要大量自研。
- 若目标是**「在本机屏幕上让聊天气泡区域显示美化后的 Markdown」**而非改动原生气泡绘制管线，**3.9.5.81 最省力且最不易崩/不易被封的现成组合**是：
  - `jev-chat/jev-chat-windows` 的 WGC 截图 + `RapidOCR`（或 `ZGGSONG/WeChatOcr` 本机微信 OCR 拿文字行精确 bbox）做气泡文字与坐标定位；
  - 参考 `OverTranslate`/`TranslatorX` 的背景遮盖与贴合逻辑，在气泡原位置（或气泡下方）挂鼠标穿透的 WebView2/PySide6 层；
  - 用 `Ikaleio/LiteLoaderQQNT-Markdown` 的 `markdown-it + KaTeX + highlight.js + github-markdown-css`（或 `qqnt-liuli-theme` 的轻量 TeX→MathML）渲染真正的粗体、代码高亮、列表、表格、LaTeX。
