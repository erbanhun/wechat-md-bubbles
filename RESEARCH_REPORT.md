# PC 微信聊天气泡 Markdown 渲染：双路调研汇总报告

> 调研时间：2026-12-24（Asia/Shanghai，本机时钟）
> 对象环境（本机实测）：Windows 经典微信 **3.9.5.81（x64）**，`D:\Program Files\Tencent\WeChat\WeChat.exe` + `D:\Program Files\Tencent\WeChat\[3.9.5.81]\WeChatWin.dll`（未安装 4.x `Weixin.exe`）。
> 子报告：
> - 路线与软件原理详报：[notes_approach.md](E:\weixin_md_render\notes_approach.md)
> - GitHub 项目清单详报：[notes_github.md](E:\weixin_md_render\notes_github.md)

---

## 0. 一页结论（TL;DR）

1. **GitHub 上没有现成的「PC 微信原生聊天气泡 Markdown 渲染」开源项目可直接拿来用。** 最接近的原生改气泡项目要么只支持微信 4.x（Qt），要么只支持 Mac/安卓；对 3.9.5.81（DuiLib/Skia）原生改造，没有任何可直接搬用的代码。
2. **你的 3.9.5.81 和 4.x 是两套完全不同的 UI 架构：**
   - **3.9.5.81**：`WeChat.exe` + `WeChatWin.dll`（65MB，导出表只有 17 个函数，零 UI 导出），自研改版 DuiLib（`weui`），windowless 控件，文字用 DirectWrite + Skia 自绘。气泡文本控件是自绘的 `weui::CTextViewUI`（不是 `CRichEdit`），**没有任何 Qt、没有 DOM、没有 CSS**。
   - **4.x**：`Weixin.exe` + `Weixin.dll` + Qt 5.15 `mmui` 自绘控件。网上多数「改气泡文字」的文章/脚本针对 4.x 或旧版 32 位微信，**不能直接用于你的 3.9.5.81**。
3. **微信官方普通气泡就是不支持 Markdown**（普通文本协议 type=1 只发纯文本）。官方只有三个受限特例且都不是普通聊天气泡：ClawBot 单聊 Markdown、PC 4.1.12 内测「笔记」、`.md` 文件点开预览（灰度中）。
4. **「富文本粘贴进输入框再发送」做不到富文本气泡**：输入框 `MMRichEdit` 粘贴 HTML 时本地看着有粗体/颜色，一旦发送只打包纯文本，自己和对方收到的仍是纯文本（图片则拆成单独图片消息）。
5. **按「方便、容易、易维护」排序，强烈推荐外挂非注入路线**（不注入微信进程、不改内存、不改 DLL）：
   - **第一步（自用首选，2–5 天 MVP）**：外挂工具读取屏幕上的气泡原文与坐标，在聊天窗右侧/悬浮窗里用 WebView2 渲染 Markdown 卡片（路线 2B）。
   - **第二步（进阶贴近原生）**：在跑通后把渲染好的卡片直接盖在原气泡位置（同色圆角底遮盖原文 + 鼠标穿透，路线 2A）。
   - **配套能力（让对方也能看到）**：把 Markdown 渲染成 2x 高清图片一键发给当前聊天（路线 4）。**任何只改本地的方案（包括原生 Hook 自绘）都只有你自己看得见，对方屏幕不会变。**
   - **不推荐路线 1（DLL 注入 Hook 气泡绘制）**：按人月计的逆向工作量、每次小版本升级易崩、有 `VerifyDllReport` 与封号风险。

---

## 1. 本机 3.9.5.81 的底层事实（二进制与运行时只读实测）

