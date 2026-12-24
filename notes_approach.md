# Windows 微信聊天消息气泡渲染 Markdown：技术路线调研报告（子代理 md-approach）

> 调研时间（本机时钟）：2026-12-24 21:24–21:40 (Asia/Shanghai)
> 核心结论一句话：**本机运行的是经典 PC 微信 3.9.5.81（64 位，`WeChat.exe` + `WeChatWin.dll`），UI 是自研 DuiLib 改版（`weui` 命名空间）+ Skia/DirectWrite 自绘，完全不是 Qt；普通聊天气泡协议与绘制均不支持 Markdown。若追求「方便、容易、易维护」，强烈首选「路线2：外部非注入工具 + 3.x UIA 直读气泡原文与坐标 + WebView2 渲染覆盖层/侧边预览面板」，其次才是「路线4：渲染为图片或 .md 文件外发给对方看」。路线1（注入 Hook 修改自绘气泡绘制）维护成本最高、风控风险最高，不推荐。**

---

## 1. 本机环境实测事实（全部为只读文件检查，未注入/未附加/未写入任何微信进程）

### 1.1 版本、路径与运行形态
- 正在运行的主程序：`D:\Program Files\Tencent\WeChat\WeChat.exe`（Lead 核实进程名 `WeChat.exe`，且加载了 `RadiumWMPF`、`WeChatOCR`、`ThumbPlayer` 等 XPlugin）。
- 文件版本：
  - `D:\Program Files\Tencent\WeChat\WeChat.exe`：FileVersion **3.9.5.81**，ProductVersion **3.9.5.15952**，大小 654,216 字节（仅约 639 KB 的启动壳），PE Machine = `0x8664`（**x64 64 位**）。
  - `D:\Program Files\Tencent\WeChat\[3.9.5.81]\WeChatWin.dll`：FileVersion **3.9.5.81**，ProductVersion **3.9.5.15952**，大小 **68,483,464 字节（65.31 MiB）**，PE Machine = `0x8664`（**x64**），`OriginalFilename = WeChat.exe`——主程序主体逻辑与 UI 全部编译在 `WeChatWin.dll` 里，由 `WeChat.exe` 调起（其导出表里有 `StartWechat`）。
- 未发现 4.x 新版 `Weixin.exe`：`C:\Program Files\Tencent` 下只有 `WeType`（微信输入法 1.4.3.8）；`D:\Program Files\Tencent\WeChat` 为经典 3.x 结构。官方 Windows 微信当前最新版已是 **4.2.2**（官网 `https://pc.weixin.qq.com/` / `https://weixin.qq.com/` 显示 2026-12-22 发布 4.2.2，同时仍提供 3.9.12 64 位下载）。本机停在 3.9.5.81 x64 反而避开了 4.x 的自绘无障碍封锁与 Hook 生态断代问题。
- 注意：`WeChatWin.dll` 目录名带方括号（字面路径为 `D:\Program Files\Tencent\WeChat\[3.9.5.81]\`），脚本访问时须用 `Test-Path -LiteralPath` / `Get-Item -LiteralPath`。

### 1.2 `WeChatWin.dll` 的 UI 渲染架构（本机二进制硬证据）
| 检查项 | 实测结果 | 结论 |
|---|---|---|
| 静态导入 DLL | 共 33 个：`DDRAW.dll`、`d3d11.dll`、`GDI32.dll`、`MSIMG32.dll`、`gdiplus.dll`、`USER32.dll`、`COMCTL32.dll`、`ole32.dll`、`OLEAUT32.dll`、`OLEACC.dll`、`COMDLG32.dll`、`SHELL32.dll` 等，**无任何 Qt5/Qt6 DLL** | 不用 Qt；`OLEACC.dll` 说明有 MSAA/无障碍桥接；GDI/GDI+/D3D11 混合渲染底座 |
| Qt 字符串计数（全文件 ASCII） | `QWidget` = **0**、`QPainter` = **0**、`QTextDocument` = **0**、`QTextBrowser` = **0**、`QListView` = **0**、`mmui::` = **0** | 3.9.5.81 完全没有 Qt 控件或 `QTextDocument` 文本管线（4.x 才有 `mmui`/`Qt`） |
| DirectUI 框架痕迹 | `DuiLib` 字符串 **605** 处（含大量 RTTI 模板符号如 `DuiLib::ControlFactory<T>`、`DuiLib::UITimer`）；`WeUI` **58** 处（`weui::` 命名空间）；`TXGuiFoundation` = **0**、`TXWindow` = **0** | **自研改版 DuiLib（`weui`）windowless 控件体系，静态编译进 `WeChatWin.dll`**（导入表无 duilib.dll） |
| 文字绘制引擎 | `SkCanvas` 36 处、`Skia` 2 处、`SkUserTypeface01`；绘制函数符号 `drawTextBlob`、`drawSimpleText`、`drawGlyphRunList`；DirectWrite `DWriteCreateFactory`、`DWriteFontFace1/2/4` | 文字由 **DirectWrite 整形 + Skia（`drawTextBlob` 等）绘制**，不走 Qt `QPainter::drawText`，也不主要靠传统 Win32 `DrawText` 画气泡 |
| 窗口类名（UTF-16 字符串） | `WeChatMainWndForPC`、`WeChatLoginWndForPC`；另有 `Main\ChatWnd.xml`、wxauto 代码使用的窗口类 `ChatWnd`（独立聊天窗口）、`ImagePreviewWnd`、`MsgFileWnd` 等 | 主窗口句柄可按 `FindWindow("WeChatMainWndForPC", ...)` 或 UIA `WindowControl(ClassName="WeChatMainWndForPC")` 定位 |
| 气泡与文本控件 RTTI | `?AVCTextViewUI@weui@@`（`weui::CTextViewUI`）、`?AVChatMsgTextItem@@` / `?AVChatMsgTextItemOld@@` / `?AVChatAppMsgTextItem@@`、`?AVCBubbleFrameUI@@`、`ChatMsgQuoteItem`、`ChatMsgImgItem`、`ChatMsgEmojiItem`、`ChatMsgListUI` 等 | **普通文字气泡不是 `CRichEdit`，而是自绘控件 `weui::CTextViewUI`** |
| 气泡文字排版内部方法（RTTI 修饰名直译） | `??Draw@CTextViewUI@weui@@UEAAXPEBUComptibleRenderContext@DuiLib...`（`weui::CTextViewUI::Draw` 虚函数）、`MakeTextLayout@CTextViewUI@weui`（`MakeTextLayout`）、`UPieceVistorResult@CTextViewUI`（把文本切成多个 Piece 片段分别处理/着色）、`BuilderHighLightText@ChatMsgTextItem`（`ChatMsgTextItem::BuilderHighLightText`，构建搜索/链接高亮） | 气泡原生「富文本」仅限于客户端自己计算的**链接蓝色可点、`@` 提醒、关键词搜索高亮、`[表情]` 内嵌表情**等少量 Piece 片段；不支持外部传入任意 HTML/Markdown |
| 气泡皮肤布局资源 | `WeChatWin.dll` 内 UTF-16 字符串有 **205 个** XML 路径，含 `chat\ChatTxt.xml`、`chat\ChatTxtBubbleLeft.xml`、`chat\ChatTxtBubbleRight.xml`、`chat\ChatBubbleLeft.xml`、`chat\ChatBubbleRight.xml`、`chat\ChatQuoteMsgItem.xml`、`Main\MainWnd.xml` 等；实际打包在 `WeChatResource.dll`（25.99 MB）的自定义资源类型 **`WXZ`** 中（ID `#8888` 大小 15.15 MB，魔数 `zxiw1000`，为腾讯私有压缩包格式而非裸 ZIP），另有 `WeUIResource.dll`（174 KB，描述 `weui resource`，含 `ColorTableFragment.xml` 颜色表） | 界面布局按 DuiLib XML 模板构建（左/右气泡分开：`ChatTxtBubbleLeft.xml` / `ChatTxtBubbleRight.xml`），资源被私有压缩，改皮肤文件不可行 |
| 反篡改/保护痕迹 | PE 导出表仅 **17** 个符号（`StartWechat`、`WechatLog`、`TlsGetData`、`TlsStoreData`、`VerifyDllReport`、`ShouldDoUpdate`、`SignWith3Des`、`GetHandleVerifier`、`__ASSERT` 等），无 UI 导出；存在一个非标准命名的代码节 `..*f`（约 4.9 MB） | 内部 UI 函数**零导出**，Hook 只能靠 IDA/Ghidra + RTTI 交叉引用 + 字节特征码（signature scan）硬定位；`VerifyDllReport` 与非标准节说明存在完整性校验/保护壳相关逻辑 |
| 输入框富文本能力 | 字符串含 `MMRichEdit`、`mmRichEditComposition`、`input_richedit`、`IRichEditOleCallback`、`msftedit.dll`、`riched20.dll`、自定义剪贴板格式 `WeChat_RichEdit_Format` / `QQ_Unicode_RichEdit_Format` / `RTX_RichEdit_Format` / `WeChat_ChatItem_Format`；剪贴板格式名 `HTML Format`（2 处 UTF-16）、`Rich Text Format`（1 处） | 输入框是腾讯定制的 **`MMRichEdit`（基于 `msftedit.dll` 的 RichEdit 5.0/OLE）**，支持富文本编辑与 OLE 图片对象粘贴，**但这只限于输入框内部编辑态** |

