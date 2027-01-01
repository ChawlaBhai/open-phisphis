# The pictures in docs/media

They come from the real app, run on speech made by macOS's own `say` voices. No microphone is used.

1. `record.py` sends three invented sentences through Whisper and Ollama, and takes pictures of the app's own window.
2. `render.py` puts the result on a stage (`stage.html`). The pill is the app's own `notch.html`, moved by the loudness of the recorded speech.

```bash
ollama pull qwen2.5:1.5b && ollama pull llama3.1:latest
.venv/bin/python tools/media/record.py build/media
.venv/bin/python -m pip install playwright
.venv/bin/python tools/media/render.py build/media
```

You also need Google Chrome, `ffmpeg` and `pngquant`. The app's window opens for a few seconds while `record.py` runs.

What is staged: the steps in `hero.gif` are shown longer or shorter than they took, so you can read them. The message window and the key are drawings. The words shown are what the models returned.
