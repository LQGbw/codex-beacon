"""Native macOS smoke check; run manually or from the macOS workflow."""
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path


@unittest.skipUnless(sys.platform == "darwin", "requires Cocoa")
class MacIntegration(unittest.TestCase):
    def test_installed_hook(self):
        import beacon
        prefs = json.loads((beacon.HOME / "hooks.json").read_text())
        handler = prefs["hooks"]["PermissionRequest"][-1]["hooks"][0]
        self.assertNotIn("commandWindows", handler)
        argv = shlex.split(handler["command"])
        with tempfile.TemporaryDirectory(prefix="Beacon Test ") as tmp:
            run = subprocess.run(argv, input=json.dumps(dict(session_id=str(uuid.uuid4()),
                hook_event_name="PermissionRequest", cwd=tmp, tool_input={})), text=True,
                capture_output=True, timeout=8, env={**os.environ, "CODEX_HOME": tmp})
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout, "")

    def test_cocoa(self):
        import beacon
        import desktop
        with tempfile.TemporaryDirectory() as tmp:
            from unittest.mock import patch
            with patch.object(beacon, "DATA", Path(tmp)):
                with beacon.claim_mac_instance():
                    self.assertTrue(beacon.desktop_running())
                    view = desktop.Desktop()
                    view.show_panel()
                    row = dict(id=str(uuid.uuid4()), project="项目", title="待确认的对话", state="已完成",
                               updated=0, started=0, questions=[], reply="回复", cwd="", unread=True)
                    view.rows = [row]
                    view.receipts[row["id"]] = {"revision":"test-revision", "unread":True}
                    with patch.object(view.read_monitor, "mark_read") as mark:
                        view.populate()
                        view.mark_read(row["id"])
                        mark.assert_called_once_with(row["id"], "test-revision")
                    labels = [view.menu.entrycget(i, "label") for i in range(view.menu.index("end")+1)]
                    self.assertFalse(any("历史" in label for label in labels))
                    view.hide()
                    view.show()
                    self.assertIsNotNone(view.tray.item.button().image())
                    view.root.after(200, view.quit)
                    view.root.mainloop()
                self.assertFalse(beacon.desktop_running())


if __name__ == "__main__":
    unittest.main()
