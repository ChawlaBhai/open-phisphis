<div align="center">

<img src="assets/logo.png" width="88" alt="">

# phisphis

**Hold a key, speak, let go. Clean text lands at your cursor, and your voice stays on your Mac.**

[![Build and test](https://github.com/ChawlaBhai/open-phisphis/actions/workflows/ci.yml/badge.svg)](https://github.com/ChawlaBhai/open-phisphis/actions/workflows/ci.yml) [![Licence: Apache-2.0](https://img.shields.io/badge/licence-Apache--2.0-3b82f6)](LICENSE) ![Platform: macOS on Apple Silicon](https://img.shields.io/badge/macOS-Apple%20Silicon-111827?logo=apple)

<img src="docs/media/hero.gif" width="100%" alt="The Control key is held down and a small pill shows the voice level. The spoken sentence is: So, ah, the train gets in at 6. So, um, let's meet at the, at the North Gate. After the key is released the filler words are crossed out, and this text appears in a message: So, the train gets in at 6:00. Let's meet at the North Gate.">

<sub>The app's own pill and the real output of its models, on a sentence spoken by a computer voice. The timing of the steps is changed so you can read them.</sub>

</div>

Many dictation tools send your voice to a server and ask for a monthly fee. phisphis does the job with open models on the machine in front of you. It is a small menu bar app, mostly one Python file, so you can read it in an evening and change it to suit the way you talk.

## What it does

### It shows what it is doing

A pill floats above the Dock while you dictate, with your voice level in it, and tells you which step is running.

![Four states of the pill. Dictating: you hold the key and the bars follow your voice. Transcribing: you let go and Whisper writes it down. Polishing: the small model tidies it. Inserted: the text is pasted at your cursor.](docs/media/pill-states.png)

### It can keep Hinglish as Hinglish

The cleanup step is told to fix the sentence and leave the language alone. In the Accurate mode, this is what came out:

![What Whisper heard: Kal ka plan, uh, pak ka hai, hum station ke bahar milte hain, and, um, please bring the tickets. What phisphis pasted: Kal ka plan pakka hai, hum station ke bahar milte hain. Please bring the tickets.](docs/media/hinglish.png)

<sub>Real output of the Accurate mode, spoken by a computer voice. Use this mode for Hinglish: the small model in the Fast mode can turn it into English.</sub>

### It remembers, and it forgets when you say so

The last 30 dictations are in the history, with the raw transcript next to the clean one. Play them, copy them, clean them again, or clear them all.

![The history window with two dictations. Each shows the raw transcript, the cleaned text, and buttons to play, reclean, copy and paste.](docs/media/history.png)

### You choose the key and the models

| Settings | Models |
| --- | --- |
| ![Settings: dictation key, auto-paste, auto-copy, always transcribe as Hindi, dictation mode, Ollama address and the Accessibility permission](docs/media/settings.png) | ![The models page: Qwen 2.5 1.5B for the Fast mode and Llama 3.1 8B for the Accurate mode, both installed](docs/media/models.png) |
| Hold Control, Command or Option+Space. | Download the cleanup models from inside the app. |

### Your words stay on your Mac

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/how-it-travels-dark.png">
  <img src="docs/media/how-it-travels-light.png" alt="A dictation goes through four steps, all inside your Mac: speak, Whisper turns it into text, a small model in Ollama cleans it, and it is pasted. Models come in from Hugging Face and Ollama. Your words do not go out.">
</picture>

The internet is used to download the models, and the speech library may check Hugging Face for its model again when it loads. If you point the Ollama address at another computer, your text goes to that computer. There is no account and no analytics.

## Run it

You need an Apple Silicon Mac and Python 3.11 (`brew install python@3.11`).

```bash
git clone https://github.com/ChawlaBhai/open-phisphis.git
cd open-phisphis
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./run.sh
```

A window opens and takes you through the setup. For the cleanup step, install [Ollama](https://ollama.com) and press Download there, or run `ollama pull qwen2.5:1.5b` (about 1 GB). Without Ollama you get the raw transcript.

macOS asks for two permissions: **Microphone**, to hear you, and **Accessibility**, to notice the key and to paste. When you start phisphis from a terminal, macOS gives them to the terminal app. If the key does nothing after you allowed it, quit phisphis from the menu bar and start it again.

The first start downloads the Whisper base model (about 150 MB). The Accurate mode uses a larger one (about 1.6 GB) and `llama3.1:latest` (4.7 GB).

<details>
<summary><b>Run the tests, or build an app you can double-click</b></summary>

```bash
.venv/bin/python -m unittest discover -s tests
```

```bash
.venv/bin/python -m pip install pyinstaller==6.20.0
.venv/bin/python -m PyInstaller phisphis.spec --clean -y
```

The app is in `dist/phisphis.app`. It is not signed with an Apple developer certificate. It runs on the Mac that built it. On another Mac, macOS will warn about it.

</details>

The app's website is [phisphis.pages.dev](https://phisphis.pages.dev).

## How it is built

| File | What is in it |
| --- | --- |
| `phisphis.py` | The app: menu bar, hotkeys, recording, Whisper, cleanup, paste, history |
| `dashboard.html` | The window: history, settings, models, setup. It talks to Python through `sendPythonMessage()` and `handle_js_event()` |
| `notch.html` | The floating pill |
| `tests/` | Everything between the microphone and the paste, with stand-ins for the models |
| `benchmarks/` | `cleanup_prompt.py` tries the prompt on sample transcripts. `whisper_speed.py` times Whisper on a WAV file of yours |
| `tools/media/` | Makes the pictures on this page again |
| `phisphis.spec` | Recipe for the double-click app |

One dictation goes through `start_recording()`, `stop_recording()`, `process_audio()`, `clean_text()` and `handle_output()`, in that order. [AGENTS.md](AGENTS.md) has the short version with every command and rule.

## Make it yours

1. **What the cleanup does.** Edit `SYSTEM_PROMPT` in `phisphis.py`. Turn it into an email writer, a commit message writer, or a cleaner for your own language. Then run `benchmarks/cleanup_prompt.py` to see what each model makes of it.
2. **The models.** Change `WHISPER_FAST`, `WHISPER_ACCURATE`, `CLEANUP_FAST` and `CLEANUP_ACCURATE` at the top of `phisphis.py`. The names shown to people are in `dashboard.html` and in the menu in `PhisPhisApp.__init__()`.
3. **The hotkey.** `on_flags_changed()` handles Control and Command, `on_key_press()` handles Option+Space.
4. **The look.** The colours are CSS variables at the top of `dashboard.html` and `notch.html`.
5. **Cleanup on the Apple GPU.** Install `requirements-mlx.txt`, put a model in MLX format in `~/Library/Application Support/phisphis/mlx-model`, and a third mode appears in the settings. We have not tested this mode in this release.

Give your version its own name, logo and bundle identifier (in `phisphis.spec`).

Want to help with this one? Start with [CONTRIBUTING.md](CONTRIBUTING.md) and the [good first tasks](docs/GOOD-FIRST-ISSUES.md).

## What it does not do

- It runs on macOS only.
- The text appears after you let go of the key, not while you speak.
- The cleanup makes mistakes. It sometimes rewords a sentence, or turns Hinglish into English, although it is told not to. With `qwen2.5:1.5b`, two of the four samples in `benchmarks/cleanup_prompt.py` passed when we ran it. The raw transcript is always in the history.
- Whisper's base model is weaker in Hindi than in English. The Accurate mode is slower and uses the larger model.
- History and recordings are not encrypted. Tick "Don't keep audio" if you don't want recordings kept.
- There is no installer and no automatic update.

## Licence

[Apache-2.0](LICENSE). The name and the logo are not part of it, see [NOTICE](NOTICE). Fonts, icons and models by others are listed in [THIRD_PARTY.md](THIRD_PARTY.md). Changes are in [CHANGELOG.md](CHANGELOG.md).
