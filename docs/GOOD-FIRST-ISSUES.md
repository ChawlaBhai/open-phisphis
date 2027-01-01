# Good first tasks

Small, real and self-contained. Open an issue to say you are on one.

### 1. The "no transcripts yet" text should name the chosen key

The empty history always says "Hold Control", also when the hotkey is Command or Option+Space.
**Where:** `renderHistoryList()` and `applySettingsToUI()` in `dashboard.html`.
**Done when:** the text follows the setting.

### 2. Two dictations in the same second share one recording

`process_audio()` in `phisphis.py` names files `rec_<seconds>.wav`, so a second one in the same second overwrites the first.
**Done when:** names are unique, still start with `rec_` and end with `.wav` (`delete_recordings()` looks for that), and a test shows it.

### 3. A new dictation can lose its pill

After pasting, `OverlayNotch.show_state()` in `phisphis.py` hides the pill 1.5 seconds later, even if the next dictation has started by then. `setNotchState()` in `notch.html` has the same kind of timer.
**Done when:** a new state cancels the old timers.

### 4. Show the real model names

The models are constants at the top of `phisphis.py`, but "Qwen 1.5B" and "Llama 8B" are written by hand in the menu and in `dashboard.html`. Change the model and the names are wrong.
**Where:** `PhisPhisApp.__init__()`, `send_app_info()`, and `setAppInfo()` in `dashboard.html`.
**Done when:** changing the constant changes every name.

### 5. Restart the right hotkey listener after permission is given

When Accessibility is switched on while the app runs, `process_ui_queue()` starts the pynput listener, also for Control and Command, which normally use another one.
**Done when:** it calls `setup_hotkey_monitors()` instead, and you have tried all three keys by hand.