### 1.1 二进制架构硬证据
| 检查项 | 实测结果 | 含义 |
|---|---|---|
| Qt / `mmui` 痕迹 | `QWidget`、`QPainter`、`QTextDocument`、`mmui::` 字符串全部为 **0**；无 Qt DLL 导入 | 3.9.5.81 不是 Qt，网上 4.x 的 `XTextView::setText` 方案完全不适用 |
| 框架与绘制 | `DuiLib` 字符串 605 处、`weui::` 58 处；Skia `SkCanvas`/`drawTextBlob` + DirectWrite `DWriteCreateFactory` | 气泡走自研 DuiLib + Skia 自绘管线，不是原生 Win32 控件，也不是浏览器 DOM |
| 文本气泡类 | `weui::CTextViewUI`（虚函数 `Draw`、`MakeTextLayout`）、`ChatMsgTextItem`、`CBubbleFrameUI` | 原生只支持客户端切好的少量 Piece：链接、`@`、搜索高亮、`[表情]`；没有 HTML/Markdown 入口 |
| 布局资源 | `chat\ChatTxtBubbleLeft.xml` 等 205 个 XML 路径；打包在 `WeChatResource.dll` 私有 `WXZ` 资源（魔数 `zxiw1000`） | 气泡 XML 皮肤被私有压缩封装；即便解开改了 XML，也只能改字体/颜色/边距骨架，没有 Markdown 解析器 |
| 反篡改 | 导出表仅 17 个符号（含 `VerifyDllReport`），存在非标准节 `..*f`（约 4.9MB） | Hook 内部绘制只能靠 IDA 反查 RTTI + 字节特征码，升级必漂、且有完整性校验/风控风险 |
| 消息库/接口项目 | WeChatFerry（已归档，末版适配 3.9.12.51）、wxhelper（适配 3.9.5.81 x64，HTTP 19088，README 警告封号） | 它们只能收发消息/查库，**全部没有气泡 UI 渲染接口**；拿文本也不必走注入 |

### 1.2 本机「读气泡文字与坐标」无障碍实测（重要补充与纠偏）
我们直接在运行中的本机微信（HWND `3018266`，可见，未注入未点击）做了只读检查：

- **纯 UIA（.NET `UIAutomationClient`）**：对 `WeChatMainWndForPC` 做 `FindAll(Descendants)` 和 `RawViewWalker` 只返回 1 个子节点 `popupshadow`（Win32 `EnumChildWindows` 也为 0，确认是 windowless 单窗口绘制）。
- **MSAA（`oleacc.dll!AccessibleObjectFromWindow(OBJID_CLIENT)`）**：返回非零句柄（`LRESULT=49364`），`accName='微信'`，往下读到了完整的「导航（10 个子项）/ 会话 / 聊天区」三分支结构——这与 `wxauto` 源码里 `NavigationBox, SessionBox, ChatBox` 的结构完全对应。
- **`wxauto` 的实际读法（已核对源码）**：
  - `wxauto.py`：`MainControl1 = [i for i in self.UiaAPI.GetChildren() if not i.ClassName][0]`，`self.C_MsgList = self.ChatBox.ListControl(Name='消息')`，遍历 `ListItemControl`，用 `item.Name` 取原文、`item.BoundingRectangle` 取屏幕矩形，用头像 `ButtonControl` 的左右位置区分自己/好友。独立聊天窗口为 `ClassName='ChatWnd'`。
  - 它内置的 `uiautomation.py` 用的是 `IUIAutomation.RawViewWalker` + `GetFirstChildControl`/`GetNextSiblingControl` 逐级遍历（不是一次性 `FindAll`），而且对 MSAA 桥接树有特定访问路径。
- **给落地的实操结论**：
  - 气泡的 MSAA 无障碍数据在本机 3.9.5.81 上**确实存在**（「导航」「会话/聊天分支」都能读到）；
  - 但**不要想当然以为 .NET 一句 `FindAll(ListControl)` 就能拿到消息列表**——落地第一步应先花 10 分钟用 Python `uiautomation`（wxauto 同款）或 MSAA COM `AccessibleChildren` 写一个最小读取脚本，确认本机消息列表能稳定返回 `Name` 和 `BoundingRectangle`（必要时测试开启屏幕阅读器标志 `SPI_SETSCREENREADER` 后的表现）；
  - **OCR 兜底方案必须留好接口**：用 WGC 截图 + 本机自带的 `WeChatOCR.exe`（经 `ZGGSONG/WeChatOcr` 调用可返回每行精确像素 bbox），万一 MSAA/UIA 拿不到气泡级矩形，OCR 路线也能把文字和坐标找回来。

