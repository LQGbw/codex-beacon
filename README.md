# Codex Beacon 会话灯 · OpenAI Codex 桌面会话助手

[English](README.en.md) · [版本日志](CHANGELOG.md)

## Antigravity 接入（Windows 原生版 2.3.0，预览）

启动时读取本机 Antigravity 桌面端的主对话，之后每轮检查间隔约 3 秒；无需等新钩子就能显示已有对话的真实标题和运行／空闲状态。列表以 `C` / `A` 区分来源，内部使用“来源 + 完整会话 ID”，避免与 Codex 串号。沿用近 24 小时范围，空闲和结束记录合计最多 5 条，子对话和已归档记录不加入。

需要更细的工具状态和待回答提醒时，运行便携包内的 `Enable-Antigravity.cmd`。它注册当前用户 `.gemini/config/hooks.json` 中独立命名的观察钩子，保留其他配置，变更已有配置前备份。钩子只返回 `{}`，不会代替用户批准或回答。安装目录移动后需重新运行该脚本。

| 能力 | 当前范围 |
|---|---|
| 对话标题、运行／空闲状态 | 已在本机 Antigravity 2.41.1 上读取验证；依赖本地桌面端接口，不保证其他版本或 IDE 形态兼容。 |
| 待回答问题与数字角标 | 已实现 `ask_question` 钩子处理并通过模拟事件测试；真实用户提问事件尚未端到端验证。 |
| 项目名 | 有钩子工作目录时显示项目名；仅有实时接口时显示 Antigravity，不猜测项目。 |
| 本轮耗时 | 仅有实时接口时不显示，因为接口不能提供准确的本轮开始时间。 |
| 精准跳转、已读同步、直接审批、回复预览 | Antigravity 尚不支持；需回 Antigravity 操作。Codex 原有功能保留。 |

仅通过本机回环接口读取会话；连接令牌只在内存中使用，不写入状态或日志。读取失败时不会把失败解释为“已完成”，已有钩子记录仍可能保留到过期，因此界面不是后台进程存活证明。此接入不包含在 Python／Mac 2.2.5 中。

Codex Beacon 是 Windows 和 macOS 上的 Codex 桌面会话助手。同时开着多个对话时，看一眼悬浮条，就能知道哪个项目还在运行、哪个在等你处理。单击悬浮条打开会话列表，可查看最近回复、跟踪待回答问题和审批请求，再用右侧箭头跳回对应对话。

## 版本与下载