### 1.3 本机自带 XPlugin 资源（外部工具可借力的现成资产）
目录 `C:\Users\401li\AppData\Roaming\Tencent\WeChat\XPlugin\Plugins\`（只读查看目录元数据）：
- `WeChatOCR` → 目录 `7079`（OCR 引擎插件；若未来要做 4.x 屏幕 OCR 或识别图片里的文字，可研究本机现成的 `WeChatOCR.exe` 命令行/进程调用，或直接调用 Windows 自带 `Windows.Media.Ocr`）。
- `RadiumWMPF` → 目录 `14185`（**注意：3.x 里的 `RadiumWMPF` 是小程序/XWeb 运行时插件，不是 4.x 主聊天窗口 UI 框架**；4.x 主窗口叫 `mmui`/`Weixin.dll`）。
- 其他：`ThumbPlayer`（4073，播放器）、`WeChatUtility`（8091）、`XWeb`、`WMPFRuntime`、`WeChatUpdate`（5120）等；安装目录下还有 `WeChatOCR.bin`、`ThumbPlayer.bin`、`RadiumWMPF.bin`（打包的插件载荷）与 `andromeda.dll`（1.1.13.51，网络/组件库）。

---

## 2. 普通聊天气泡为什么原生不支持 Markdown？（官方现状核实）

截至 2026-12，微信**从未**向普通好友/群聊的文本消息开放 Markdown 气泡渲染：
1. **协议层不支持**：普通文本消息（appmsg `type=1`）就是纯文本字符串；客户端收到后仅在本地按规则把 URL 画成蓝色链接、把 `@某人` 或搜索词高亮、把 `[微笑]` 换成表情图。没有任何「HTML/Markdown 正文」字段供第三方填充。微信团队自己的排版美化也是用图片、链接卡片或笔记实现的。
2. **官方仅做了三个非常受限的特例（都不是普通聊天气泡）**：
   - **与 ClawBot（OpenClaw 智能体）的单聊**（2026-04 起灰度/上线）：支持 Markdown（标题、列表、代码块、引用、表格），但官方明确**「仅限于微信与 ClawBot 的单聊场景，暂不支持群聊、普通聊天或公众号；部分复杂语法（如复杂表格、数学公式）可能无法完全渲染」**。来源：`https://post.smzdm.com/p/ak8pxkd9/`；腾讯云问答也有用户抱怨 WorkBuddy 接入微信后 Markdown 全变纯文本：`https://cloud.tencent.com/developer/ask/2211450`。
   - **PC 4.1.12 内测版的「笔记」工具**（2026-07-10/11 内测）：笔记内支持 Markdown 语法（标题、加粗、斜体、高亮、引用、列表），但**报道明确提示「目前处于内测阶段，在正式版本中可能会被移除」**。来源：`https://g.pconline.com.cn/x/2178/21785584.html`（中关村在线同报：`https://m.zol.com.cn/article/12134566.html`）。
   - **`.md` 文件直接预览**（2026-08 报道，灰度测试）：在任意聊天里发送一个 `.md` 文件，获得灰度资格的用户**点开文件**即可看到渲染后的内容。来源：凤凰网《微信能直接渲染 Markdown 文件了》`https://tech.ifeng.com/c/8vOejKNjHcu`（正文页抓取被截断，「任意聊天发送 .md 文件点开可渲染」与灰度资格描述来自 360 搜索该文的摘要，引用时建议保留「据凤凰网报道、灰度中」的限定）。注意这是**点开文件后的预览页**渲染，不是聊天列表里的气泡内直接渲染。

---

## 3. 现有 PC 微信 Hook/补丁项目真实能力与维护状况（均已核对仓库元数据或 README/源码）