---

## 2. 路线对比（「软件/怎么做」这一路的结论）

| 维度 | 路线 1：注入 Hook 改原生自绘 | 路线 2B：外挂侧边/悬浮 Markdown 面板 | 路线 2A：外挂气泡原位覆盖 | 路线 3：富文本粘贴发送 | 路线 4：渲染成图片/`.md` 外发 |
|---|---|---|---|---|---|
| 谁能看到 | 仅本机 | 仅本机 | 仅本机 | **双方仍是纯文本** | **对方也能直接看到**（图片；`.md` 需对方有预览灰度并点开） |
| 原理 | x64 DLL 注入，Hook `CTextViewUI::MakeTextLayout`/`Draw` 等未导出内部函数 | 外部进程 UIA/MSAA 读原文+坐标（OCR 兜底），WebView2 渲染面板 | 同 2B，用气泡同色圆角背景 + HTML 盖住原文字 | 粘贴 `HTML Format`/`RTF` 到 `MMRichEdit` 后发送 | Edge headless / Playwright 渲染 HTML 截 2x 图，用图片消息发送 |
| 开发周期 | **数月**（按月计） | **2–5 天 MVP** | 在 2B 基础上 **+1–2 周**（遮罩、滚动同步、穿透） | 几小时（但达不到目标） | **几小时–1 天** |
| 升级存活率 | 极低（字节特征每版都变，崩的是微信主进程） | 很高（不碰内部偏移；3.9.x 间极稳） | 较高（多一层屏幕几何同步逻辑） | 高，但无效 | 极高（图片协议永不过时） |
| 风控/稳定性 | **高**（注入、`VerifyDllReport`、wxhelper 明示可能封号） | **极低**（同屏幕阅读器只读性质） | **极低** | 低（模拟正常粘贴） | **零** |
| 渲染效果 | 差且难（Skia 里手搓表格/高亮，或塞 HWND 冲突） | **完美**（完整 HTML/CSS：代码高亮、表格、KaTeX） | **完美**（同左，需注意遮挡原字） | 无效 | 图片完美（不可选中复制，可附 `.md` 文件） |
| 契合「方便、容易、易维护」 | ★☆☆☆☆ | ★★★★★（第一步首选） | ★★★★☆（第二阶段） | ★★☆☆☆ | ★★★★☆（外发首选） |

### 路线 2A 原位覆盖的几个工程要点（来自路线调研）
- **背景遮盖**：原位覆盖必须用不透明圆角底色遮住原纯文字（`GetPixel` 在气泡内取色以自适应微信浅色/深色主题，或参考 `OverTranslate` 的背景修补算法抹字），不要做成半透明叠在文字上（会重影）。
- **鼠标穿透与交互切换**：默认加 `WS_EX_TRANSPARENT` + `WS_EX_NOACTIVATE` 鼠标穿透、不抢焦点，原气泡右键复制/引用照常可用；按住 `Alt` 或悬停浮窗小工具条时才切为可交互（复制代码、点链接）。
- **防飘屏**：每 50–100ms（滚动时 16–33ms）同步位置；仅当微信窗口在前台且未被其它窗口遮挡（`GetForegroundWindow` + `WindowFromPoint` 校验）时显示，失焦立刻隐藏。
- **去重与缓存**：用 `hash(text + 方向 + round(top/10))` 去重，不要单用 `RuntimeId`（列表虚拟化复用会重用控件）；跨进程读取用缓存批量拉取（FlaUI `CacheRequest` 或单次 MSAA 遍历）。
- **建议使用独立顶层置顶窗口**（`WS_POPUP` + `WS_EX_TOOLWINDOW`），不要 `SetParent` 成微信 `WS_CHILD`（`WS_CHILD` 不支持分层窗口整体透明，还可能与微信自绘层冲突）。

