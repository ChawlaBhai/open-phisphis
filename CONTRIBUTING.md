# Contributing

Be kind: the [code of conduct](CODE_OF_CONDUCT.md) applies here. New here? Pick something from the [good first tasks](docs/GOOD-FIRST-ISSUES.md).

Bug reports and small, focused pull requests are welcome. For a bigger change, open an issue first so we can agree on the idea before you spend time on it.

1. Set the project up as described in [README.md](README.md).
2. Make your change. Keep one topic per pull request.
3. Run the tests: `.venv/bin/python -m unittest discover -s tests`
4. If you changed hotkeys, recording, the floating pill or pasting, try it by hand too. The tests do not use the microphone or the keyboard.

Two rules the project keeps:

- Audio and text stay on the user's Mac. No analytics, and no dictated text in `debug.log`.
- Don't add fonts, icons, sounds or recordings unless their licence allows it. List them in [THIRD_PARTY.md](THIRD_PARTY.md).

By contributing you agree that your work is licensed under Apache-2.0.
