import importlib.util
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

# Replace the HTTP module before loading the application. Any unexpected HTTP
# request fails without opening a socket, even if requests is not installed.
spec = importlib.util.spec_from_file_location(
    "notifier_under_test", Path(__file__).resolve().parents[1] / "main.py"
)
app = importlib.util.module_from_spec(spec)

def block_http(*args, **kwargs):
    raise AssertionError("No external HTTP is allowed in this test")

with patch.dict(sys.modules, {"requests": SimpleNamespace(get=block_http, post=block_http)}):
    spec.loader.exec_module(app)


def video(ident, status):
    return {"id": ident, "live_status": status, "title": ident,
            "url": "https://www.youtube.com/watch?v=" + ident}


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "state.json"
        self.file.write_text('{"initialized": true, "notified_ids": ["old"]}', encoding="utf-8")
        self.enterContext(patch.object(app, "STATE_FILE", self.file))
        self.enterContext(patch.object(app, "CONFIG_FILE",
                         Path(__file__).resolve().parents[1] / "config.json"))
        self.enterContext(patch.dict(os.environ, {
            "GITHUB_EVENT_NAME": "schedule", "NTFY_TOPIC": "fake",
            "YOUTUBE_CHANNEL_ID": "fake", "YOUTUBE_API_KEY": "fake",
            "TEST_NOTIFICATION": "false",
        }, clear=True))
        self.poll = self.enterContext(patch.object(app, "fetch_recent_videos", return_value=[]))
        self.send = self.enterContext(patch.object(app, "send_iphone_notification", autospec=True))

    def check_at(self, minute):
        with patch.object(app, "datetime", create=True) as clock:
            clock.now.return_value = datetime(2026, 12, 8, 0, minute, tzinfo=timezone.utc)
            self.assertEqual(app.main(), 0)

    def ids(self):
        return json.loads(self.file.read_text(encoding="utf-8"))["notified_ids"]

    def test_scheduled_jobs_check_once_even_when_delayed(self):
        for minute in (0, 4, 23, 24, 25, 40, 59):
            with self.subTest(minute=minute):
                self.poll.reset_mock()
                self.check_at(minute)
                self.poll.assert_called_once_with("fake", "fake")
        self.send.assert_not_called()
        self.assertEqual(self.ids(), ["old"])

    def test_upcoming_then_live_sends_once(self):
        self.poll.return_value = [video("stream", "upcoming")]
        self.check_at(23)
        self.send.assert_not_called()
        self.assertEqual(self.ids(), ["old"])
        self.poll.return_value = [video("stream", "live")]
        self.check_at(40)
        self.send.assert_called_once()
        self.assertEqual(self.send.call_args.args[0], "YouTubeライブ開始")
        self.assertEqual(self.ids(), ["old", "stream"])
        self.check_at(59)
        self.send.assert_called_once()

    def test_new_upload_and_existing_id(self):
        self.poll.return_value = [video("new", "none"), video("old", "none")]
        self.check_at(24)
        self.send.assert_called_once()
        self.assertEqual(self.send.call_args.args[0], "YouTube新着動画")
        self.assertEqual(self.ids(), ["new", "old"])

    def test_manual_normal_run_still_polls(self):
        with patch.dict(os.environ, {"GITHUB_EVENT_NAME": "workflow_dispatch"}):
            self.check_at(25)
        self.poll.assert_called_once()
        self.send.assert_not_called()

    def test_manual_test_mode_neither_polls_nor_touches_state(self):
        before = self.file.read_bytes()
        with patch.dict(os.environ, {"GITHUB_EVENT_NAME": "workflow_dispatch",
                                     "TEST_NOTIFICATION": "true"}):
            with patch.object(app, "load_state", side_effect=AssertionError("state read")), \
                 patch.object(app, "save_state", side_effect=AssertionError("state write")):
                self.check_at(25)
        self.poll.assert_not_called()
        self.send.assert_called_once()
        self.assertEqual(self.send.call_args.args[0], "YouTube通知テスト")
        self.assertEqual(self.file.read_bytes(), before)