---

## 3. GitHub 项目调研地图（「GitHub 有没有项目」这一路的结论）

### 3.1 直接改「原生聊天气泡」的项目（全部不能直接用于 3.9.5.81 渲染 MD）
| 项目 | 地址 / 星数 | 支持平台与版本 | 做了什么 | 对本项目的借鉴价值 |
|---|---|---|---|---|
| **jev-wechat-native** | https://github.com/HaoyuJiangdasak/jev-wechat-native （~0★ fork，2026-09） | Windows 微信 **4.x**（锚点 `Weixin.dll` 4.1.15.13） | Frida 调内部 `QString::fromUtf8` + `XTextView::setText` 把气泡文字改成「原文+解读」，原生布局自动撑高，退出恢复；带函数签名重定位工具 | 证明原生改文字可行，但**仅限 4.x Qt 且目前只写纯文本**。`ChatTextItemView` 更新函数还有未测试的富文本分支线索（vtable +0x180） |
| **SovietExtension（苏联助手）** | https://github.com/MustangYM/SovietExtension （612★，MIT） | Mac ARM64 微信 **>4.0**（锁 Build） | 在原生 Qt 气泡 cell 的 paint 回调里用 `QPainter::drawText` 自绘时间戳、改主题 | 证明「在 paint 里自绘额外内容」可行，但平台/架构不同且硬编码 RVA |
| **BetterWX** | https://github.com/zetaloop/BetterWX （1411★，Rust） | Windows **4.2.x**（锁版本） | 特征码补丁：防撤回、逐条时间戳、无障碍开关 | 参照其「改一行时间都要按版本提特征码」的成本，以及 `SPI_SETSCREENREADER` 开无障碍的思路 |
| **WeChatRevMsg / MDWechat / 微X** | 见 `notes_github.md` | 安卓或 3.9.8+ | 移动端有改气泡文字/皮肤探索 | PC 端无直接可用代码 |

### 3.2 针对 3.9.x Duilib 的逆向资料（只在铁了心走路线 1 时参考）
- **气泡 XML 资源解密**：`WeChatResource.dll` 的 `wxz` 资源解密格式为 **`1B FF` 头 → 逐字节 XOR `0x63` → zlib 解压**；重打包逆序即可。更好的办法是不碰磁盘文件，用 Frida Hook `stream2xmlbuf` 或 `LoadFromMem` 在内存中 dump 明文 XML（参考 https://blog.csdn.net/For_John/article/details/129532612 ，https://www.cnblogs.com/wwgk/p/12870690.html ，早期 C++ dump 代码 https://github.com/KongKong20/WeChatPCHook ）。
- **改中间层字段无效**：`aakk007/wechat-antirevoke` 的踩坑证明——Hook 消息对象中间层的 `std::string` 改文字，UI 完全不显示；要改必须改条目/显示层，且自造字符串必须用目标进程的 malloc 分配、注意 x64 `cld` 清方向标志。
- **防撤回补丁**：`huiyadanli/RevokeMsgPatcher`（39.8k★）在 3.9.5.81 上也只是把撤回提示追加在聊天底部，而非原位替换气泡，说明「原位替换气泡」连防撤回工具都没走通。

### 3.3 移动端（安卓）确实有真·气泡 Markdown 项目（仅作概念参照）
- **WeKit**（https://github.com/Ujhhgtg/WeKit ，文档 https://docs.wekit.ujhhgtg.dev/features/chat/markdown-rendering ）：LSPosed/Xposed 模块，**确实有「聊天 Markdown 渲染」开关**，可选「微信原生 / markdown-rs + Html / Markwon」三种引擎，甚至可选「禁止标题改变字体大小」和紧凑 HTML；另有「修改文本消息显示」（长按菜单改本地显示文字，仅本地生效）。
- 原因：安卓微信原生 TextView 生态（Markwon）+ Xposed Java 层换控件文本极其方便；PC 端 DuiLib/Skia 没有这种条件。**如果想省事又一定要在原生气泡里看 MD，安卓端装 WeKit 是现成的。**

