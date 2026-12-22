# Codex Beacon

[简体中文](README.md)

Codex Beacon is a Windows x64 system tray companion for Codex. Its floating status indicator shows the project, a short conversation title, the current activity and elapsed time. Open the compact session list to jump to a conversation or review a permission request. The full view adds reply previews and diagnostic details. The current interface is primarily in Chinese.

### Attention badge and approvals

Native Windows version 2.2.9 synchronizes unread dots with Codex. Finished, read conversations without pending actions are hidden. Running tasks and pending approvals or questions remain visible. While the tray application runs, it checks all tracked main conversations, including hidden ones, with a three-second pause between passes. The list retains conversations updated within 24 hours and at most five finished records. Old unread markers do not bypass these limits. New activity that updates a conversation makes it eligible again. Use the envelope icon to mark a conversation read. Opening the list does not mark it read. There is no history view; use Codex to revisit older chats. When receipts are unavailable, a bounded recent list remains available. This native Windows build is released separately from the public cross-platform package.

The badge counts unanswered questions plus sessions waiting for permission. Viewing the list does not dismiss them. Question counts are inferred from local session records and can differ from the live client. Answer question cards in the Codex desktop app. For permission requests, review the tool, working directory and arguments before granting one-time approval. Closing the review or letting it expire delegates the decision to Codex.

### Supported systems

Windows x64 is supported. The application uses WPF and Windows Forms. There is currently no macOS build for Intel or Apple Silicon.

### Run or build

Extract the Windows portable package to a permanent folder, exit any existing tray instance, and run `Install.cmd`. Start a fresh Codex session and review hook trust if prompted. Use `Start.cmd` for subsequent launches. Opening a conversation requires a Codex desktop client registered for the `codex://` protocol.

To build on Windows with the .NET 10 SDK, run `.\scripts\publish.ps1`, copy the contents of `packaging` into `artifacts\publish`, then run `Install.cmd` there.

### Data and credits

The tool reads lifecycle hook payloads, the local session title index and tracked session logs. State is stored under the user's Codex home in `statusbar`. Reply previews and diagnostic fields can contain local paths or command text.

Based on [kevinspruill/codex-status](https://github.com/kevinspruill/codex-status). Codex Beacon is an independent customization and is not affiliated with OpenAI.

[Changelog (Chinese)](CHANGELOG.md)