| 项目 | 仓库 URL 与状态 | 支持的微信版本 | 改 UI/气泡的能力 | 对本项目的价值 |
|---|---|---|---|---|
| **WeChatFerry** (`wcferry`) | `https://github.com/lich0821/WeChatFerry`（**已 archived**，6803 stars，C++，最后 push 2026-07-10） | 最新 WCF **v39.5.2 适配 3.9.12.51**；版本号首段 `w` 对应微信次版本（37→3.7，39→3.9），**严格绑定小版本**（有第三方适配文档明确写 `wcferry 39.5.2.0 微信 4.x 不支持`，见 `https://github.com/Dingye233/wechat-group-agent/blob/main/docs/WECHAT_ADAPTERS.md`） | 架构是 `sdk` 注入启动器 + 注入进 `WeChat.exe` 的 `spy` DLL（inline hook `WeChatWin.dll` 内部收消息 Call）+ 本地 gRPC 服务。API 只有发文本/图片/文件/卡片 XML/GIF、Hook 收消息、SQLCipher 查库、转发等。**完全没有气泡 UI / 富文本渲染接口**。本机 3.9.5.81 不在其最新适配版本上 | 只能借它的「收消息钩子」思路或拿文本，**不能拿来改气泡**；且项目已归档停更 |
| **wxhelper** | `https://github.com/ttttupup/wxhelper`（3220 stars，MIT，主分支最后 push 2026-06-12，但 README 最后一条版本适配记录停在 **2023-07-07 的 3.9.5.81**） | 支持列表：`3.8.0.41`、`3.8.1.26`、`3.9.0.28`、`3.9.2.23`、`3.9.2.26`（均为 x86），以及 **`3.9.5.81`（x64 分支）**——与本机版本一致 | 注入 `wxhelper.dll` 到 `WeChat.exe`，起本地 HTTP 服务（默认端口 **19088**，`mongoose` + `nlohmann-json`），靠硬编码偏移调用「关键 Call」。功能：发文本/图片/文件/XML文章/名片/公众号/小程序、Hook 消息、SQL 查询、OCR 等。**无气泡 UI 接口**，README 明确警告 **「可能会造成封号」**、不维护老版本 | 能在本机 3.9.5.81 x64 上稳定拿到消息文本（甚至不调注入只读库也行），但**改气泡仍得自己在 68MB `WeChatWin.dll` 里逆向绘制函数**，它帮不上 |
| **ComWeChatRobot** | `https://github.com/ljc545w/ComWeChatRobot`（**已 archived**，1801 stars，最后 push 2023-01-31） | 仅 `3.5.0.46` / `3.6.0.18` / `3.7.0.26` / `3.7.0.30`（32 位 x86） | Win32 内联汇编 DLL 注入 + 注册 32 位 COM 组件供外部语言调用。只发纯文本/XML卡片等，无气泡绘制能力 | **过时淘汰**，对本机 64 位 3.9.5.81 不可用 |
| **RevokeMsgPatcher（防撤回补丁）** | `https://github.com/huiyadanli/RevokeMsgPatcher`（39780 stars，C#，GPL-3.0，活跃更新至 2026-11-17；`huiyadan.com` 为其官网域名体系） | 跟随 3.9.x 与 4.x 新版特征库更新 | 原理是**关闭微信后用十六进制特征匹配直接改磁盘上的 `WeChatWin.dll`（QQ/TIM 为 `IM.dll`）**里的防撤回/多开分支机器码（README 明确要求管理员运行、先退出微信、更新后必须重打补丁，杀软常报毒）。只改撤回判断，**不碰消息绘制**。微信 4.0 的防撤回特征来自 `zetaloop/BetterWX` | 证明「字节特征 Patch 能跨小版本苟活，但每次升级都得人工/社区重新提取特征」；不提供 Markdown 气泡 |
| **BetterWX** | `https://github.com/zetaloop/BetterWX`（1411 stars，**Rust**，Unlicense，活跃；支持平台 Windows/macOS，README 标注版本 `4.2.1 大概`） | 跟随 4.2.x 最新版，「更新只考虑最新版，更新时间随机」「不包能用」 | 功能含防撤回、自动登录、接入系统通知、**逐条显示时间**、时间格式修改、弹窗打开图片、**无障碍读取控件**、系统浏览器打开网页等。源码结构（`src/revoke/x64/pe.rs`、`src/feature.rs`、`src/uia.rs`、`src/time.rs`、`src/image.rs` 等）表明：即便是「逐条显示时间」这种小 UI 改动，也是靠**按版本硬编码 x64 偏移与字节特征做 PE 内存补丁/函数 Hook** 实现的 | 极好的参照：**4.x 上连改一行时间显示都如此重工程化**；它也没有做 Markdown 气泡 |
| **SovietExtension（苏联助手，Mac 4.x）** | `https://github.com/MustangYM/SovietExtension`（612 stars，Objective-C++） | 仅 Apple Silicon，**严格锁定完整 Build 号**（如 `4.1.9.58\|4.1.9\|268602`），「只要 Build 号不同，也可能无法使用」 | README 原话：**「微信 4.x QT 化之后逆向起来比较麻烦，其他版本随缘适配。」** 实现的是会话着色、逐条时间、头像圆角、皮肤背景、防撤回等。用 `insert_dylib` 注入 framework，破坏代码签名 | 连资深 Mac 插件作者都回避深度自绘气泡改造，侧面印证气泡内富文本改造的难度与版本脆弱性 |
| **UI 自动化路线代表：wxauto / wxauto4 / wechatauto-replica** | `https://github.com/cluic/wxauto`（7515 stars，Apache-2.0）；`https://github.com/cluic/wxauto4`（232 stars，公开仓库 `size=0` 空壳，4.0 代码转商业 `wxautox`，文档 `https://docs.wxauto.org`）；`https://github.com/fanyuantaier/wechatauto-replica`（849 stars，Apache-2.0） | `wxauto` 开源版明确适配 **3.9.X**（基于 UIAutomation，不注入）；`wechatauto-replica` 针对微信 **4.1.x–4.2.x**（`Weixin.dll`、窗口类 `Qt51514QWindowIcon`） | `wxauto` 用 UIA 读消息列表与文本、剪贴板粘贴发消息；`wechatauto-replica` README 记录微信 4.0.6+ 默认隐藏 Qt UIA 树（`WA_MSAADisabled` / 按需暴露），需对 `Weixin.dll` **写内存改 1 字节**开启无障碍开关（如写 `SPI_SETSCREENREADER` 或 patch gate RVA `0x0B3959D8`），且自述曾因自动化触发风控被强制下线 | **证明 3.x 用纯 UIA 读消息完全可行且成熟；4.x 用纯 UIA 则受阻，要么开系统无障碍标志要么改内存** |