| 版本 | 平台 | 功能与下载 |
|---|---|---|
| **Windows 原生版 2.3.0** | Windows x64，WPF | 保留紧凑悬浮条与 Codex 已读管理；新增 Antigravity 状态接入预览。[下载便携包](https://github.com/LQGbw/codex-beacon/releases/download/windows-v2.3.0/CodexBeacon-Windows-Native-x64.zip) · [源码与说明](windows-native/README.md) |
| Python 跨平台版 2.2.5 | Windows、Mac Apple Silicon / Intel | 会话状态、跳转、审批和回复预览；尚未移植已读同步。[版本下载](https://github.com/LQGbw/codex-beacon/releases/tag/v2.2.5) |

原生版完整解压后，退出旧会话灯，首次运行 `Install.cmd`，以后运行 `Start.cmd`。内置 .NET 运行时，无需安装开发环境。原生版源码在 `windows-native/`，仓库根目录的安装脚本仍对应 Python 版。

原生版默认只保留近 24 小时会话，已结束记录最多 5 条；已读且已结束、没有待处理操作的对话自动收起。运行中及待处理的近期会话保留。旧未读标记不会突破时间和数量限制。后台持续检查已追踪主对话，新活动更新会话时间后重新参与筛选。没有历史入口，旧对话直接回 Codex 查看。

## Python 跨平台版下载安装

[Windows x64 (.exe)](https://github.com/LQGbw/codex-beacon/releases/download/v2.2.5/CodexBeacon-Windows-x64-Setup.exe) · [Mac Apple Silicon (.dmg)](https://github.com/LQGbw/codex-beacon/releases/download/v2.2.5/CodexBeacon-macOS-arm64.dmg) · [Mac Intel (.dmg)](https://github.com/LQGbw/codex-beacon/releases/download/v2.2.5/CodexBeacon-macOS-x64.dmg)

安装包内置 Python。Windows 双击安装程序。Mac 请按芯片选择版本，打开磁盘映像，把 Codex Beacon 拖入「应用程序」后启动。首次启动会注册钩子，新开一个 Codex 会话即可查看状态。安装包未使用商业代码签名，Mac 版未经 Apple 公证。

## Python Windows 版从源码安装

需要 Windows、Python 3.10 或以上（含 Tk 和 Windows Python Launcher）、可使用钩子的 Codex 客户端，以及首次安装依赖时的网络连接。

1. 下载仓库 ZIP 并解压到固定目录，或用 Git 克隆本仓库。
2. 从旧版迁移时，先退出旧托盘，避免同时使用两套界面。安装脚本会保留现有的其他钩子，所以旧配置中的处理程序仍可能被 Codex 调用。
3. 双击 Install.cmd 创建项目独立环境、安装依赖、注册当前用户的钩子并启动。打开新会话，如有信任提示请核对命令。
4. 日常双击 Start.cmd。右键悬浮条可隐藏或退出；从任务栏通知区域的灯塔图标可重新显示。

## macOS 从源码安装

使用 Apple Silicon 或 Intel Mac，安装带 Tk 的 Python 3.10+（例如 python.org 的 macOS 安装程序）。从仓库下载并解压源码，在终端进入解压后的目录：

```bash
bash Install.command
```

首次安装需要网络下载 Pillow 与 PyObjC。安装程序在当前用户目录生成 **~/Applications/Codex Beacon.app**，在 **~/Library/Application Support/Codex Beacon** 保存应用和独立 Python 环境，并为当前用户注册钩子。以后可在 Finder 中打开这个应用。退出旧版本后重新运行安装脚本可更新。

菜单栏灯塔可打开会话、唤醒悬浮条和退出；悬浮条支持拖动及 Control 点按。审批窗口提供单次确认，点击面板中的审批入口会打开对应 Codex 对话。会话跳转需已安装支持 codex:// 的客户端。新建 Codex 会话后按客户端提示检查钩子。

## Python 跨平台版会话筛选

默认只显示近 24 小时有更新的主对话，保留活动和待处理会话，以及最多 5 条最近完成记录。临时命令行 exec 执行和子任务会过滤。右键悬浮条或使用托盘菜单中的「显示 / 收起历史会话」可切换历史主对话。缺少标题时会显示短会话 ID，跳转始终绑定完整 ID。

## 日常操作

| 位置 | 操作 |
|---|---|
| 悬浮条 | 查看项目名、对话名前三个字符和本轮耗时。拖动调整位置，单击打开列表。 |
| 简洁 / 完整面板 | 用箭头打开对应 Codex 对话。完整模式展示回复或待回答问题。 |
| 数字角标 | 汇总已追踪会话中的未回答题数和待审批会话数。问题卡请在 Codex 中作答。 |
| 批准请求 | 托盘运行时显示工具、工作目录和完整参数。点击「批准本次」回传一次允许；关闭、超时或交给 Codex 处理会返回默认审批流程。 |
| 托盘外观 | 在「设置外观」选择灯塔或星芒，以及鸢尾紫、孔雀青、珊瑚红三种底色。 |

## 数据与兼容性

除钩子事件外，还会读取近 24 小时有活动的本机会话记录以恢复状态，会话摘要和设置保存在 Codex 主目录下的 beacon 文件夹。安装修改 hooks.json 前会备份已有配置。标题和待回答数依赖本机 Codex 的标题索引和会话记录格式。待回答状态是推断值，可能与客户端实时卡片有差异；对话跳转需要已注册 codex:// 协议的桌面端。数据库可能包含本地路径和最近回复，分享前请检查。

macOS 原生检查覆盖菜单栏、窗口、单实例及钩子调用；查看仓库 Actions 中的 macOS desktop 运行结果。项目独立于 OpenAI。仓库根目录是 Python 独立实现；`windows-native/` 是基于 [kevinspruill/codex-status](https://github.com/kevinspruill/codex-status) 定制的 Windows 原生实现，保留来源说明。

## 开发验证

在仓库根目录运行 python -m unittest -v。beacon.py 负责钩子和存储，desktop.py 负责界面与审批，questions.py 识别异步问题及答复。

Windows 原生版验证：`dotnet test windows-native/CodexStatus.sln -c Release`。打包运行 `windows-native/scripts/package.ps1`，或查看 Windows native Actions。
