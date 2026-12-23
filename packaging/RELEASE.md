Codex Beacon 2.4.0：Mac 接入 Antigravity 状态预览，保留 Codex 已读管理。

## Python／Mac 2.4.0 · Antigravity 状态接入预览

- Mac Apple Silicon、Intel 和共享 Python Windows 实现接入 Antigravity 本地实时会话读取，启动恢复标题与运行／空闲状态，每轮检查间隔约 3 秒。
- 列表用 C/A 区分应用，按来源＋完整会话 ID 去重；Codex 已读回执和操作不会用于 Antigravity。
- 新增菜单「启用 Antigravity 提醒」，注册独立命名的观察钩子；保留其他配置，变更前备份，输出始终为 `{}`。
- 跟踪工具事件和 ask_question 待回答问题；对应工具结束或新完成状态清除提醒，旧实时查询不会覆盖新问题。
- 保留近 24 小时、最多 5 条完成／空闲记录；有问题的近期会话继续显示。实时接口无法给出准确耗时时不显示耗时。
- 精准跳转、已读同步、直接审批和回复预览尚不支持 Antigravity，与 Windows 原生版接入范围一致。
- 新增跨来源冲突、分页接口、钩子调用、配置保留和状态合并测试；Mac 安装包增加实际二进制钩子检查。
- Python 客户端已与 Windows 上真实 Antigravity 2.41.1 互通。真实 Mac 上的 Antigravity 端到端状态／提问联动尚需用户环境验证。

下载对应的 `CodexBeacon-macOS-arm64.dmg`（Apple Silicon）或 `CodexBeacon-macOS-x64.dmg`（Intel）。退出旧会话灯，将应用拖入 Applications 替换并启动。内置 Python，原有设置和数据保留。

启动后自动读取 Antigravity 桌面端的已有会话；需要工具状态和待回答角标时，在菜单栏或悬浮条右键菜单选择「启用 Antigravity 提醒」，再在 Antigravity 新开或继续对话。仅观察，不自动批准或作答。问题仍需回原应用处理。移动应用后重新启用钩子。

C = Codex，A = Antigravity。实时读取依赖本地 daemon 接口和默认 ~/.gemini 数据目录；IDE 形态未验证。接口失联不代表任务完成，已收到的钩子记录可能保留到过期。

共享 Python Windows 安装程序同步更新；WPF 原生版仍使用 windows-v2.3.0。安装包未商业签名，Mac 未 Apple 公证；提供 SHA256SUMS.txt。