补充直接证据（来自 `wxauto` 源码 `https://raw.githubusercontent.com/cluic/wxauto/main/wxauto/elements.py`）：
- 定位聊天窗口：`uia.WindowControl(searchDepth=1, ClassName='ChatWnd', Name=who)`（独立聊天窗口），主窗口同理为 `WeChatMainWndForPC`。
- 定位消息列表与每条消息：`self.C_MsgList = self.UiaAPI.ListControl()` → `GetChildren()` 过滤 `ControlTypeName == 'ListItemControl'`。
- **消息原文直接来自 `MsgItem.Name`**，**屏幕位置直接来自 `MsgItem.BoundingRectangle`**，区分左右靠头像 `ButtonControl` 的 `BoundingRectangle.left` 在列表中线的哪一侧，身份临时标识用 `GetRuntimeId()`。
- 非文本消息在 `.Name` 里表现为 `[图片]`、`[文件]`、`[语音]` 占位符；系统消息/时间条/撤回条靠固定行高（源码里写死 `SYS_TEXT_HEIGHT=33`、`TIME_TEXT_HEIGHT=34`、`RECALL_TEXT_HEIGHT=45`）过滤。
- `wxauto` 发文本消息（`SendMsg`）的实现就是 **`SetClipboardText(msg)`（纯文本 `CF_UNICODETEXT`）→ `Ctrl+V` → `Enter`**，根本不往输入框塞 HTML。

---

## 4. 路线 1–4 深度评估（结合本机 3.9.5.81 DuiLib/Skia 架构）

### 路线 1：注入/Hook 微信进程，修改气泡绘制或替换为 Markdown 控件
**理论做法（在 3.9.5.81 上具体要做什么）**：
1. 编译 **x64** DLL（因为本机 `WeChat.exe`/`WeChatWin.dll` 均为 x64，用 x86 的 `ComWeChatRobot` 会直接位数不符），用 `CreateRemoteThread(LoadLibraryW)`、`SetWindowsHookEx` 或 DLL 劫持注入 `WeChat.exe`（或直接用 Frida `attach`）。注入后必须有 IPC（如本地命名管道/gRPC/HTTP，参考 WCF 的 `spy` DLL + gRPC 或 wxhelper 的 19088 HTTP）。
2. 因为 `weui::CTextViewUI` 与 `ChatMsgTextItem` **没有任何导出符号**，必须先用 IDA/Ghidra 加载本机 `WeChatWin.dll`（68MB），从 RTTI 字符串 `??Draw@CTextViewUI@weui@@...` 和 `chat\ChatTxtBubbleLeft.xml` 等字符串交叉引用反查函数地址，再提取 **字节特征码（byte pattern）** 在运行时定位：
   - **文本测量/行高计算**（`MakeTextLayout` 或 `ChatMsgTextItem` 的 `Measure`/`GetPreferredSize`）：气泡宽高是列表布局**预先算好的**，只改 `Draw` 不改测量函数，渲染出的代码块/表格会溢出气泡框或被裁切。
   - **绘制入口**（`weui::CTextViewUI::Draw(ComptibleRenderContext*)`）：在这里拦截并改为自己绘制富文本。但底层给的是 DuiLib 自研渲染上下文（`ComptibleRenderContext`），你要么自己调 Skia C++ API / GDI+ 画背景、边框、代码高亮（工作量大且效果粗糙），要么**动态加载 Qt5/Qt6Widgets 在窗口里覆盖一个 `QTextBrowser`**——但 DuiLib 是 windowless 控件 + 列表复用 + Skia 自绘，往里塞一个 HWND 子控件会跟 Skia 的绘制层级、滚动裁剪、气泡圆角冲突。
3. 还要自己处理：DuiLib 虚拟列表（RecyclerView）控件复用导致换内容时要重新设置 Markdown 源；滚动时重绘节流（强制 `InvalidateRect`/`WM_PAINT`）；文本选择、右键复制、链接点击命中测试；引用回复气泡（`ChatQuoteMsgItem`）、合并转发记录窗口（`ChatRecordWnd`）等多处界面的重复适配；DPI 缩放。
4. **为什么不 hook `QPainter::drawText` 或替换 `QTextDocument`？** 本机实测 `QPainter`/`QTextDocument`/`QWidget` 字符串全为 **0**——3.x 根本没有 Qt！就算是在 4.x Qt 架构上，气泡也是跨平台自研 `mmui` 控件画在 `MMUIRenderSubWindow`（硬件加速子窗口）里，文字走底层文本引擎甚至 Skia/RHI glyph 绘制（不一定走 `QPainter::drawText` 导出函数），且同样存在**气泡尺寸（sizeHint）预先按纯文本计算**的死结。GitHub 全局 issue 搜索 `QTextDocument WeChat` 结果为 **0 条**，没有人公开做成过这件事。

**结论**：技术上不是绝对做不到（能改 `Draw` 就能画像素），但**工程量以「人月」计，且每次微信小版本更新字节特征就可能失效或蓝屏闪退（崩溃的是主程序 `WeChat.exe`）**，还要直面内存注入的账号风控与 `VerifyDllReport`/保护节带来的兼容性问题。对「方便、容易、易维护」的目标而言是最差解。

### 路线 2：外部覆盖层 / 悬浮窗（透明置顶窗口、桌面挂件、OCR 或 UIA 读取后在旁边/气泡上方渲染）
**在本机 3.9.5.81 上，这条路有独一无二的优势：可以用纯 UIA 直接读到气泡的原始文本字符串和精确屏幕矩形，既不用注入、又不用 OCR！**
（OCR 只留给 4.x 默认不开无障碍树时的兜底。）

三种形态（开发难度递增、贴近原生度递增）：
- **2B 侧边/悬浮 Markdown 预览面板（最简单，强烈推荐作为第一步 MVP）**：
  - 形态：像屏幕翻译器（如爱译客等 OCR 覆盖翻译软件）或桌面字幕挂件一样，在聊天窗口右侧（或旁边）贴一个窄高的 Markdown 渲染面板，实时把当前聊天窗口里**含 Markdown 特征的消息**（检测 ```、`**`、`- `、`## `、`|---|`、`> ` 等）渲染成漂亮的气泡卡片列表，或者只显示「鼠标悬停/选中的那条消息」的渲染结果。
  - 数据获取：后台线程每 300–500ms（或监听 UIA `PropertyChanged`/`StructureChanged` 事件）遍历当前 `ListControl` 的 `ListItemControl`，读 `.Name` 与 `.BoundingRectangle`；用「消息文本哈希 + 发送者方向 + 大致行位置」做去重缓存（`RuntimeId` 在虚拟列表回收后可能变化，不能作为永久唯一 ID）。
  - 优点：**完全不遮挡原气泡**，不需要精确遮盖原文字，不影响右键菜单和复制，所见即所得，微信怎么升级 3.9.x 小版本都几乎不受影响（3.9 全系列 `wxauto` 用同一套 UIA 结构就能读，见 `wxauto` 徽标「Wechat 3.9.X」）。
