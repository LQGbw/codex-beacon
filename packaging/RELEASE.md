Codex Beacon 跨平台版 2.3.1：为 Mac 同步 Codex 已读管理功能。

## Python／Mac 2.3.1 · Codex 已读管理同步

- Mac Apple Silicon、Intel 及共享 Python Windows 实现新增 Codex 未读蓝点、标记已读和已读完成自动收起。
- 后台检查已收起的已追踪主对话；新活动后重新参与筛选。保留 24 小时／5 条完成记录限制，移除历史入口。
- 通过 app-server 使用 UTF-8 JSON-RPC 与 revision 校验；失败不自动重试写入，未知状态不当成已读。
- 支持 Mac Codex／ChatGPT 应用内置运行程序发现及 BEACON_CODEX_PATH 配置；接口不可用时保留有限近期列表。
- 修复 Mac 源码安装漏拷贝 activity、session_list 模块，加入 read_state；同步应用版本号。
- 新增协议与筛选测试、Mac 信封操作和已安装应用启动检查。真实 Mac 已登录客户端联动尚需用户环境验证。
- 此版本不含 Antigravity；Windows WPF 原生版仍为 windows-v2.3.0。

下载对应的 `CodexBeacon-macOS-arm64.dmg`（Apple Silicon）或 `CodexBeacon-macOS-x64.dmg`（Intel）。退出旧会话灯，将应用拖入 Applications 替换旧版，再启动。安装包内置 Python，无需开发环境，原有配置和会话数据保留。

蓝点显示未读，右侧信封标记已读；打开列表不会自动已读。已读完成对话收起，新活动后重新参与筛选。历史内容直接回 Codex 查看。需要支持已读实验接口的 Codex 桌面客户端；暂不支持时保留近期列表。真实 Mac 已登录 Codex 的联动尚需用户环境验证。

共享 Python Windows 安装程序同时更新；WPF 原生版使用独立 windows-v2.3.0 下载。此版本不含 Antigravity。安装包未商业签名，Mac 未 Apple 公证；提供 SHA256SUMS.txt。
