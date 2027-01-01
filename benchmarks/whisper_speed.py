"""Time Whisper on a WAV file of your own, with each model the app uses.

    .venv/bin/python benchmarks/whisper_speed.py my-voice.wav [language]

No recording is included. To make one without a microphone:
    say -o test.wav --data-format=LEI16@16000 "Um, so, let's meet at five tomorrow."
"""
import sys
import time
from pathlib import Path

from faster_whisper import WhisperModel

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from phisphis import WHISPER_ACCURATE, WHISPER_FAST  # noqa: E402


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    audio = sys.argv[1]
    language = sys.argv[2] if len(sys.argv) > 2 else None
    for name in (WHISPER_FAST, WHISPER_ACCURATE):
        start = time.perf_counter()
        model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=4)
        loaded = time.perf_counter()
        segments, info = model.transcribe(audio, beam_size=5, language=language)
        text = " ".join(s.text.strip() for s in segments)
        done = time.perf_counter()
        print(f"{name}: load {loaded - start:.2f}s, transcribe {done - loaded:.2f}s, language {info.language}")
        print(f"  {text}")


if __name__ == "__main__":
    main()