- **2A 气泡原位覆盖（视觉上最像「微信原生气泡变成了 Markdown」）**：
  - 做法：对每个含 Markdown 语法的可见文本气泡，根据 `ListItemControl.BoundingRectangle` 算出气泡文字区位置，用**圆角气泡底色填充（微信自己聊气泡绿、朋友气泡白，从屏幕单点取色 `GetPixel` 自适应深浅色主题最稳）+ HTML 渲染结果**的无边框置顶窗口盖在原文字上方。
  - 细节与坑：
    1. **鼠标穿透 vs 可交互**：默认加 `WS_EX_TRANSPARENT` 鼠标穿透（点击直接穿透给微信原气泡，右键复制/引用照常能用）；想看代码块复制按钮或点链接时，按住修饰键（如 `Alt`）或鼠标悬停在浮窗右上角小按钮时切为可交互。
    2. **显示时机与遮挡**：只在微信窗口处于前台且未被其他窗口遮挡（`GetForegroundWindow()` 与 `WindowFromPoint` 校验）时显示覆盖窗口，否则立即隐藏，避免半透明浮窗飘在浏览器或游戏上面。
    3. **同步频率**：滚动、窗口缩放时用 16–33ms（30–60fps）节流轮询 `BoundingRectangle` 并 `SetWindowPos` 同步移动/隐藏；窗口失焦或滚动大位移时先隐藏后重排，避免残影。
    4. **输入中文/图片占位跳过**：`.Name` 为 `[图片]`/`[文件]`/`[语音]` 或纯文本无 Markdown 语法的消息不处理，减少闪烁与性能开销。
  - 关于「往微信里 SetParent 塞 WS_CHILD 子窗口」：外部进程 `CreateWindowEx(WS_CHILD)` 再 `SetParent` 到 `WeChatMainWndForPC` 可以让浮窗随微信移动/最小化自动跟随、不会压到别的应用上面，但子窗口不支持 `WS_EX_LAYERED` 整体透明混合，且在 z-order 上可能与微信硬件渲染子窗口有冲突，还要自己处理客户区裁剪。实践中**独立顶层置顶窗口 + 遮挡/前台检测**更干净。

**结论**：这是「方便、容易、易维护」的绝对最优解。微信升级后存活能力强（UIA 属性不依赖内存偏移）、零进程注入（不触发反调试/完整性校验）、Markdown 渲染直接用成熟 HTML/CSS 生态（表格、代码高亮、LaTeX 公式、KaTeX 全支持）。**而且这份方案将来若升级到微信 4.x，只需把「UIA 读文本」模块替换为「无障碍开启后的 UIA / 屏幕 OCR」，上层渲染界面完全复用。**

### 路线 3：拦截/替换剪贴板，富文本粘贴进输入框发送
**必须区分两个完全不同的场景：**
1. **想让别人/自己看到发送后的气泡变富文本 —— 不可行（核心结论）**：
   - 实测本机 `MMRichEdit`（`msftedit.dll`）确实读取 `HTML Format` 和 `Rich Text Format` 剪贴板格式：你把网页/富文本编辑器里的粗体、标题、颜色粘进微信输入框时，**输入框里暂时能看到粗体和颜色**；粘贴 OLE 图片时（二进制中有 `IRichEditOleCallback`）图片会作为嵌入对象留在输入框里（`wechatauto-replica` 记录输入框 ValuePattern 里图片位置显示为对象替换符 `U+FFFC`）。
   - **但点「发送」后**：微信普通文本消息协议（type=1）只把**纯文本内容**打包发出去，颜色/字体/粗体/表格线属性不会写入消息协议。结果就是：
     - 自己和对方收到的文本气泡**依然是纯文本**（比如粗体消失了，只剩文字本身；Markdown 表格变成错位的空格/纯文本，因为纯文本气泡不支持富文本对齐）；
     - 粘贴带图片的图文混排内容时，图片会被拆出来变成独立的 **`[图片]` 消息气泡**（文字与图片分离成好几条消息，体验割裂）。
   - 所以 Route 3 解决的是「往公众号后台、Word、邮件里粘贴富文本」，**解决不了微信聊天气泡的富文本渲染**。此外频繁读写剪贴板还会污染用户正常的复制粘贴（微信内部复制消息还会写入私有格式 `WeChat_RichEdit_Format` / `WeChat_ChatItem_Format`，简单劫持 `CF_UNICODETEXT` 容易破坏微信自身的复制行为）。
2. **反向用法（有用的小辅助，顺带可做）**：拦截「用户按 Ctrl+C 复制 Markdown 消息」的动作，把拿到的纯文本 Markdown 转成 HTML 并以 **`HTML Format`（CF_HTML，含 `Version:0.9` 偏移头）** 写回剪贴板——这样用户粘到 Word、飞书、公众号后台是排好版的富文本；或者一键渲染成 PNG 放进剪贴板供粘贴为图片发送。它不改变气泡显示本身，但可与路线 2 的预览面板合并成一个「复制富文本/复制长图」按钮。

### 路线 4：官方/间接载体（链接卡片、文件预览、笔记、图片气泡等）
这些方式**不改变聊天列表里的文本气泡**，但能间接让对方（或自己）看到渲染好的 Markdown，风险极低甚至零风险：
1. **渲染成高分辨率长图 → 作为图片消息发送（外发最稳，推荐）**：
   - 本地用 Markdown 渲染器（`markdown-it`/`marked` + `highlight.js`）渲染成 HTML，用本机 Edge（Playwright `channel: 'msedge'`，无需额外下载 Chromium）或 WebView2 截图成 2x DPI 的 PNG 气泡样式长图，直接粘贴（`CF_DIB`）或拖入微信发送。
   - 对方收到的就是图片气泡，双端（Windows/Mac/iOS/Android）100% 原样显示粗体、代码块高亮、表格，**零注入、零封号、跨平台、立刻可用**。缺点是文字不能直接复制（可再附一条原文文本或 `.md` 文件）。「富文本转长图」也是排版圈公认的绕开微信富文本限制的通行办法（参考讨论：`https://blog.51cto.com/u_16213579/11633067`）。
2. **发送 `.md` 文件，利用官方 `.md` 预览（灰度中，零第三方干预）**：
   - 据凤凰网 2026-08-07 报道（`https://tech.ifeng.com/c/8vOejKNjHcu`），微信正在灰度支持直接点开聊天里的 `.md` 文件查看渲染结果。用户只需把 Markdown 保存为 `xxx.md` 文件发进聊天即可。非所有账号已获灰度资格，需实测确认。
