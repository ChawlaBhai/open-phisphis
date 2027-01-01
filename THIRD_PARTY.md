# Other people's work

## Files in this repository

| What | Where | Origin | Licence |
| --- | --- | --- | --- |
| Plus Jakarta Sans, Latin subset | `assets/fonts/plus-jakarta-sans-latin.woff2` | [tokotype/PlusJakartaSans](https://github.com/tokotype/PlusJakartaSans), subset as served by Google Fonts | SIL OFL 1.1, text in `assets/fonts/OFL-PlusJakartaSans.txt` |
| JetBrains Mono, Latin subset | `assets/fonts/jetbrains-mono-latin.woff2` | [JetBrains/JetBrainsMono](https://github.com/JetBrains/JetBrainsMono), subset as served by Google Fonts | SIL OFL 1.1, text in `assets/fonts/OFL-JetBrainsMono.txt` |
| Clock, cog and shield icons | inline in `dashboard.html` | [Heroicons](https://github.com/tailwindlabs/heroicons) | MIT, below |
| Arrow, play and stop icons | inline in `dashboard.html` | [Feather](https://github.com/feathericons/feather) | MIT, below |

The logo, the menu bar icon and the other icons were drawn for this project.

## Used at run time, not included

The menu bar symbols (SF Symbols) and the click sound come from macOS itself.

Python packages, installed by pip:

| Package | Licence |
| --- | --- |
| faster-whisper, CTranslate2, sounddevice, PyObjC | MIT |
| mlx-lm (optional) | MIT |
| numpy, soundfile, rumps | BSD |
| requests | Apache-2.0 |
| pynput | LGPL-3.0 |
| PyInstaller (only to build the app) | GPL-2.0 with an exception that lets you licence the built app as you like |

If you hand out a built `.app`, it contains these packages and their own dependencies, so their terms apply to your copy. Look at pynput (LGPL), and at the libsndfile and FFmpeg libraries that come with soundfile and PyAV.

Models, downloaded on your Mac:

| Model | Licence |
| --- | --- |
| Whisper base and large-v3-turbo, converted for faster-whisper | MIT |
| Qwen2.5 1.5B | Apache-2.0 |
| Llama 3.1 8B | Llama 3.1 Community License. Read it before you ship a product with it. |

## Licence texts

### Heroicons

MIT License

Copyright (c) Tailwind Labs, Inc.

### Feather

The MIT License (MIT)

Copyright (c) 2013-2023 Cole Bemis

### The MIT terms, for both

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
