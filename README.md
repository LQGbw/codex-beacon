# Codex Beacon · 会话灯

本仓库目前提供项目说明和迭代日志。1.0.0 为本地打包版本，尚无公开源码或安装包。

[English](README.en.md)

Codex Beacon 是一个 Windows x64 桌面托盘工具，用悬浮条展示 Codex 会话状态。多个项目同时运行时，可以直接看到哪个对话在执行、哪个需要批准、哪个还有问题待回答。

### 日常使用

| 入口 | 能做什么 |
| --- | --- |
| 悬浮条 | 查看项目名、对话名前 3 个字、当前状态和耗时。悬停查看完整名称。 |
| 红色数字角标 | 汇总已追踪会话中的待回答题数和等待批准的会话数；打开列表查看不会清零。 |
| 简洁模式 | 在一行内查看会话，点击右侧图标打开对应 Codex 对话或查看批准请求。 |
| 完整模式 | 查看最近回复、更新时间和技术详情。 |
| 单次批准 | 在确认窗口核对工具、工作目录和参数，再决定是否批准本次操作。关闭或超时后交回 Codex。 |

问题卡的选项和自由文本在 Codex 对话里提交。待回答数量根据本地问题与答复记录推断；同一会话的新普通消息会取代之前未答的卡片。它可能与客户端当前显示的卡片有差异。

### 平台

目前支持 **Windows x64**。界面使用 WPF，托盘使用 Windows Forms。**macOS 暂无可运行版本**，包括 Intel 和 Apple Silicon。

### 安装与运行

有 Windows 便携包时，完整解压到固定目录，退出正在运行的旧托盘，双击 `Install.cmd` 注册当前用户的钩子并启动。新建 Codex 会话，按客户端提示检查并信任钩子。以后双击 `Start.cmd` 即可。会话跳转需要已注册 `codex://` 协议的 Codex 桌面端。

从源码构建需要 Windows 和 .NET 10 SDK。在项目根目录运行：

```powershell
.\scripts\publish.ps1
Copy-Item .\packaging\* .\artifacts\publish\
.\artifacts\publish\Install.cmd
```

### 本地数据与来源

工具通过 Codex 生命周期钩子收集状态，默认写入当前用户的 `.codex/statusbar`。为显示对话标题与待回答数，还会读取本地 `session_index.jsonl` 和已追踪会话的记录。完整模式可能展示项目路径、命令或回复片段，分享截图前请检查内容。

本项目基于 [kevinspruill/codex-status](https://github.com/kevinspruill/codex-status) 定制，与 OpenAI 无官方隶属关系。上游提供了 Windows 托盘、悬浮条和生命周期钩子的基础实现。

[版本迭代日志](CHANGELOG.md)
