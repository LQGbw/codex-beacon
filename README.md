# Codex Beacon 会话灯 · OpenAI Codex 桌面状态监视器

[English](README.en.md) · [版本日志](CHANGELOG.md)

在运行多个 Codex 会话时，怎么知道哪个项目已完成、哪个还在等你批准？Codex Beacon 会话灯通过 Codex hooks，把会话状态、耗时和待处理角标显示在桌面悬浮条上。点击即可跳回对应对话；在 Windows 系统托盘或 macOS 菜单栏中也能打开会话列表。

Codex Beacon is a local OpenAI Codex status monitor for the Windows system tray and macOS menu bar. Track sessions and review approval requests without keeping the chat window in front.

## 下载安装

[Windows x64 (.exe)](https://github.com/LQGbw/codex-beacon/releases/latest/download/CodexBeacon-Windows-x64-Setup.exe) · [Mac Apple Silicon (.dmg)](https://github.com/LQGbw/codex-beacon/releases/latest/download/CodexBeacon-macOS-arm64.dmg) · [Mac Intel (.dmg)](https://github.com/LQGbw/codex-beacon/releases/latest/download/CodexBeacon-macOS-x64.dmg)

安装包内置 Python。Windows 双击安装程序。Mac 请按芯片选择版本，打开磁盘映像，把 Codex Beacon 拖入「应用程序」后启动。首次启动会注册钩子，新开一个 Codex 会话即可查看状态。安装包未使用商业代码签名，Mac 版未经 Apple 公证。

## Windows 从源码安装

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

macOS 原生检查覆盖菜单栏、窗口、单实例及钩子调用；查看仓库 Actions 中的 macOS desktop 运行结果。项目独立于 OpenAI。此前的本机原型曾参考 kevinspruill/codex-status；此公开版本使用本仓库中的 Python 实现。

## 开发验证

在仓库根目录运行 python -m unittest -v。beacon.py 负责钩子和存储，desktop.py 负责界面与审批，questions.py 识别异步问题及答复。
