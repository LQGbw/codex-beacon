Windows 原生版 2.3.0：Antigravity 状态接入预览，保留原有紧凑 WPF 界面和 Codex 已读管理。

- 新增 Antigravity 桌面端本地实时读取：启动恢复已有主对话，每轮检查间隔约 3 秒，显示真实标题及运行／空闲状态。
- 新增可选观察钩子及 `Enable-Antigravity.cmd`，跟踪工具状态和 ask_question 待回答问题，保留其他钩子配置。
- C/A 区分来源，来源与完整会话 ID 联合定位，Codex 已读回执不影响 Antigravity。
- 修复实时状态与钩子合并时的旧事件覆盖问题；空闲记录也纳入最多 5 条限制，保留默认 24 小时筛选。
- 实时接口无法提供准确本轮开始时间，相关行不再显示推算耗时。
- 36 项 .NET 自动测试通过；本机验证实时读取，待回答钩子仅完成模拟事件验证。
- Antigravity 精准跳转、已读同步、直接审批及回复预览未接入，仍需回原应用操作。此次为 Windows 原生版接入预览，Python／Mac 包维持 2.2.5。

下载 `CodexBeacon-Windows-Native-x64.zip`，完整解压到固定目录，退出旧会话灯，运行 `Install.cmd`；以后用 `Start.cmd`。包含 .NET 运行时，无需安装 Python 或开发环境。安装包未进行商业代码签名。

Antigravity 实时状态读取随托盘启动；待回答及工具状态需另运行 `Enable-Antigravity.cmd` 注册观察钩子。本机已验证 Antigravity 桌面端 2.41.1，尚未验证其他版本或 IDE 形态。未知状态不会推断为完成，未提供接口的操作不会显示为可用。

Mac 和 Python Windows 版本仍见 [跨平台 v2.2.5](https://github.com/LQGbw/codex-beacon/releases/tag/v2.2.5)，不包含此次接入。

原生源码位于 `windows-native/`，基于 kevinspruill/codex-status 定制。发布流程运行 .NET 测试，并附 SHA-256 校验文件。
