# phisphis

Hold a key, speak, let go. The cleaned-up text is pasted at your cursor, and all of it happens on your own Mac.

![The phisphis window: each dictation with its raw transcript, the cleaned text and buttons to play, copy and paste](docs/history.png)

Many dictation tools send your voice to a server and ask for a monthly fee. phisphis is a small menu bar app, mostly one Python file, that does the job with open models on the machine in front of you. People who mix languages are meant to feel at home too: the cleanup step is told to leave Hinglish as Hinglish.

The app's website is [phisphis.pages.dev](https://phisphis.pages.dev).

## What it does

- Records while you hold Control, Command or Option+Space, and shows a small pill with your voice level above the Dock.
- Turns speech into text with Whisper, on the CPU.
- Sends the text to a small language model in [Ollama](https://ollama.com) on your Mac, which removes the "um"s and adds punctuation. If Ollama is not running, you get the raw transcript.
- Pastes the result where your cursor is.
- Keeps the last 30 dictations in a window where you can play, copy, clean again or delete them.

Your voice and your text stay on your Mac. The internet is used to download the models, and the speech library may check Hugging Face for its model again when it loads.

## Run it

You need an Apple Silicon Mac and Python 3.11 (`brew install python@3.11`).

```bash
git clone https://github.com/ChawlaBhai/open-phisphis.git
cd open-phisphis
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./run.sh
```

A window opens and takes you through the setup. For the cleanup step, install Ollama and press Download there, or run `ollama pull qwen2.5:1.5b` (about 1 GB).

macOS asks for two permissions: **Microphone**, to hear you, and **Accessibility**, to notice the key and to paste. When you start phisphis from a terminal, macOS gives them to the terminal app. If the key does nothing after you allowed it, quit phisphis from the menu bar and start it again.

The first start downloads the Whisper base model (about 150 MB). The Accurate mode uses a larger one (about 1.6 GB) and `llama3.1:latest` (4.7 GB).

Run the tests:

```bash
.venv/bin/python -m unittest discover -s tests
```

Build an app you can double-click, in `dist/phisphis.app`:

```bash
.venv/bin/python -m pip install pyinstaller==6.20.0
.venv/bin/python -m PyInstaller phisphis.spec --clean -y
```

The app is not signed with an Apple developer certificate. It runs on the Mac that built it. On another Mac, macOS will warn about it.

## How the code is laid out

| File | What is in it |
| --- | --- |
| `phisphis.py` | The app: menu bar, hotkeys, recording, Whisper, cleanup, paste, history |
| `dashboard.html` | The window: history, settings, models, setup. It talks to Python through `sendPythonMessage()` and `handle_js_event()` |
| `notch.html` | The floating pill |
| `tests/` | Everything between the microphone and the paste, with stand-ins for the models |
| `benchmarks/` | `cleanup_prompt.py` tries the prompt on sample transcripts. `whisper_speed.py` times Whisper on a WAV file of yours |
| `phisphis.spec` | Recipe for the double-click app |

One dictation goes through `start_recording()`, `stop_recording()`, `process_audio()`, `clean_text()` and `handle_output()`, in that order.

## Make it yours

1. **What the cleanup does.** Edit `SYSTEM_PROMPT` in `phisphis.py`. Turn it into an email writer, a commit message writer, or a cleaner for your own language. Then run `benchmarks/cleanup_prompt.py` to see what each model makes of it.
2. **The models.** Change `WHISPER_FAST`, `WHISPER_ACCURATE`, `CLEANUP_FAST` and `CLEANUP_ACCURATE` at the top of `phisphis.py`. The names shown to people are in `dashboard.html` and in the menu in `PhisPhisApp.__init__()`.
3. **The hotkey.** `on_flags_changed()` handles Control and Command, `on_key_press()` handles Option+Space.
4. **The look.** The colours are CSS variables at the top of `dashboard.html` and `notch.html`.
5. **Cleanup on the Apple GPU.** Install `requirements-mlx.txt`, put a model in MLX format in `~/Library/Application Support/phisphis/mlx-model`, and a third mode appears in the settings.

Give your version its own name, logo and bundle identifier (in `phisphis.spec`).

## What it does not do

- It runs on macOS only.
- The text appears after you let go of the key, not while you speak.
- The small cleanup model makes mistakes. It sometimes rewords a sentence, or turns Hinglish into English, although it is told not to. With `qwen2.5:1.5b`, two of the four samples in `benchmarks/cleanup_prompt.py` passed when we ran it. A larger model is worth trying. The raw transcript is always in the history.
- Whisper's base model is weaker in Hindi than in English. The Accurate mode is slower and uses the larger model.
- History and recordings are not encrypted. Tick "Don't keep audio" if you don't want recordings kept.
- There is no installer and no automatic update.

## Licence

[Apache-2.0](LICENSE). The name and the logo are not part of it, see [NOTICE](NOTICE). Fonts, icons and models by others are listed in [THIRD_PARTY.md](THIRD_PARTY.md).
