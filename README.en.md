# Codex Beacon

[简体中文](README.md) · [Changelog](CHANGELOG.md)

An independently implemented Windows system tray and floating status indicator for Codex. It shows the project, a short conversation title, elapsed time, and a badge for inferred unanswered questions and sessions awaiting approval.

## Getting started

Install Python 3.10+ with Tk and the Windows Python Launcher. Download and extract the repository, then run Install.cmd. It creates a local virtual environment, installs pystray and Pillow, backs up existing hook configuration when changed, registers lifecycle handlers and starts the tray. Review hook trust in a fresh Codex session if prompted. Use Start.cmd thereafter. Exit the old tray before switching versions; existing third-party handlers remain registered.

Click the floating indicator to see sessions, open a conversation, or inspect pending questions and reply previews. Right-click to hide or exit. Use the tray menu to restore the indicator or change its logo and color. Permission requests display the actual tool arguments; only explicit one-time approval returns an allow decision. Question cards are answered in Codex.

## Platform and data

Windows only. There is no tested macOS release. The Python/Tk application stores settings and SQLite session summaries under the beacon subdirectory of the local Codex home. It reads local title indexes and tracked session records to infer pending questions. Counts may differ from the client. Start a new session after installation to see activity.

Run python -m unittest -v for the core regression tests. This is an independent project and is not affiliated with OpenAI.
