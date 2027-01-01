"""Step 1 of the README pictures: run the real app on computer-made speech.

    .venv/bin/python tools/media/record.py build/media

macOS's own `say` voices speak the lines, so no microphone is used. The lines go through the
app's normal path: Whisper, Ollama, history. The result is run.json (what was heard, what came
out, how loud each moment was) and pictures of the app's own window. Hotkeys, the clipboard and
pasting are switched off, and history goes to a temporary folder.

Needs Ollama running with qwen2.5:1.5b and llama3.1:latest.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

OUT = Path(sys.argv[1]).resolve()
OUT.mkdir(parents=True, exist_ok=True)
HOME = tempfile.TemporaryDirectory()
os.environ["PHISPHIS_HOME"] = HOME.name
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
from AppKit import NSBitmapImageRep  # noqa: E402
from PyObjCTools import AppHelper  # noqa: E402
from WebKit import WKSnapshotConfiguration  # noqa: E402

import phisphis  # noqa: E402

FPS = 20
RATE = 16000
# name, voice, mode, time shown in the history, line. Oldest first.
LINES = [
    ("call", "Samantha", "fast", "09:12 AM",
     "Um, the demo went really well. They want, uh, they want a second call on Monday."),
    ("hinglish", "Rishi", "accurate-llama", "10:05 AM",
     "Kal ka plan, uh, pakka hai. Hum station ke bahar milte hain, and, um, please bring the tickets."),
    ("hero", "Samantha", "fast", "10:42 AM",
     "So, uh, the train gets in at six, so, um, let's meet at the, at the north gate."),
]
SNAPSHOTS = ["history", "settings", "models"]


def loudness(audio):
    """The same number the app gives its pill, once per picture of the film.

    `say` is about four times louder than a person at a laptop microphone, hence the / 4.
    """
    step = RATE // FPS
    blocks = [audio[i:i + step] for i in range(0, len(audio), step)]
    return [int(min(float(np.sqrt(np.mean(b ** 2))) / 4 * 1000, 100)) for b in blocks]


def on_main(function):
    done = threading.Event()
    AppHelper.callAfter(lambda: function(done))
    if not done.wait(20):
        raise TimeoutError("the window did not answer")


def run_js(app, code):
    on_main(lambda done: app.webview.evaluateJavaScript_completionHandler_(
        code, lambda result, error: done.set()))


def snapshot(app, name):
    def take(done):
        def save(image, error):
            png = NSBitmapImageRep.imageRepWithData_(image.TIFFRepresentation())
            png.representationUsingType_properties_(4, {}).writeToFile_atomically_(str(OUT / f"{name}.png"), True)
            done.set()
        config = WKSnapshotConfiguration.alloc().init()
        config.setSnapshotWidth_(app.webview.bounds().size.width * 2)
        app.webview.takeSnapshotWithConfiguration_completionHandler_(config, save)
    on_main(take)


def record(app):
    results = {}
    for name, voice, mode, shown_time, line in LINES:
        wav = OUT / f"{name}.wav"
        subprocess.run(["say", "-v", voice, "-o", str(wav), f"--data-format=LEI16@{RATE}", line], check=True)
        audio, _ = sf.read(wav, dtype="float32")
        app.config["mode"] = mode
        app.process_audio(audio.reshape(-1, 1))
        history = app.get_history()
        history[0]["time"] = shown_time
        app.save_history(history)
        results[name] = {
            "raw": " ".join(history[0]["raw"].split()), "clean": history[0]["clean"], "mode": mode,
            "seconds": len(audio) / RATE, "volume": loudness(audio),
        }
        print(f"{name}\n  raw    {results[name]['raw']}\n  clean  {results[name]['clean']}")
        time.sleep(1.1)  # recordings are named by the second
    (OUT / "run.json").write_text(json.dumps(results, indent=1))

    app.config["mode"] = "fast"
    AppHelper.callAfter(app.open_dashboard)
    time.sleep(3)
    # A window behind others pauses its animations, so they are switched off for the pictures
    run_js(app, "document.head.insertAdjacentHTML('beforeend',"
                "'<style>*{animation:none!important;transition:none!important}::-webkit-scrollbar{display:none}</style>')")
    for name in SNAPSHOTS:
        run_js(app, f"switchPane('{name}')")
        time.sleep(1.5)
        snapshot(app, name)


def main():
    (Path(HOME.name) / "config.json").write_text(json.dumps({"is_onboarded": True, "accessibility_prompted": True}))
    App = phisphis.PhisPhisApp
    with mock.patch.multiple(App, setup_hotkey_monitors=lambda self: None, start_recording=lambda self: None,
                             preload_whisper=lambda self: None, show_notification=lambda self, *a: None), \
         mock.patch.object(phisphis, "check_accessibility", lambda prompt=False: True), \
         mock.patch.object(phisphis, "NSPasteboard"), \
         mock.patch.object(phisphis.keyboard, "Controller"), \
         mock.patch.object(phisphis.keyboard, "Listener"):
        app = App()

        def work():
            code = 1
            try:
                record(app)
                code = 0
            finally:
                HOME.cleanup()
                sys.stdout.flush()
                os._exit(code)

        threading.Thread(target=work, daemon=True).start()
        app.run()

if __name__ == "__main__":
    main()
