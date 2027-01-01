"""Tests for everything between the microphone and the paste.

No window, microphone, model or key press is used: Whisper, the clipboard and the
menu bar are stand-ins, and Ollama is a small web server started by the test.
"""
import json
import os
import queue
import sys
import tempfile
import threading
import types
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

HOME = tempfile.TemporaryDirectory()
os.environ["PHISPHIS_HOME"] = HOME.name
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402

import phisphis  # noqa: E402

SPOKEN = "um so let's meet at five"
CLEANED = "So let's meet at five."


class FakeOllama(BaseHTTPRequestHandler):
    models = [phisphis.CLEANUP_FAST]
    requests = []

    def reply(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.reply({"models": [{"name": name} for name in self.models]})

    def do_POST(self):
        size = int(self.headers["Content-Length"])
        FakeOllama.requests.append(json.loads(self.rfile.read(size)))
        self.reply({"response": f'"{CLEANED}"'})

    def log_message(self, *args):
        pass


class FakeWhisper:
    def __init__(self, text=SPOKEN):
        self.text = text
        self.language = None

    def transcribe(self, path, beam_size, language):
        self.language = language
        return [types.SimpleNamespace(text=self.text)] if self.text else [], None


def make_app(**config):
    """An app object without the menu bar, hotkeys and window that __init__ sets up."""
    app = object.__new__(phisphis.PhisPhisApp)
    app.file_lock = threading.Lock()
    app.whisper_lock = threading.Lock()
    app.ui_queue = queue.Queue()
    app.webview = None
    app.sample_rate = 16000
    app.mlx_loaded = False
    app.status_item = types.SimpleNamespace(title="")
    app.notch = mock.Mock()
    app.keyboard_controller = mock.Mock()
    app.set_menu_icon = mock.Mock()
    app.rebuild_history_menu = mock.Mock()
    app.show_notification = mock.Mock()
    app.load_config()
    app.config.update(config)
    app.whisper_model = FakeWhisper()
    app.whisper_model_size = phisphis.WHISPER_FAST
    return app


def recordings():
    return sorted(os.listdir(phisphis.RECORDINGS_DIR))


class AppTest(unittest.TestCase):
    def setUp(self):
        for path in Path(HOME.name).rglob("*"):
            if path.is_file():
                path.unlink()
        FakeOllama.requests.clear()
        patches = [
            mock.patch.object(phisphis, "NSPasteboard"),
            mock.patch.object(phisphis.time, "sleep"),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.server = HTTPServer(("127.0.0.1", 0), FakeOllama)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.sound = np.zeros((1600, 1), dtype="float32")

    def test_dashboard_receives_current_cleanup_model_names(self):
        app = make_app()
        app.webview_eval = mock.Mock()
        with mock.patch.object(phisphis, "CLEANUP_FAST", "fast:changed"), mock.patch.object(
            phisphis, "CLEANUP_ACCURATE", "accurate:changed"
        ):
            app.send_app_info()

        script = app.webview_eval.call_args.args[0]
        info = json.loads(script[len("setAppInfo("):-1])
        self.assertEqual(info["fast_model"], "fast:changed")
        self.assertEqual(info["accurate_model"], "accurate:changed")

    def test_speech_becomes_clean_text_and_is_pasted(self):
        app = make_app(ollama_url=self.url)
        app.process_audio(self.sound)
        entry = app.get_history()[0]
        self.assertEqual((entry["raw"], entry["clean"]), (SPOKEN, CLEANED))
        self.assertTrue(os.path.exists(entry["audio_path"]))
        self.assertEqual(FakeOllama.requests[0]["model"], phisphis.CLEANUP_FAST)
        app.keyboard_controller.press.assert_any_call("v")
        self.assertIsNone(app.whisper_model.language)

    def test_the_installed_speech_library_can_read_a_recording(self):
        from faster_whisper import decode_audio

        path = os.path.join(phisphis.RECORDINGS_DIR, "rec_1.wav")
        phisphis.sf.write(path, self.sound, 16000)
        self.assertEqual(len(decode_audio(path)), len(self.sound))

    def test_without_ollama_the_raw_text_is_used(self):
        app = make_app(ollama_url="http://127.0.0.1:9")
        self.assertEqual(app.clean_text(SPOKEN), SPOKEN)

    def test_the_log_never_holds_what_was_said(self):
        app = make_app(ollama_url=self.url)
        app.process_audio(self.sound)
        log = Path(HOME.name, "debug.log").read_text()
        self.assertNotIn(SPOKEN, log)
        self.assertNotIn(CLEANED, log)

    def test_audio_is_deleted_when_it_should_not_be_kept(self):
        app = make_app(ollama_url=self.url, keep_audio=False)
        app.process_audio(self.sound)
        self.assertEqual(recordings(), [])
        self.assertEqual(app.get_history()[0]["audio_path"], "")

    def test_silence_leaves_nothing_behind(self):
        app = make_app(ollama_url=self.url)
        app.whisper_model = FakeWhisper(text="")
        app.process_audio(self.sound)
        self.assertEqual((recordings(), app.get_history()), ([], []))

    def test_history_is_capped_and_old_audio_goes_with_it(self):
        app = make_app(auto_paste=False)
        for number in range(phisphis.HISTORY_LIMIT + 2):
            audio = Path(phisphis.RECORDINGS_DIR, f"rec_{number}.wav")
            audio.touch()
            app.handle_output("raw", f"text {number}", str(audio))
        self.assertEqual(len(app.get_history()), phisphis.HISTORY_LIMIT)
        self.assertEqual(len(recordings()), phisphis.HISTORY_LIMIT)
        self.assertNotIn("rec_0.wav", recordings())

    def test_clear_all_deletes_history_and_recordings(self):
        app = make_app(ollama_url=self.url)
        app.process_audio(self.sound)
        app.handle_js_event({"action": "clear_history"})
        self.assertEqual((recordings(), app.get_history()), ([], []))

    def test_settings_survive_a_restart_and_new_ones_get_defaults(self):
        app = make_app()
        app.config = {"hotkey": "cmd"}
        app.save_config()
        again = make_app()
        self.assertEqual(again.config["hotkey"], "cmd")
        self.assertTrue(again.config["auto_paste"])

    def test_mlx_mode_needs_its_model_folder(self):
        app = make_app(mode="accurate-mlx", mlx_model_path="/does/not/exist")
        app.drop_unavailable_mode()
        self.assertEqual(app.config["mode"], "accurate-llama")

    def test_clipboard_is_put_back_when_auto_copy_is_off(self):
        app = make_app(auto_copy=False)
        board = phisphis.NSPasteboard.generalPasteboard.return_value
        board.stringForType_.return_value = "copied before"
        app.handle_output("", "dictated")
        texts = [call.args[0] for call in board.setString_forType_.call_args_list]
        self.assertEqual(texts, ["dictated", "copied before"])


if __name__ == "__main__":
    unittest.main()
