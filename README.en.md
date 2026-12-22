# Codex Beacon — Desktop session assistant for OpenAI Codex

[简体中文](README.md) · [Changelog](CHANGELOG.md)

Codex Beacon is a desktop session assistant for OpenAI Codex on Windows and macOS. When several conversations are open, the floating status bar shows which project is running and how many items need your attention. Open the session list to read recent replies, check pending questions and approval requests, or jump back to a conversation. The list is also available from the Windows system tray or macOS menu bar.

## Downloads

[Windows x64 (.exe)](https://github.com/LQGbw/codex-beacon/releases/latest/download/CodexBeacon-Windows-x64-Setup.exe) · [Mac Apple Silicon (.dmg)](https://github.com/LQGbw/codex-beacon/releases/latest/download/CodexBeacon-macOS-arm64.dmg) · [Mac Intel (.dmg)](https://github.com/LQGbw/codex-beacon/releases/latest/download/CodexBeacon-macOS-x64.dmg)

The packages include Python. Run the Windows installer, or open the disk image for your Mac and drag Codex Beacon into Applications. Launch it once to register hooks, then open a new Codex session. The packages lack commercial code signatures and the Mac builds are not notarized.

## Windows setup from source

Install Python 3.10+ with Tk and the Windows Python Launcher. Download and extract the repository, then run Install.cmd. It creates a local virtual environment, installs pystray and Pillow, backs up existing hook configuration when changed, registers lifecycle handlers and starts the tray. Review hook trust in a fresh Codex session if prompted. Use Start.cmd thereafter. Exit the old tray before switching versions; existing third-party handlers remain registered.

Click the floating indicator to see sessions, open a conversation, or inspect pending questions and reply previews. Right-click to hide or exit. Use the tray menu to restore the indicator or change its logo and color. Permission requests display the actual tool arguments; only explicit one-time approval returns an allow decision. Question cards are answered in Codex.

## macOS setup from source

On an Intel or Apple Silicon Mac, install Python 3.10+ with Tk (for example the python.org installer), extract this repository, and run `bash Install.command` from its directory. This builds a local launcher at `~/Applications/Codex Beacon.app`, installs the dependencies under the current user, registers hooks and opens the app. The launcher depends on the installed Python environment. Use the macOS menu bar to show or hide the indicator. The review shortcut opens the conversation on macOS. See the macOS desktop workflow for native checks.

## Session filtering

By default, Beacon shows main conversations updated in the last 24 hours, including active and pending work and up to five recently finished sessions. Temporary exec sessions and subagents are filtered. Toggle history from the floating-bar context menu or the tray menu. Missing titles show a short session ID. Conversation links use the full ID.

## Platform and data

The Python/Tk application stores settings and SQLite session summaries under the beacon subdirectory of the local Codex home. It restores recent activity from local session logs even when no hook has arrived. It reads local title indexes and tracked session records to infer pending questions. Counts may differ from the client. Start a new session after installation to see activity.

Run python -m unittest -v for the core regression tests. This is an independent project and is not affiliated with OpenAI.