### 3.4 外挂覆盖层/旁路面板可直接拼起来的开源积木（推荐路线 2/4 复用）
1. **取文字与坐标（非注入）**
   - `cluic/wxauto`（7.5k★，https://github.com/cluic/wxauto ）：开源版适配 3.9.X，可直接 `pip install wxauto` 或只取它的 `uiautomation.py`；读 `ListItemControl` 的 `Name` 和 `BoundingRectangle`。注：wxauto4 开源仓库是空壳（代码商业化 `wxautox`），本机 3.9.5.81 用开源版正合适。
   - **OCR 兜底**：
     - `ZGGSONG/WeChatOcr`（223★，https://github.com/ZGGSONG/WeChatOcr ，NuGet 包 `WeChatOcr`）和 `STranslate/STranslate` 的 `WeChatBuiltIn` 插件：直接调用**本机微信已经装好的 `WeChatOCR.exe`**（位于 `AppData\Roaming\Tencent\WeChat\XPlugin\Plugins\WeChatOCR\7079\` 下），离线、无需登录微信、返回文字+精确 `Left/Top/Right/Bottom` 像素坐标，中文识别和代码符号识别比通用 OCR 更贴合微信界面。
     - `Windows.Media.Ocr`（Windows 10/11 系统自带，离线免费）：无需任何第三方 OCR 引擎。
   - `jev-chat/jev-chat-windows`（924★，https://github.com/jev-chat/jev-chat-windows ）：WGC 窗口截图（`app/capture.py`，被遮挡也能截到窗口内容；Win10 有 WGC 黄框，Win11 无）+ RapidOCR 按绿/白气泡分「我/对方」的完整参考实现（`app/ocr.py`），以及 PySide6 悬浮卡片 UI。Python 限 3.10–3.12（rapidocr 1.4 要求 `<3.13`）。
2. **覆盖层防穿帮与防闪烁**
   - `Hon-Lu/OverTranslate`（547★，C# WPF，MIT，https://github.com/Hon-Lu/OverTranslate ）：实时翻译原位覆盖软件，它的 `Background/` 背景抹除模块（`CpuTextMask`、`PatternFill`、`SeamBlend`）和气泡贴合（`CaptureBubbleBackdrop.cs`、`OverlayPlacement.cs`）是解决「盖住原文字不留残影」的现成参考。
   - `baoxin1100/TranslatorX`（83★，Python PySide6，https://github.com/baoxin1100/TranslatorX ）：支持译文显示在原文**下方或右侧**而不遮原文、空帧保留旧结果防闪烁——非常契合「气泡下方挂 Markdown 卡片」这种比硬遮原文更稳的方案。
   - `CH-DONG77/FloatTranslate`（https://github.com/CH-DONG77/FloatTranslate ）：用透明色键在截图里「扣掉」自己的悬浮窗，避免 OCR/截图把自己画的内容截进去造成死循环。
3. **Markdown 渲染器（放进 WebView2 / QWebEngineView）**
   - 首选直接搬 **`Ikaleio/LiteLoaderQQNT-Markdown`**（147★，https://github.com/Ikaleio/LiteLoaderQQNT-Markdown ，分支 `v4`）里的 `markdown-it` 配置 + `highlight.js` 代码高亮（带复制按钮）+ `KaTeX` 公式 + 表格 CSS + 「查看原文」切换。它的 DOM 监听替换代码是 Electron/QQNT 专用（不能用于微信原生窗口），但**这一整套 HTML/CSS/JS 渲染资产正好原样放进我们自己的 WebView2**（外面套一层 `DOMPurify.sanitize` 防 XSS）。
   - 若嫌 KaTeX 字体包太大：可用 `LilycleHeart/qqnt-liuli-theme`（https://github.com/LilycleHeart/qqnt-liuli-theme ）里的纯 JS 轻量 `TeX → MathML` 转换器替代公式部分。
   - 注意排除：`doocs/md`、`mdnice`、`wechat-formatter` 是公众号后台排版工具；`wxParse`/`towxml` 是小程序组件——都与 PC 聊天气泡无关。