3. **发送链接卡片（appmsg `type=5`）**：
   - 通过 `wxhelper`（发 XML 文章接口）或 `WeChatFerry`（`sendXml`）可发送带标题 `<title>`、摘要 `<des>`、封面图的卡片气泡；也可手动建公众号草稿/收藏笔记后转发成卡片。
   - 卡片只有标题 + 两三行摘要 + 缩略图的固定模板，**摘要里放不了渲染后的表格/代码块/粗体**。若为了调 `sendXml` 而注入 Hook，又回到路线 1 的风控与版本维护成本，得不偿失。
4. **笔记（收藏笔记）转发**：
   - PC 4.1.12 内测笔记支持标题、加粗、斜体、高亮、引用、列表等 Markdown 语法（`https://g.pconline.com.cn/x/2178/21785584.html`）。转发笔记到聊天，对方点开后是笔记详情页渲染效果，但不是聊天气泡内直接渲染，且本机 3.9.5.81 无此内测功能。
5. **内置浏览器/小程序/公众号窗口**：正如题目所述不算聊天气泡，微信自己有内嵌网页也是另开 `CefWebViewWnd`/`XWeb` 独立窗口（目录里有 `mmmojo.dll` 进程通信库），从不把浏览器内核嵌进聊天列表气泡里。

---

## 5. 路线对比总表

| 维度 | 路线 1：注入 Hook 改气泡自绘 | 路线 2B：外部悬浮/侧边 Markdown 面板 | 路线 2A：外部气泡原位覆盖浮窗 | 路线 3：富文本粘贴发送 | 路线 4：图片气泡 / `.md` 文件外发 |
|---|---|---|---|---|---|
| 改的是谁的显示 | 仅本机（但改的是微信进程内部） | 仅本机 | 仅本机 | 本地输入框暂时富文本，**发送后双方仍纯文本**（图片拆成图片气泡） | **对方也能直接看到**（图片双端直接可见；`.md` 需点开且看灰度） |
| 本机 3.9.5.81 技术原理 | 注入 x64 DLL，MinHook 内部未导出函数 `weui::CTextViewUI::MakeTextLayout`/`Draw` 与尺寸计算 | 纯外部进程 UIA 读 `ListItemControl.Name` + `BoundingRectangle`，WebView2 渲染 HTML | 同左，对齐气泡坐标用同色圆角背景遮盖原文字 | `SetClipboardData(HTML Format/RTF)` 粘贴后 Enter 发送 | Playwright/Edge 或 WebView2 渲染 HTML 截长图，以图片/文件发送 |
| 开发工作量 | **极大**（逆向 68MB 无导出 DLL + C++ Skia/自绘管线 + 自算行高 + 事件交互，按月计） | **很小**（熟悉 C#/Python 的话 2–5 天可出好用 MVP） | **中等**（比 2B 多 1–2 周处理滚屏同步、底色遮盖、鼠标穿透与遮挡判断） | 很小（几小时写剪贴板脚本） | 很小（几十行渲染截图脚本；手拖或自动发图） |
| 微信小版本升级存活率 | **极低**（`WeChatWin.dll` 内部偏移/字节特征随版本变，崩溃风险高） | **很高**（UIA 控件树与文本属性跨 3.9.x 高度稳定，wxauto 一套代码覆盖整个 3.9.X） | **较高**（逻辑同 2B，UIA 属性微调影响极小，主要维护自己 UI 细节） | 高（剪贴板机制不变），但功能本身达不到富文本气泡目的 | 极高（图片消息协议永远不会变；`.md` 预览看官方灰度） |
| 封号 / 风控风险 | **高**（DLL 注入、内存页改写、`VerifyDllReport` 校验、杀软报毒；wxhelper README 明示可能封号） | **极低**（只读 UIA，和屏幕阅读器性质一样，不注入不碰内存） | **极低**（只读 UIA + 普通系统窗口绘制） | 低（模拟正常粘贴输入，非注入） | **零**（正常发图片/发文件） |
| Markdown 表现力（表格/代码高亮/公式） | 受限（自绘控件里塞 HTML 很难做，纯 Skia 画表格很痛苦） | **完美**（完整 Chromium/WebView2 渲染，表格、代码高亮、KaTeX 都行） | **完美**（同上，只是外层定位要对齐） | **差/无效**（发出后格式丢失） | 图片表现力完美（但不能选字复制，需附原文或文件） |
| 对「方便、容易、易维护」的契合度 | ★☆☆☆☆（不推荐） | ★★★★★（**本机自用首选第一步**） | ★★★★☆（**本机自用终极形态，在 2B 基础上迭代**） | ★★☆☆☆（不适合气泡目标，仅作辅助复制功能） | ★★★★☆（**外发给别人看的首选**） |

---

## 6. 最终明确结论与排序

### 结论前提：先分清「给谁看」
- **目标 A：你自己（本机）在聊天窗口里直接看到渲染后的 Markdown 气泡/内容** → 选 **路线 2**（本机恰好是 3.9.5.81 x64，UIA 直读原文与坐标的条件极好）。**绝对不要走路线 1 注入 Hook 改气泡**：3.x 是 DuiLib/Skia 自绘且零 UI 导出符号，没有 `QTextDocument` 可用，维护与封号成本都不可控。
- **目标 B：让聊天对面的朋友/群友也看到渲染后的粗体、代码块、表格** → 本地怎么改对方屏幕都看不见（对方的微信不改就不会变），**只能选路线 4 的「渲染成长图作为图片发送」（立刻全平台可用）或「发 `.md` 文件走官方预览」（灰度中）**。路线 3 富文本粘贴**无法**实现富文本发送（发送后变纯文本）。

### 综合排序（按「方便、容易、易维护」权重，并贴合本机 3.9.5.81）
1. **路线 2B（外部 UIA 读取 + 置顶 Markdown 预览面板/悬浮窗）—— 自用首推，最快落地、最好维护。**
2. **路线 2A（外部气泡原位覆盖渲染浮窗）—— 在 2B 跑通后升级，实现最接近「原生气泡变 Markdown」的视觉效果。**
3. **路线 4（Markdown 渲染长图发图片气泡 / 发 `.md` 文件）—— 需要让对方也看到效果时的唯一低门槛正解**（可与 2B/2A 面板结合：预览面板旁放「一键发图给当前聊天」「导出 .md 发送」按钮，形成完整闭环！）。
4. **路线 3（富文本剪贴板粘贴）—— 不解决气泡渲染**，只建议作为预览面板里的「复制为富文本（`CF_HTML`）供粘贴到外部编辑器」辅助按钮。
5. **路线 1（注入 Hook 改气泡绘制）—— 不推荐**（仅在有专门逆向团队、不计维护成本且不担心主号风控时才考虑，作为纯技术研究）。

