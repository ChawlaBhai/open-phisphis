"""Try the app's cleanup prompt on a few transcripts, with every model Ollama has.

    .venv/bin/python benchmarks/cleanup_prompt.py [model ...]

A case passes when the fillers are gone and the words that must stay are still there.
Read the output too: no simple check can judge tone or meaning.
"""
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from phisphis import OLLAMA_HOST, SYSTEM_PROMPT  # noqa: E402

FILLERS = re.compile(r"\b(um|uh|tsk|you know)\b", re.IGNORECASE)

# (raw transcript, words that must survive)
CASES = [
    ("Um, hello? Can you, uh, hear me? I am trying to, like, explain the architecture of phisphis. Um, it uses faster-whisper.",
     ["hear me", "phisphis", "faster-whisper"]),
    ("Mera code, tsk, design layout crash ho raha hai... like, layout is not responsive.",
     ["Mera code", "ho raha hai", "not responsive"]),
    ("Yeah so, basically, the, uh, main loop should, like, poll for the key, no wait, it should bind a global hotkey, you know?",
     ["global hotkey"]),
    ("We need to, um, optimize the, uh, latency because, you know, speed is very important for us.",
     ["optimize", "latency", "speed"]),
]


def clean(model, text):
    payload = {
        "model": model,
        "prompt": f"{SYSTEM_PROMPT}\nInput: {text}\nOutput:",
        "stream": False,
        "options": {"temperature": 0.0, "num_predict": 200},
    }
    start = time.perf_counter()
    resp = requests.post(f"{OLLAMA_HOST}/api/generate", json=payload, timeout=120)
    resp.raise_for_status()
    return resp.json()["response"].strip().strip('"'), time.perf_counter() - start


def main():
    models = sys.argv[1:]
    if not models:
        tags = requests.get(f"{OLLAMA_HOST}/api/tags", timeout=5).json()
        models = [m["name"] for m in tags.get("models", [])]
    for model in models:
        print(f"\n== {model}")
        passed = 0
        for raw, must_keep in CASES:
            cleaned, seconds = clean(model, raw)
            kept = all(word.lower() in cleaned.lower() for word in must_keep)
            ok = kept and not FILLERS.search(cleaned)
            passed += ok
            print(f"{'pass' if ok else 'FAIL'}  {seconds:5.2f}s  {cleaned}")
        print(f"{passed}/{len(CASES)} passed")


if __name__ == "__main__":
    main()
