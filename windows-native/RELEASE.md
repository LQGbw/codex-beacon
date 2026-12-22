Windows 原生版 2.2.9，包含已读同步、已读收起，以及旧未读对话重新出现的修复。

- 保留紧凑 WPF 悬浮条和简洁／完整会话面板。
- 同步 Codex 已读状态，蓝点显示未读；已读且已结束、没有待处理操作的对话自动收起。
- 后台检查已追踪主对话。默认近 24 小时，最多 5 条已结束记录；旧未读标记不会放大列表。
- 移除历史入口；待批准、待回答和运行中的近期对话继续显示。
- 修复中文接口编码；已读操作使用 revision 校验。

下载 `CodexBeacon-Windows-Native-x64.zip`，完整解压到固定目录。退出旧版会话灯，首次运行 `Install.cmd` 注册钩子，以后使用 `Start.cmd`。程序内置 .NET 运行时，无需准备 Python 或 .NET 环境。安装后如 Codex 提示审核钩子，请核对后信任。已读功能需要支持本地 read-state 接口的 Codex 桌面端，跳转需要 codex:// 协议。

这是 Windows x64 原生版，未进行商业代码签名。Mac 和旧 Python Windows 安装包仍见 [跨平台 v2.2.5](https://github.com/LQGbw/codex-beacon/releases/tag/v2.2.5)，不包含本次已读同步功能。

原生源码位于 `windows-native/`，基于 kevinspruill/codex-status 定制。发布流程运行 22 项 .NET 测试并提供 SHA-256 校验文件。