---

## 7. 推荐工具栈与具体实现要点

### 7.1 本机自用渲染方案（路线 2B → 2A）推荐工具栈
两套任选（按团队/个人熟悉程度挑）：
- **方案甲（Windows 原生最佳性能与最稳 UIA）：C#（.NET 8）+ WPF + WebView2 + UIA COM**
  - 语言/包：`net8.0-windows`，NuGet `Microsoft.Web.WebView2`（本机若装了 Win10/11 基本自带 WebView2 Runtime）+ `Interop.UIAutomationClient`（或用 `FlaUI.Core` / `FlaUI.UIA3` NuGet 封装，更省事；`System.Drawing.Common` 用于 1x1 像素取色识别气泡底色）。
  - 窗口设置：WPF `Window` 设置 `WindowStyle=None`、`ResizeMode=NoResize`、`AllowsTransparency=True`、`Background="Transparent"`、`Topmost="True"`、`ShowInTaskbar="False"`；跨进程点击穿透通过 Win32 `GetWindowLongPtr`/`SetWindowLongPtr` 给窗口 HWND 加 `WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_LAYERED`（注意 WPF `AllowsTransparency` 与 `WS_EX_LAYERED` 组合在某些版本下用无边框普通窗口 + `WindowBackdropType` 或不透明圆角面板更稳——**2A 原位覆盖本来就要不透明气泡底色来遮住原文字，反而不需要全窗透明，普通 `WindowStyle=None` 背景透明圆角即可，最稳**）。
  - Markdown 渲染：内嵌本地静态页 `index.html`（离线打包 `marked.min.js` 或 `markdown-it.min.js` + `highlight.js` + `DOMPurify.sanitize` 防 XSS），通过 `webView2.ExecuteScriptAsync("renderMsg(id, mdText, theme)")` 增量更新；气泡左右方向直接传 `isSelf` 布尔值切换绿/白主题 CSS。
- **方案乙（上手最快、Python 生态现成）：Python 3.11+ + `uiautomation`（或直接用 `wxauto` 开源包）+ PySide6（`PySide6.QtWebEngineWidgets.QWebEngineView`）**
  - UIA 直接用 `wxauto` 里带出来的 `wxauto/uiautomation.py`（或 pip 包 `uiautomation`），它本身就是纯 Python ctypes 封装好的 UIA 客户端，支持 `WindowControl(ClassName='WeChatMainWndForPC')` / `ClassName='ChatWnd'` 以及 `BoundingRectangle` 属性。
  - 悬浮面板/覆盖窗口用 `PySide6.QtWidgets.QWidget`（`Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool`，鼠标穿透加 `Qt.WA_TransparentForMouseEvents` 与 `WS_EX_TRANSPARENT`）内嵌 `QWebEngineView` 渲染 HTML。

**拿消息原文与坐标的关键代码逻辑（针对本机 3.9.5.81，伪代码/Python 示意）：**
```python
# 主窗口内嵌聊天列表，或独立聊天窗口 ClassName='ChatWnd'
main = auto.WindowControl(searchDepth=1, ClassName='WeChatMainWndForPC')
msg_list = main.ListControl()          # 聊天消息列表（可先打印主窗口 UIA 树确认 ListControl 下标）
for item in msg_list.GetChildren():
    if item.ControlTypeName != 'ListItemControl':
        continue
    text = item.Name or ''             # 3.x 文本气泡原文（保留 Markdown 原符号，无需 OCR！）
    rect = item.BoundingRectangle      # 屏幕绝对坐标 (left, top, right, bottom)
    if not text or text in ('[图片]', '[文件]', '[语音]', '[视频]', '[链接]') or text.startswith('[位置]'):
        continue                       # 跳过非纯文本气泡
    if not looks_like_markdown(text):  # 正则检测 ```、**、##、| --- |、> 、- 等
        continue
    # 判断左右（区分自己/好友）：参考 wxauto 用 ButtonControl 头像 x 坐标与列表中线比较
    # 用 GetWindowRect(main.HWND) 过滤滚出可见区域的 item（top < chat_top 或 bottom > chat_bottom）
```
- 注意 UIA 线程与超时：UIA 跨进程调用每个 COM 属性读取都是一次 RPC，遍历几十个控件需几十到几百毫秒。务必：
  - 单独开一个后台 UIA 线程（`comtypes`/`uiautomation` 需 `CoInitialize`），设置较短超时（参考 `wxauto` 里 `uia.SetGlobalSearchTimeout` 用法）；
  - **批量缓存属性或用 `FindAll` + `CacheRequest` 一次拉取多个控件的 `Name`/`BoundingRectangle`/`ControlType`**（FlaUI 支持 CacheRequest，性能比逐个 `item.Name` 跨进程读快 10 倍以上，可以避免滚动卡顿）；
  - 去重键用 `hash(text + str(sender_side) + str(round(rect.top/10)))`，不要单用 `GetRuntimeId()`（虚拟列表复用会重用控件 RuntimeId）。

**浮窗跟随与安全显示规则：**
- 用 Win32 `SetWinEventHook` 或 UIA 原生 `AddAutomationEventHandler(TreeChangeEvent)` 监听微信窗口位置/尺寸变化与列表结构变化；做不到时退化为 50–100ms 定时器轮询。
- 每帧检查：`GetForegroundWindow()` 是否属于微信进程且 `IsWindowVisible(hwnd)` 且未最小化，并且 `WindowFromPoint` 测浮窗中心点底层窗口属于微信 HWND 树（防其他窗口盖住微信时浮窗乱入）。
- 键盘鼠标不抢焦点：WPF 设 `Focusable=False`，Win32 窗口样式加 `WS_EX_NOACTIVATE`，避免点一下浮窗导致微信输入框失焦。

### 7.2 让对方也看到效果的配套外发工具（路线 4 图片/文件）
- Node.js 18+ 脚本（或 Python 脚本用本机 Edge 路径直接 `msedge.exe --headless --screenshot` 也行）：
  - 用 `marked` + `highlight.js`（配 GitHub 浅色代码主题）生成一段宽度固定 720px、白底或气泡绿底的 HTML，内联全部 CSS（不依赖外网 CDN，保证离线与微信内置预览安全）。
  - 用 Playwright 连接本机 Edge（`chromium.launch({ channel: 'msedge' })`）设 `deviceScaleFactor: 2` 截图输出 `out.png`。
  - 发送方式：最简单是把 PNG 路径写入剪贴板 `CF_HDROP`（或 PowerShell `Set-Clipboard -Path out.png` 后 Ctrl+V），或调 `wxauto` 的 `SendFiles(['out.png'])` 自动发进当前聊天。同时也可以写出 `消息.md` 文件供对方下载后用官方 `.md` 预览查看可复制文字。

### 7.3 如果未来升级到微信 4.x 怎么办（次要对比备忘）
- 4.x 窗口类为 `Qt51514QWindowIcon`（Qt 5.15.14），主程序 `Weixin.dll`，消息绘制在 `mmui::*` 自绘组件（`MMUIRenderSubWindow*`）中，不是 DuiLib。
- 4.x 默认不开 Qt 无障碍树（4.0.6+ 引入 `WA_MSAADisabled`/按需暴露策略），直接 UIA 拿不到消息 `Name`（来源：`https://github.com/Hello-Mr-Crab/pywechat/issues/84`、`https://github.com/yinkaisheng/Python-UIAutomation-for-Windows/issues/297`、`https://github.com/fanyuantaier/wechatauto-replica`）。
- 届时有两条**不用改内存/不注入**的退路：
  1. 用系统屏幕阅读器标志开启无障碍（Windows 设置里开启讲述人/屏幕阅读器，或调 `SystemParametersInfo(SPI_SETSCREENREADER, 1)` 触发 Qt 按需暴露 UIA 树——BetterWX 的「无障碍读取控件」也是这个原理，`src/uia.rs`），部分 4.x 版本可被正常读取 UIA，但微信后续版本仍在收紧；
  2. **屏幕截图区域 OCR**（Windows 10/11 自带 `Windows.Media.Ocr` 完全离线免费，无需调外部服务，也支持中文）+ 绿/白气泡色块轮廓像素检测。OCR 对代码缩进和表格竖线易认错，因此 4.x 更推荐「侧边 Markdown 预览面板」（容错的卡片式展示）而非强行原位遮盖。

