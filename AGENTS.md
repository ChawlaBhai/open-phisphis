# Notes for agents and people in a hurry

phisphis is a macOS menu bar app in Python. Hold a key, speak, let go: Whisper writes down what was said, a small model in Ollama cleans it, and the text is pasted at the cursor. Everything runs on the user's Mac.

## Commands

Run them from the root of the repository, on an Apple Silicon Mac.

```bash
python3.11 -m venv .venv                                  # once
.venv/bin/python -m pip install -r requirements.txt       # once
.venv/bin/python -m unittest discover -s tests            # all tests, under a minute
.venv/bin/python -m py_compile phisphis.py                # quick syntax check
bash -n run.sh                                            # quick syntax check
```

`./run.sh` starts the real app. It asks for Microphone and Accessibility and listens for the hotkey, so start it only when a person is at the Mac and wants it. The tests need neither permission, and no model or Ollama.

Build the app: `.venv/bin/python -m pip install pyinstaller==6.20.0`, then `.venv/bin/python -m PyInstaller phisphis.spec --clean -y`. The result is `dist/phisphis.app`.

## Where things are

- `phisphis.py`: the whole app. A dictation goes through `start_recording()`, `stop_recording()`, `process_audio()`, `clean_text()`, `handle_output()`. Model names and the prompt are constants near the top.
- `dashboard.html`: the window. It calls Python with `sendPythonMessage(action, args)`, answered in `handle_js_event()`. Python calls its functions through `webview_eval()`.
- `notch.html`: the floating pill.
- `tests/test_phisphis.py`: tests with stand-ins for Whisper, Ollama, clipboard and keyboard.
- `tools/media/`: makes the pictures in `docs/media/`. See its README.

## Rules

- Audio and text never leave the Mac. No analytics, no remote service, no fonts or scripts from the web.
- Never write dictated text to `debug.log`. A test checks this.
- Windows and web views are touched on the main thread only. Other threads put work in `ui_queue`.
- Values that go into `webview_eval()` are encoded with `json.dumps()`. Text shown in the window goes through `escapeHtml()`.
- Set `PHISPHIS_HOME` to a temporary folder when you run code by hand. Otherwise you write to the user's real history in `~/Library/Application Support/phisphis/`.
- Keep `av` pinned. Newer versions break faster-whisper 1.2.1, and then nothing is transcribed.
- New features come with a test. New fonts, icons or sounds go into `THIRD_PARTY.md` with their licence.

## Leave alone

`LICENSE`, `NOTICE`, the licence texts in `assets/fonts/`, and the pictures in `docs/media/` unless you made them again with the scripts.
