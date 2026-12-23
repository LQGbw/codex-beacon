# Codex Beacon — Desktop session assistant for OpenAI Codex

[简体中文](README.md) · [Changelog](CHANGELOG.md)

## Antigravity integration (Windows native 2.3.0 / Mac and Python 2.4.0 preview)

Reads existing main conversations from the local Antigravity desktop service at startup, with approximately three seconds between polling passes. Shows actual titles and running/idle states without waiting for new hooks. C/A source badges and provider-qualified conversation IDs keep Codex and Antigravity separate. The 24-hour window and shared five-record inactive limit remain; archived and child conversations are excluded.

On Mac/Python, choose “启用 Antigravity 提醒” (Enable Antigravity reminders) from the menu bar or floating-bar context menu. Windows native users run `Enable-Antigravity.cmd`. This enables finer tool states and question reminders. This adds a named observer to `.gemini/config/hooks.json`, preserves other configuration and backs up an existing configuration before changes. The hook returns `{}` and never approves or answers on your behalf. Enable reminders again if you move the installation. Source users can also run `python beacon.py install-antigravity`.

The new Python client was verified against a real Antigravity desktop 2.41.1 on Windows. Mac validation covers simulated endpoints, UI and packaged hook checks; end-to-end use with Antigravity on a real user Mac still needs verification. Question hooks have simulated-event coverage but have not been verified end to end with a real question. Exact conversation links, read-state synchronization, direct approvals and reply previews are not implemented for Antigravity. Return to Antigravity for those actions; existing Codex features remain. Project names require hook working-directory data. Live-only rows omit elapsed time because the API does not supply a reliable turn start time.

The client only contacts the local loopback service; connection tokens remain in memory and are not written to state or logs. A read failure is not treated as completion. Existing hook records may remain until they expire, so the display is not proof that a background process is alive. Other Antigravity versions and IDE variants are not verified. Mac/Python 2.4.0 provides the same preview scope. Discovery reads ~/.gemini/antigravity/daemon/hub_*.json. BEACON_ANTIGRAVITY_HOME can override the .gemini root.

Codex Beacon is a desktop session assistant for OpenAI Codex on Windows and macOS. When several conversations are open, the floating status bar shows which project is running and how many items need your attention. Open the session list to read recent replies, check pending questions and approval requests, or jump back to a conversation. The list is also available from the Windows system tray or macOS menu bar.

## Versions and downloads

| Version | Platform | Features and download |
|---|---|---|
| **Windows native 2.3.0** | Windows x64, WPF | Compact UI and Codex read-state management, plus preview Antigravity status monitoring. [Portable ZIP](https://github.com/LQGbw/codex-beacon/releases/download/windows-v2.3.0/CodexBeacon-Windows-Native-x64.zip) · [Source and instructions](windows-native/README.en.md) |
| Python cross-platform 2.4.0 | Windows, macOS Apple Silicon / Intel | Status, links, approval entry points, reply previews, Codex read-state synchronization and preview Antigravity monitoring. [Release](https://github.com/LQGbw/codex-beacon/releases/tag/v2.4.0) |

Extract the native ZIP, exit the old tray, then run `Install.cmd` once and `Start.cmd` for later launches. The .NET runtime is included. Native source lives in `windows-native/`; root-level setup scripts still launch the Python implementation.

The native list retains conversations updated within 24 hours and at most five finished records. Read, finished conversations without pending actions are hidden. Running and pending recent conversations remain. Old unread markers do not bypass the recency or count limits. Background checks include hidden tracked conversations; new activity updates make them eligible again. There is no history view; use Codex to revisit older chats.

## macOS read-state management (2.3.1)

Apple Silicon and Intel builds now show synchronized unread dots, an envelope action to mark a Codex conversation read, and automatic hiding of read completions without pending actions. Merely opening the list does not mark anything read. Background checks include hidden tracked main conversations, with about three seconds between passes. New activity makes conversations eligible again. The 24-hour / five-completion limits remain, and the history entry has been removed.

Requires a local Codex build supporting the experimental read-state API. Missing receipts remain unknown, with a bounded recent list available. Writes use revision checks; conflicts require another user click after refresh, never an automatic write retry. Discovery checks Codex.app and ChatGPT.app in /Applications and ~/Applications, then local runtime/PATH locations. BEACON_CODEX_PATH can specify the executable.

Quit the old tray, replace the app using the new DMG, and launch. Existing settings and records remain; the old history preference is ignored. Source installation now includes all activity/read-state modules. The Mac UI retains its own implementation; this is functional alignment, not WPF pixel parity. Antigravity status monitoring is included starting in 2.4.0, matching the Windows native preview scope. Automated checks cover RPC, selection rules and Mac UI/install smoke tests; end-to-end receipts with a signed-in Codex on a user's Mac still require validation.

## Python cross-platform downloads

[Windows x64 (.exe)](https://github.com/LQGbw/codex-beacon/releases/download/v2.4.0/CodexBeacon-Windows-x64-Setup.exe) · [Mac Apple Silicon (.dmg)](https://github.com/LQGbw/codex-beacon/releases/download/v2.4.0/CodexBeacon-macOS-arm64.dmg) · [Mac Intel (.dmg)](https://github.com/LQGbw/codex-beacon/releases/download/v2.4.0/CodexBeacon-macOS-x64.dmg)

The packages include Python. Run the Windows installer, or open the disk image for your Mac and drag Codex Beacon into Applications. Launch it once to register hooks, then open a new Codex session. The packages lack commercial code signatures and the Mac builds are not notarized.

## Python Windows setup from source

Install Python 3.10+ with Tk and the Windows Python Launcher. Download and extract the repository, then run Install.cmd. It creates a local virtual environment, installs pystray and Pillow, backs up existing hook configuration when changed, registers lifecycle handlers and starts the tray. Review hook trust in a fresh Codex session if prompted. Use Start.cmd thereafter. Exit the old tray before switching versions; existing third-party handlers remain registered.

Click the floating indicator to see sessions, open a conversation, or inspect pending questions and reply previews. Right-click to hide or exit. Use the tray menu to restore the indicator or change its logo and color. Permission requests display the actual tool arguments; only explicit one-time approval returns an allow decision. Question cards are answered in Codex.

## macOS setup from source

On an Intel or Apple Silicon Mac, install Python 3.10+ with Tk (for example the python.org installer), extract this repository, and run `bash Install.command` from its directory. This builds a local launcher at `~/Applications/Codex Beacon.app`, installs the dependencies under the current user, registers hooks and opens the app. The launcher depends on the installed Python environment. Use the macOS menu bar to show or hide the indicator. The review shortcut opens the conversation on macOS. See the macOS desktop workflow for native checks.

## Python cross-platform session filtering

By default, Beacon shows main conversations updated in the last 24 hours, including active and pending work and up to five recently finished sessions. Temporary exec sessions and subagents are filtered. Read completions without pending actions are hidden. There is no history entry; revisit old conversations in Codex. Missing titles show a short session ID. Conversation links use the full ID.

## Platform and data

The Python/Tk application stores settings and SQLite session summaries under the beacon subdirectory of the local Codex home. It restores recent activity from local session logs even when no hook has arrived. It reads local title indexes and tracked session records to infer pending questions. Counts may differ from the client. Start a new session after installation to see activity.

Run python -m unittest -v for the core regression tests. This is an independent project and is not affiliated with OpenAI.

The native Windows implementation in `windows-native/` is based on [kevinspruill/codex-status](https://github.com/kevinspruill/codex-status). Test it with `dotnet test windows-native/CodexStatus.sln -c Release`; package it with `windows-native/scripts/package.ps1`.