---

## 8. 主要参考来源 URL 汇总

本机检查（无外部 URL，均为本机磁盘 PE 文件只读解析）：
- `D:\Program Files\Tencent\WeChat\WeChat.exe`（3.9.5.81, x64）
- `D:\Program Files\Tencent\WeChat\[3.9.5.81]\WeChatWin.dll`（3.9.5.81, x64, 68,483,464 字节）
- `D:\Program Files\Tencent\WeChat\[3.9.5.81]\WeChatResource.dll`（WXZ #8888 魔数 `zxiw1000`）、`WeUIResource.dll`
- `C:\Users\401li\AppData\Roaming\Tencent\WeChat\XPlugin\Plugins\`（WeChatOCR 7079、RadiumWMPF 14185、ThumbPlayer 4073 等）

外部来源：
- WeChatFerry 仓库与 README：`https://github.com/lich0821/WeChatFerry`、`https://raw.githubusercontent.com/lich0821/WeChatFerry/master/README.MD`
- wxhelper 仓库与 README：`https://github.com/ttttupup/wxhelper`、`https://raw.githubusercontent.com/ttttupup/wxhelper/main/README.md`
- ComWeChatRobot 仓库与 README：`https://github.com/ljc545w/ComWeChatRobot`、`https://raw.githubusercontent.com/ljc545w/ComWeChatRobot/master/README.md`
- RevokeMsgPatcher：`https://github.com/huiyadanli/RevokeMsgPatcher`
- BetterWX（含源码树 `src/revoke/x64/pe.rs`、`src/feature.rs`、`src/uia.rs`、`src/time.rs`）：`https://github.com/zetaloop/BetterWX`、`https://raw.githubusercontent.com/zetaloop/BetterWX/master/README.md`
- Mac 4.x 插件 SovietExtension（「QT 化之后逆向起来比较麻烦」原话出处）：`https://github.com/MustangYM/SovietExtension`、`https://raw.githubusercontent.com/MustangYM/SovietExtension/main/README.md`
- wxauto（开源版 3.9.X UIA）：`https://github.com/cluic/wxauto`、`https://raw.githubusercontent.com/cluic/wxauto/main/wxauto/elements.py`、文档 `https://docs.wxauto.org`
- wxauto4（空壳仓库引流商业版）：`https://github.com/cluic/wxauto4`
- 微信 4.x UI/Hook 研究与自动化证据：
  - `https://github.com/fanyuantaier/wechatauto-replica`（4.1–4.2 `Weixin.dll`、窗口类 `Qt51514QWindowIcon`、`mmui` 自绘、Qt 无障碍树 1 字节开关、风控强制下线自述）
  - `https://github.com/Hello-Mr-Crab/pywechat/issues/84`（4.0.6+ 关闭无障碍 UI 树，`inspect.exe` 拿不到子控件）
  - `https://github.com/yinkaisheng/Python-UIAutomation-for-Windows/issues/297`（微信 4.0 Qt UIA 拿不到 Name/Value）
  - `https://github.com/snowie2000/mactype/issues/1074`（微信 4.0 Qt+C++ 架构与字体 Hook 失效）
  - `https://github.com/Dingye233/wechat-group-agent/blob/main/docs/WECHAT_ADAPTERS.md`（wcferry 与 3.9/4.x 版本适配对照）
- 微信官方 Markdown 能力边界：
  - ClawBot 单聊 Markdown（限单聊）全文报道：`https://post.smzdm.com/p/ak8pxkd9/`；腾讯云问答 `https://cloud.tencent.com/developer/ask/2211450`
  - PC 4.1.12 内测「笔记」支持 Markdown：`https://g.pconline.com.cn/x/2178/21785584.html`、`https://m.zol.com.cn/article/12134566.html`
  - `.md` 文件直接预览渲染（灰度，凤凰网 2026-08-07）：`https://tech.ifeng.com/c/8vOejKNjHcu`
  - 官网版本（4.2.2）：`https://pc.weixin.qq.com/`
- 4.x 注入/Hook 风控与难度社区报道：
  - `https://blog.csdn.net/Sereneoned/article/details/171864028`（「零 Hook 给微信 4.x 装上 AI 智能助理」，讨论内存 Hook 小版本一更新就崩、注入风险高）
  - `https://ask.csdn.net/questions/9411618`（4.0 强化反调试导致插件注入失败/闪退）
  - `https://blog.csdn.net/2503_90751789/article/details/156488456`（Frida Hook 4.0 mars 底层发送）
  - `https://blog.csdn.net/WWW7530471/article/details/155491177`（4.0.3 起 Windows/Mac UI 框架统一为跨平台自绘）
- 外部悬浮贴图/OCR/排版辅助生态：
  - PixPin（截图+贴图置顶+OCR+翻译）：`https://pixpin.cn/`
  - 富文本长图替代方案讨论（51CTO）：`https://blog.51cto.com/u_16213579/11633067`
