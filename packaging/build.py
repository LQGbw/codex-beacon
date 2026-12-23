"""Run on the target OS using Python 3.13 and PyInstaller."""
from contextlib import closing
import hashlib
import json
import os
import platform
import plistlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
WIN = sys.platform == "win32"
OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


opts = ["--hide-console", "hide-early", "--hidden-import", "pystray._win32"] if WIN else ["--windowed", "--osx-bundle-identifier", "io.github.lqgbw.codexbeacon"]
run(sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm", "--onedir",
    "--name", "Beacon", *opts, "beacon.py")
runtime = ROOT / "dist" / "Beacon"
if WIN:
    exe = runtime / "Beacon.exe"
else:
    stage = ROOT / "build" / "disk"
    stage.mkdir(exist_ok=True)
    contents = stage / "Codex Beacon.app" / "Contents"
    shutil.copytree(runtime.with_suffix(".app"), contents.parent, dirs_exist_ok=True, symlinks=True)
    exe = contents / "MacOS" / "Beacon"
    plist = contents / "Info.plist"
    with plist.open("rb") as f:
        info = plistlib.load(f)
    info.update(CFBundleName="Codex Beacon", CFBundleShortVersionString="2.4.0",
                CFBundleVersion="240", LSUIElement=True)
    with plist.open("wb") as f:
        plistlib.dump(info, f)
    run("codesign", "--force", "--sign", "-", str(contents.parent))
    run("codesign", "--verify", str(contents.parent))
    (stage / "Applications").symlink_to("/Applications")

with tempfile.TemporaryDirectory(prefix="Beacon packaged QA ") as temp:
    env = {**os.environ, "CODEX_HOME": temp, "BEACON_ANTIGRAVITY_HOME":str(Path(temp)/"gemini")}
    run(exe, "install", env=env)
    config = json.loads((Path(temp) / "hooks.json").read_text(encoding="utf8"))
    cmd = config["hooks"]["Stop"][-1]["hooks"][0]["command"]
    event = {"hook_event_name":"Stop","session_id":"00000000-0000-4000-8000-000000000002"}
    subprocess.run(cmd, check=True, shell=True, env=env, input=json.dumps(event), text=True, timeout=30)
    with closing(sqlite3.connect(Path(temp) / "beacon/sessions.db")) as db:
        assert db.execute("select state from sessions").fetchone() == ("已完成",)
    run(exe, "smoke", env=env, timeout=45)
    run(exe, "install-antigravity", env=env, timeout=30)
    config = json.loads((Path(temp)/"gemini/config/hooks.json").read_text(encoding="utf8"))
    cmd = config["codex-beacon-antigravity"]["PreToolUse"][0]["hooks"][0]["command"]
    event = {"hookEventName":"PreToolUse", "conversationId":"11111111-1111-4111-8111-111111111111",
             "toolCall":{"id":"q1", "name":"ask_question", "args":{"questions":[{"question":"Confirm?"}]}}}
    response = subprocess.run(cmd, check=True, shell=True, env=env, input=json.dumps(event),
                              text=True, capture_output=True, timeout=30)
    assert response.stdout.strip() == "{}", response.stderr
    with closing(sqlite3.connect(Path(temp)/"beacon/antigravity.db")) as db:
        row = json.loads(db.execute("select payload from sessions").fetchone()[0])
        assert row["questions"] == ["Confirm?"] and row["state"] == "等待你回答"
    run(exe, "smoke", env=env, timeout=45)
if WIN:
    compiler = Path(os.environ["ProgramFiles(x86)"]) / "Inno Setup 6" / "ISCC.exe"
    run(str(compiler) if compiler.exists() else "iscc", "packaging/windows.iss")
    asset = OUT / "CodexBeacon-Windows-x64-Setup.exe"
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp) / "Installed Beacon"
        run(asset, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR=" + str(dest))
        assert (dest / "Beacon.exe").is_file()
else:
    arch = {"arm64":"arm64", "x86_64":"x64"}[platform.machine()]
    asset = OUT / f"CodexBeacon-macOS-{arch}.dmg"
    run("hdiutil", "create", "-ov", "-format", "UDZO", "-volname", "Codex Beacon",
        "-srcfolder", str(stage), str(asset))
    run("hdiutil", "verify", str(asset))
print(asset.name, hashlib.sha256(asset.read_bytes()).hexdigest())