4. **让对方看到效果的「渲染成图发送」**
   - NapCat 圈常用 Puppeteer 渲染 Markdown 为图片发出去（如 `AQiaoYo/napcat-plugin-puppeteer`）。在 Windows 上直接用本机 Edge：`msedge.exe --headless --screenshot` 或 Playwright `chromium.launch(channel='msedge')`（`deviceScaleFactor=2` 保证清晰度），再用 wxauto `SendFiles` 或剪贴板发图。

---

## 4. 落地路线图建议

### 方案推荐组合：2B（旁路/伴随渲染） → 2A（原位覆盖可选） + 4（一键发图给对方）
- **阶段 0（半天，风险验证）**：
  - 跑通「读消息」最小验证：用 Python 3.11 装 `wxauto`（或直接引用其 `uiautomation.py`），对本机 `WeChatMainWndForPC`（以及双击聊天后弹出的 `ClassName='ChatWnd'` 独立聊天窗）打印 `ListItemControl` 的 `Name` 和 `BoundingRectangle`。
  - 若纯 UIA/MSAA 在某些场景下拿不到矩形，立即接上 `WeChatOCR.exe`（OCR 兜底）。这一步验证完，整个项目的最大不确定性就消除了。
- **阶段 1（2–4 天 MVP）**：
  - 旁路 Markdown 预览面板：贴边 WebView2 面板（或 PySide6 `QWebEngineView`），自动抓取当前聊天中含 Markdown 语法（```` ``` ````、`**`、`## `、`|---|`、`> `、`- ` 等）的消息渲染成卡片；点击卡片可「复制富文本 / 复制 HTML / 导出图片」。
  - 同一面板加「一键渲染长图发到当前会话」按钮（路线 4 外发闭环，对方也能看到漂亮效果）。
- **阶段 2（可选，追求原生沉浸感）**：
  - 把渲染卡片从侧边面板移到气泡原位（路线 2A）：气泡同色底遮盖原字 + 默认鼠标穿透 + Alt 悬停交互 + 严格的前台遮挡判断。
  - 或者折中采用「气泡正下方紧贴一张渲染小卡片」（参考 TranslatorX 的下方放置策略），不用抹原字、不遮挡原气泡，稳定性更高。

### 技术栈怎么选（方便、容易、易维护）
- **想少折腾、快速验证**：Python 3.11 + `wxauto`/`uiautomation`（读屏）+ PySide6 `QWebEngineView`（界面与 Markdown 渲染）+ 直接调 `WeChatOCR.exe`（兜底）。
- **想长期用、体积小、性能好、像原生 Windows 软件**：C# .NET 8 + WPF + WebView2 + FlaUI（`CacheRequest` 批量读 UIA）/ MSAA 互操作 + `WeChatOcr`（NuGet OCR 兜底）；HTML 端用 `markdown-it + highlight.js + KaTeX + DOMPurify` 打包成本地离线资源。

---

## 5. 风险与边界提醒

- **账号安全**：外挂非注入路线只读屏幕/无障碍树、画自己的窗口，与翻译软件/读屏软件同类，几乎无封号风险；一旦为了「原生改气泡」去注入 DLL 或内存 Patch `WeChatWin.dll`，风险性质立刻改变（有 `VerifyDllReport` 和客户端检测，wxhelper 等作者明确提示封号可能）。
- **不要升级 4.x 的代价**：官方 PC 最新已是 4.2.2。4.x 默认关闭 Qt UIA 树（需 `SPI_SETSCREENREADER` 或改内存开启，且官方持续收紧），导致外挂读文字也更依赖 OCR。留在 3.9.5.81 做外挂方案反而条件最好；未来若被迫升 4.x，上层 Markdown 渲染和面板完全复用，只需把取词模块切到「WGC 截图 + WeChatOCR」。
