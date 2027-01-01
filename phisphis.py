"""phisphis: hold a key, speak, and the cleaned-up text is pasted at your cursor.

Audio -> Whisper (faster-whisper, on the CPU) -> a small language model (Ollama) -> paste.
"""
import base64
import multiprocessing
import sys
multiprocessing.freeze_support()

import os
import time
import queue
import threading
import tempfile
import subprocess
import json
import requests
import numpy as np
import sounddevice as sd
import soundfile as sf
import rumps
from pynput import keyboard

# PyObjC imports for Cocoa UI controls
import objc
import AppKit
import ApplicationServices
from AppKit import (
    NSPasteboard, NSStringPboardType, NSWindow, NSWindowStyleMaskTitled,
    NSWindowStyleMaskClosable, NSWindowStyleMaskResizable, NSWindowStyleMaskMiniaturizable,
    NSBackingStoreBuffered, NSScreen, NSMakeRect, NSApplication
)
from WebKit import WKWebView, WKWebViewConfiguration, WKUserContentController
from Foundation import NSURL, NSObject, NSDictionary

def check_accessibility(prompt=False):
    try:
        from ApplicationServices import AXIsProcessTrustedWithOptions, kAXTrustedCheckOptionPrompt
        if prompt:
            options = NSDictionary.dictionaryWithObject_forKey_(True, kAXTrustedCheckOptionPrompt)
            trusted = AXIsProcessTrustedWithOptions(options)
        else:
            from ApplicationServices import AXIsProcessTrusted
            trusted = AXIsProcessTrusted()
        return trusted
    except Exception as e:
        log_debug(f"Accessibility check failed: {e}")
        return False

__version__ = "1.0.0"

# Settings, history and recordings live here. PHISPHIS_HOME moves the folder (the tests use it).
APP_SUPPORT_DIR = os.path.expanduser(
    os.environ.get("PHISPHIS_HOME") or "~/Library/Application Support/phisphis"
)
RECORDINGS_DIR = os.path.join(APP_SUPPORT_DIR, "recordings")
HISTORY_LIMIT = 30
os.makedirs(APP_SUPPORT_DIR, exist_ok=True)
os.makedirs(RECORDINGS_DIR, exist_ok=True)

def log_debug(message):
    try:
        with open(os.path.join(APP_SUPPORT_DIR, "debug.log"), "a") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}\n")
    except OSError:
        pass

def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(os.path.dirname(__file__))
    return os.path.join(base_path, relative_path)

CONFIG_PATH = os.path.join(APP_SUPPORT_DIR, "config.json")
HISTORY_PATH = os.path.join(APP_SUPPORT_DIR, "history.json")

# Optional: put (or link) a model folder in MLX format here and a third cleanup mode appears.
MLX_MODEL_PATH = os.path.join(APP_SUPPORT_DIR, "mlx-model")
OLLAMA_HOST = "http://localhost:11434"

# The models behind each mode: change them here.
WHISPER_FAST = "base"
WHISPER_ACCURATE = "large-v3-turbo"
CLEANUP_FAST = "qwen2.5:1.5b"
CLEANUP_ACCURATE = "llama3.1:latest"

def mlx_model_dir(config):
    """Folder of the optional MLX cleanup model: the one set in the dashboard, else the built-in default."""
    return os.path.expanduser(config.get("mlx_model_path") or MLX_MODEL_PATH)

def mlx_mode_available(config):
    """The MLX mode is only offered when its model folder is really on this Mac."""
    return os.path.isdir(mlx_model_dir(config))

SYSTEM_PROMPT = """You are a professional transcription post-processor.
Your job is to polish, punctuate, and format the raw transcript into clean, professional, and well-written text.

CRITICAL INSTRUCTIONS:
1. Keep the language exactly as spoken. Do NOT translate Hindi, Hinglish, or regional terms to English. Keep English as English, Hindi as Hindi (in Devanagari script or Latin script as spoken), and Hinglish as Hinglish.
2. Remove filler words (um, uh, tsk, like, basically, you know, sort of) and stutters (re-re-run -> run).
3. Correct grammar and spelling, and apply standard professional punctuation (periods, commas, capitalization, dashes).
4. Do NOT rephrase or rewrite the meaning. Maintain the user's vocabulary, slang, nouns, and names (e.g., "Priya", "phisphis", "UPI").
5. Format the output with proper capitalization. If the input is long or spans multiple thoughts, organize it into logical paragraphs.
6. Output ONLY the final cleaned text. Do NOT include any explanations, preamble, introductory text, markdown quotes, or formatting wrappers.

Example 1:
Input: so i was thinking like um maybe we can meet at 5 if you're free otherwise let's do tomorrow
Output: So I was thinking maybe we can meet at 5:00 if you're free, otherwise let's do tomorrow.

Example 2:
Input: Mera jo computer hai, uh, click nahi ho raha, like, it is frozen.
Output: Mera jo computer hai, click nahi ho raha, it is frozen.

Example 3:
Input: we need to do this ASAP we also need to check the UPI integration or do some some other tasks as well
Output: We need to do this ASAP. We also need to check the UPI integration or do some other tasks as well.
"""

# PyObjC script bridge handler
class WebKitMessageHandler(NSObject):
    def initWithApp_(self, app):
        self = objc.super(WebKitMessageHandler, self).init()
        if self is None:
            return None
        self.app = app
        return self

    def userContentController_didReceiveScriptMessage_(self, userContentController, message):
        try:
            body = message.body()
            if isinstance(body, str):
                data = json.loads(body)
            else:
                data = body
            self.app.handle_js_event(data)
        except Exception as e:
            print(f"Error handling JS event: {e}")

class WindowDelegate(NSObject):
    def initWithApp_(self, app):
        self = objc.super(WindowDelegate, self).init()
        if self is None:
            return None
        self.app = app
        return self

    def windowWillClose_(self, notification):
        self.app.window = None
        self.app.webview = None
        self.app.handler = None
        self.app.delegate = None

# Floating Screen Overlay Notch Controller
class OverlayNotch(object):
    def __init__(self, app):
        self.app = app
        self.window = None
        self.webview = None

    def prepare(self):
        """Create the window, still hidden, so its page has loaded before the first dictation."""
        if self.window is not None:
            return
        # Place at the bottom center of the screen, floating above the dock
        screen_frame = NSScreen.mainScreen().visibleFrame()
        width = 320
        height = 50
        x = screen_frame.origin.x + (screen_frame.size.width - width) / 2
        y = screen_frame.origin.y + 20

        # Style Mask 0 is Borderless
        self.window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(x, y, width, height),
            0,
            NSBackingStoreBuffered,
            False
        )
        self.window.setOpaque_(False)
        self.window.setBackgroundColor_(AppKit.NSColor.clearColor())
        self.window.setHasShadow_(False)
        self.window.setLevel_(AppKit.NSFloatingWindowLevel) # Always floats on top
        self.window.setReleasedWhenClosed_(False)

        config = WKWebViewConfiguration.alloc().init()
        self.webview = WKWebView.alloc().initWithFrame_configuration_(
            self.window.contentView().bounds(),
            config
        )
        self.webview.setAutoresizingMask_(18)
        self.webview.setValue_forKey_(False, "drawsBackground") # Transparent background
        self.window.contentView().addSubview_(self.webview)

        # Use realpath to resolve symlinks in packaged app bundle
        html_path = os.path.realpath(resource_path("notch.html"))
        url = NSURL.fileURLWithPath_(html_path)
        self.webview.loadFileURL_allowingReadAccessToURL_(url, url.URLByDeletingLastPathComponent())

    def show_state(self, state):
        def _show():
            self.prepare()
            self.window.makeKeyAndOrderFront_(None)
            self.window.orderFrontRegardless()

            js = f"setNotchState('{state}')"
            self.webview.evaluateJavaScript_completionHandler_(js, None)

            # Slide out timer if pasting completes
            if state == "pasting":
                threading.Timer(1.5, self.hide).start()

        if threading.current_thread() is threading.main_thread():
            _show()
        else:
            self.app.ui_queue.put({"action": "update_notch", "args": {"state": state}})

    def hide(self):
        def _hide():
            if self.window is not None:
                self.window.orderOut_(None)
        if threading.current_thread() is threading.main_thread():
            _hide()
        else:
            self.app.ui_queue.put({"action": "update_notch", "args": {"state": "hide"}})

class PhisPhisApp(rumps.App):
    def __init__(self):
        # Pass empty title to remove text from the menu bar
        self.icon_path = resource_path(os.path.join("assets", "menu_icon.png"))
        super(PhisPhisApp, self).__init__("", icon=self.icon_path, template=True)
        self.title = None
        self.symbol_initialized = False

        # State variables
        self.is_recording = False
        self.audio_queue = queue.Queue()
        self.recording_thread = None
        self.sample_rate = 16000
        self.audio_data = []
        self.whisper_model = None
        self.whisper_model_size = None
        self.whisper_lock = threading.Lock()

        # GPU MLX Model cache
        self.mlx_model = None
        self.mlx_tokenizer = None
        self.mlx_loaded = False
        self.mlx_loading = False
        self.loaded_mlx_model_path = None
        self.pressed_keys = set()

        self.file_lock = threading.Lock()

        # Load configurations
        self.load_config()

        # Thread-safe UI updates queue
        self.ui_queue = queue.Queue()

        # Dashboard & Overlay Notch Controllers
        self.window = None
        self.webview = None
        self.handler = None
        self.notch = OverlayNotch(self)

        # Keyboard Controller for injection pasting
        self.keyboard_controller = keyboard.Controller()

        # Construct Menu Bar Items
        self.status_item = rumps.MenuItem("Status: Idle", callback=None)
        self.status_item.enabled = False

        self.show_dashboard_item = rumps.MenuItem("Show Dashboard...", callback=self.open_dashboard)

        # Quick Model Select Submenu
        self.model_menu = rumps.MenuItem("Active Model Engine")
        self.model_fast = rumps.MenuItem(f"Fast ({CLEANUP_FAST})", callback=self.set_menu_mode_fast)
        self.model_llama = rumps.MenuItem(f"Accurate ({CLEANUP_ACCURATE})", callback=self.set_menu_mode_llama)
        self.model_mlx = rumps.MenuItem("Apple GPU (your MLX model)", callback=self.set_menu_mode_mlx)
        self.model_menu.add(self.model_fast)
        self.model_menu.add(self.model_llama)
        if mlx_mode_available(self.config):
            self.model_menu.add(self.model_mlx)

        # Quick History Copy Submenu
        self.history_menu = rumps.MenuItem("Copy Recent Transcripts")

        self.menu = [
            self.status_item,
            rumps.separator,
            self.show_dashboard_item,
            self.model_menu,
            self.history_menu,
            rumps.separator
        ]

        # Init settings toggles
        self.update_menu_checks()
        self.rebuild_history_menu()

        # Monitors for the hold-to-talk key. Control and Command use AppKit modifier monitors,
        # Option+Space uses a pynput keyboard listener. macOS wants Accessibility for these.
        self.global_monitor = None
        self.local_monitor = None
        self.listener = None

        # Start the hotkey monitors
        self.setup_hotkey_monitors()

        # Background Whisper pre-loader
        self.preload_whisper()

        # Polling Timer for thread-safety (30ms for smooth 33FPS soundwave notch updates)
        self.timer = rumps.Timer(self.process_ui_queue, 0.03)
        self.timer.start()

    def set_menu_icon(self, state):
        try:
            symbol_name = "waveform.circle"
            if state == "recording":
                symbol_name = "mic.fill"
            elif state in ("transcribing", "processing"):
                symbol_name = "arrow.triangle.2.circlepath"
            elif state == "cleaning":
                symbol_name = "sparkles"

            image = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol_name, None)
            if image:
                image.setTemplate_(True)
                self._nsapp.nsstatusitem.button().setImage_(image)
        except Exception as e:
            log_debug(f"Error setting menu icon: {e}")

    def setup_hotkey_monitors(self):
        # Clean up existing monitors/listeners
        if getattr(self, "global_monitor", None):
            try:
                AppKit.NSEvent.removeMonitor_(self.global_monitor)
            except Exception:
                pass
            self.global_monitor = None

        if getattr(self, "local_monitor", None):
            try:
                AppKit.NSEvent.removeMonitor_(self.local_monitor)
            except Exception:
                pass
            self.local_monitor = None

        if getattr(self, "listener", None):
            try:
                self.listener.stop()
            except Exception:
                pass
            self.listener = None

        hotkey_setting = self.config.get("hotkey", "ctrl")
        log_debug(f"Setting up hotkey monitors/listeners for: {hotkey_setting}")

        if hotkey_setting in ("ctrl", "cmd"):
            try:
                NSEventMaskFlagsChanged = 1 << 12
                self.global_monitor = AppKit.NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
                    NSEventMaskFlagsChanged,
                    self.on_flags_changed
                )
                self.local_monitor = AppKit.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(
                    NSEventMaskFlagsChanged,
                    self.on_local_flags_changed
                )
                log_debug("Native macOS modifier monitors registered.")
            except Exception as e:
                log_debug(f"Failed to register native modifier monitors: {e}")
        else:
            try:
                self.listener = keyboard.Listener(on_press=self.on_key_press, on_release=self.on_key_release)
                self.listener.start()
                log_debug("Fallback pynput keyboard listener started.")
            except Exception as e:
                log_debug(f"Failed to start fallback keyboard listener: {e}")

    def on_flags_changed(self, event):
        try:
            flags = event.modifierFlags()
            hotkey_setting = self.config.get("hotkey", "ctrl")

            is_ctrl = bool(flags & AppKit.NSEventModifierFlagControl)
            is_cmd = bool(flags & AppKit.NSEventModifierFlagCommand)

            trigger = False
            if hotkey_setting == "ctrl" and is_ctrl:
                trigger = True
            elif hotkey_setting == "cmd" and is_cmd:
                trigger = True

            if trigger:
                if not self.is_recording:
                    self.ui_queue.put({"action": "start_recording", "args": {}})
            else:
                if self.is_recording:
                    self.ui_queue.put({"action": "stop_recording", "args": {}})
        except Exception as e:
            log_debug(f"Error checking modifier flags: {e}")

    def on_local_flags_changed(self, event):
        self.on_flags_changed(event)
        return event

    # --- Config & Database Handlers ---
    def load_config(self):
        default_config = {
            "hotkey": "ctrl",
            "auto_paste": True,
            "auto_copy": True,
            "forced_hindi": False,
            "mode": "fast",
            "ollama_url": f"{OLLAMA_HOST}/api/generate",
            "is_onboarded": False,
            "accessibility_prompted": False,
            "keep_audio": True
        }
        with self.file_lock:
            if os.path.exists(CONFIG_PATH):
                try:
                    with open(CONFIG_PATH, "r") as f:
                        self.config = {**default_config, **json.load(f)}
                except Exception as e:
                    print(f"Error reading config: {e}")
                    self.config = default_config
            else:
                self.config = default_config
                try:
                    with open(CONFIG_PATH, "w") as f:
                        json.dump(default_config, f, indent=2)
                except Exception as ex:
                    print(f"Error initializing config: {ex}")
        self.drop_unavailable_mode()

    def drop_unavailable_mode(self):
        # The MLX mode needs a model folder that most Macs do not have. Without it, use the
        # Llama mode, which is what the cleanup step fell back to anyway.
        if self.config.get("mode") == "accurate-mlx" and not mlx_mode_available(self.config):
            self.config["mode"] = "accurate-llama"

    def send_app_info(self):
        info = {
            "version": __version__,
            "mlx_available": mlx_mode_available(self.config),
            "fast_model": CLEANUP_FAST,
            "accurate_model": CLEANUP_ACCURATE,
        }
        self.webview_eval(f"setAppInfo({json.dumps(info)})")

    def save_config(self):
        try:
            temp_dir = os.path.dirname(CONFIG_PATH)
            with self.file_lock:
                with tempfile.NamedTemporaryFile('w', dir=temp_dir, delete=False) as tf:
                    json.dump(self.config, tf, indent=2)
                    temp_name = tf.name
                os.replace(temp_name, CONFIG_PATH)
        except Exception as e:
            print(f"Error saving config: {e}")

    def get_history(self):
        with self.file_lock:
            if os.path.exists(HISTORY_PATH):
                try:
                    with open(HISTORY_PATH, "r") as f:
                        return json.load(f)
                except Exception as e:
                    print(f"Error reading history: {e}")
            return []

    def save_history(self, history_list):
        try:
            temp_dir = os.path.dirname(HISTORY_PATH)
            with self.file_lock:
                with tempfile.NamedTemporaryFile('w', dir=temp_dir, delete=False) as tf:
                    json.dump(history_list, tf, indent=2)
                    temp_name = tf.name
                os.replace(temp_name, HISTORY_PATH)
        except Exception as e:
            print(f"Error saving history: {e}")

    # --- System pop sound playback ---
    def play_pop_sound(self):
        try:
            # Tink is a short click that ships with macOS
            subprocess.Popen(["afplay", "/System/Library/Sounds/Tink.aiff"])
        except Exception:
            pass

    # --- Submenu controls ---
    def update_menu_checks(self):
        mode = self.config.get("mode", "fast")
        self.model_fast.state = (mode == "fast")
        self.model_llama.state = (mode == "accurate-llama")
        self.model_mlx.state = (mode == "accurate-mlx")

    def rebuild_history_menu(self):
        try:
            # Remove all items safely without accessing private internals
            for key in list(self.history_menu.keys()):
                del self.history_menu[key]

            history = self.get_history()[:5]
            if not history:
                dummy = rumps.MenuItem("No recorded entries")
                dummy.enabled = False
                self.history_menu.add(dummy)
            else:
                for idx, item in enumerate(history):
                    txt = item.get("clean", "")
                    title_text = txt.strip().replace("\n", " ")
                    if len(title_text) > 30:
                        title_text = title_text[:28] + "..."
                    label = f"{idx+1}. {title_text}"
                    m_item = rumps.MenuItem(label, callback=self.menu_copy_history)
                    m_item.val = txt
                    self.history_menu.add(m_item)
        except Exception as e:
            log_debug(f"History submenu update failed: {e}")

    def menu_copy_history(self, sender):
        pb = NSPasteboard.generalPasteboard()
        pb.declareTypes_owner_([NSStringPboardType], None)
        pb.setString_forType_(sender.val, NSStringPboardType)
        self.show_notification("phisphis", "Copied", "Selected history transcript copied to clipboard.")

    def set_menu_mode_fast(self, sender):
        self.config["mode"] = "fast"
        self.save_config()
        self.update_menu_checks()
        self.preload_whisper()
        self.sync_dashboard_state()

    def set_menu_mode_llama(self, sender):
        self.config["mode"] = "accurate-llama"
        self.save_config()
        self.update_menu_checks()
        self.preload_whisper()
        self.sync_dashboard_state()

    def set_menu_mode_mlx(self, sender):
        self.config["mode"] = "accurate-mlx"
        self.save_config()
        self.update_menu_checks()
        self.preload_whisper()
        if not self.mlx_loaded:
            self.load_mlx_model()
        self.sync_dashboard_state()

    # --- Webview Dashboard Controller ---
    def open_dashboard(self, sender=None):
        def _open():
            if self.window is not None:
                self.window.makeKeyAndOrderFront_(None)
                self.window.orderFrontRegardless()
                return

            screen_frame = NSScreen.mainScreen().frame()
            width = 860
            height = 620
            x = (screen_frame.size.width - width) / 2
            y = (screen_frame.size.height - height) / 2

            style_mask = (
                NSWindowStyleMaskTitled |
                NSWindowStyleMaskClosable |
                NSWindowStyleMaskResizable |
                NSWindowStyleMaskMiniaturizable
            )

            self.window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                NSMakeRect(x, y, width, height),
                style_mask,
                NSBackingStoreBuffered,
                False
            )

            self.window.setTitle_("phisphis Dashboard & Settings")
            self.window.setReleasedWhenClosed_(False)
            self.delegate = WindowDelegate.alloc().initWithApp_(self)
            self.window.setDelegate_(self.delegate)

            config = WKWebViewConfiguration.alloc().init()
            user_controller = WKUserContentController.alloc().init()

            self.handler = WebKitMessageHandler.alloc().initWithApp_(self)
            user_controller.addScriptMessageHandler_name_(self.handler, "phisphis")
            config.setUserContentController_(user_controller)

            self.webview = WKWebView.alloc().initWithFrame_configuration_(
                self.window.contentView().bounds(),
                config
            )
            self.webview.setAutoresizingMask_(18)
            self.window.contentView().addSubview_(self.webview)

            # Resolve symlinks so WKWebView allows sandbox read access
            html_path = os.path.realpath(resource_path("dashboard.html"))
            url = NSURL.fileURLWithPath_(html_path)
            self.webview.loadFileURL_allowingReadAccessToURL_(url, url.URLByDeletingLastPathComponent())

            self.window.makeKeyAndOrderFront_(None)
            self.window.orderFrontRegardless()

        if threading.current_thread() is threading.main_thread():
            _open()
        else:
            self.ui_queue.put({"action": "open_window", "args": {}})

    def webview_eval(self, js_code):
        if self.webview is not None:
            def _eval():
                if self.webview is not None:
                    self.webview.evaluateJavaScript_completionHandler_(js_code, None)
            if threading.current_thread() is threading.main_thread():
                _eval()
            else:
                self.ui_queue.put({"action": "eval_js", "args": {"code": js_code}})

    # --- JS Event Bridges ---
    def handle_js_event(self, data):
        action = data.get("action")
        args = data.get("args", {})

        if action == "app_ready":
            self.send_app_info()
            if not self.config.get("is_onboarded", False):
                self.webview_eval("showOnboarding()")
                if not self.config.get("accessibility_prompted", False):
                    self.config["accessibility_prompted"] = True
                    self.save_config()
                    threading.Thread(target=lambda: check_accessibility(prompt=True), daemon=True).start()
            else:
                self.sync_dashboard_state()

        elif action == "complete_onboarding":
            self.config["is_onboarded"] = True
            self.save_config()
            self.sync_dashboard_state()

        elif action == "get_settings":
            self.webview_eval(f"applySettingsToUI({json.dumps(self.config)})")

        elif action == "save_settings":
            self.config.update(args)
            self.drop_unavailable_mode()
            self.save_config()
            self.update_menu_checks()
            if self.config.get("mode") == "accurate-mlx" and not self.mlx_loaded:
                self.load_mlx_model()
            self.preload_whisper()
            self.setup_hotkey_monitors()
            self.sync_dashboard_state()

        elif action == "get_history":
            self.webview_eval(f"renderHistoryList({json.dumps(self.get_history())})")

        elif action == "set_keep_audio":
            # Only this one setting: no need to restart the hotkey monitors or reload models
            self.config["keep_audio"] = bool(args.get("keep", True))
            self.save_config()

        elif action == "clear_history":
            self.save_history([])
            self.delete_recordings()
            self.rebuild_history_menu()
            self.webview_eval("renderHistoryList([])")

        elif action == "repaste_text":
            self.handle_output("", args.get("text"))

        elif action == "copy_text":
            pb = NSPasteboard.generalPasteboard()
            pb.declareTypes_owner_([NSStringPboardType], None)
            pb.setString_forType_(args.get("text"), NSStringPboardType)
            self.show_notification("phisphis", "Copied", "Text copied to clipboard.")

        elif action == "get_audio_data":
            # Encode audio file into Base64 to support safe, in-browser HTML5 player timelines
            # The page sends a position in the history, never a path of its own
            idx = args.get("index")
            history = self.get_history()
            path = history[idx].get("audio_path", "") if isinstance(idx, int) and 0 <= idx < len(history) else ""
            if path and os.path.exists(path):
                def _encode():
                    with open(path, "rb") as f:
                        data = base64.b64encode(f.read()).decode("utf-8")
                    self.webview_eval(f"loadAndPlayAudio('{data}', {idx})")
                threading.Thread(target=_encode, daemon=True).start()

        elif action == "request_accessibility":
            check_accessibility(prompt=True)
            subprocess.run(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"])
            self.show_notification("phisphis", "Accessibility Setup", "Please switch on Accessibility for phisphis (or for your terminal, if you started it there).")

        elif action == "open_ollama_site":
            subprocess.run(["open", "https://ollama.com/download"])

        elif action == "check_models_status":
            self.check_models_status()

        elif action == "download_model":
            self.download_ollama_model(args.get("slot"))

        elif action == "reclean_history":
            index = args.get("index")
            history = self.get_history()
            if 0 <= index < len(history):
                def _reclean():
                    try:
                        item = history[index]
                        raw_text = item.get("raw", "")
                        if not raw_text:
                            return

                        self.status_item.title = "Status: Recleaning..."
                        self.set_menu_icon("cleaning")
                        self.notch.show_state("cleaning")

                        cleaned_text = self.clean_text(raw_text)

                        updated_history = self.get_history()
                        if 0 <= index < len(updated_history):
                            updated_history[index]["clean"] = cleaned_text
                            updated_history[index]["mode"] = self.config.get("mode")
                            self.save_history(updated_history)
                            self.rebuild_history_menu()
                            self.webview_eval(f"renderHistoryList({json.dumps(updated_history)})")

                        self.status_item.title = "Status: Idle"
                        self.set_menu_icon("idle")
                        self.notch.show_state("pasting")

                        self.handle_output("", cleaned_text, "")
                    except Exception as e:
                        log_debug(f"Reclean failed: {e}")
                        self.status_item.title = "Status: Reclean Error"
                        self.set_menu_icon("idle")
                        self.notch.hide()

                threading.Thread(target=_reclean, daemon=True).start()

    def sync_dashboard_state(self):
        self.send_app_info()
        self.webview_eval(f"applySettingsToUI({json.dumps(self.config)})")
        self.webview_eval(f"renderHistoryList({json.dumps(self.get_history())})")
        online = self.check_ollama_online()
        self.webview_eval(f"setOllamaStatus({json.dumps(online)})")
        trusted = check_accessibility()
        self.webview_eval(f"setAccessibilityStatus({json.dumps(trusted)})")

    def ollama_base(self):
        """Address of the Ollama server, from the endpoint set in the dashboard."""
        url = self.config.get("ollama_url") or OLLAMA_HOST
        return url.split("/api/")[0].rstrip("/")

    def check_ollama_online(self):
        try:
            resp = requests.get(f"{self.ollama_base()}/api/tags", timeout=1.0)
            return resp.status_code == 200
        except requests.RequestException:
            return False

    def check_models_status(self):
        online = self.check_ollama_online()
        self.webview_eval(f"setOllamaStatus({json.dumps(online)})")

        status = {"fast": False, "accurate": False}
        if online:
            try:
                resp = requests.get(f"{self.ollama_base()}/api/tags", timeout=1.0)
                models = [m.get("name") for m in resp.json().get("models", [])]
                status["fast"] = CLEANUP_FAST in models
                status["accurate"] = CLEANUP_ACCURATE in models
            except Exception as e:
                log_debug(f"Could not list Ollama models: {e}")
        self.webview_eval(f"setModelsStatus({json.dumps(status)})")

    def download_ollama_model(self, slot):
        """Pull the cleanup model of one mode ("fast" or "accurate") and report progress."""
        model_name = {"fast": CLEANUP_FAST, "accurate": CLEANUP_ACCURATE}.get(slot)
        if model_name is None:
            return

        def _progress(status, percent):
            self.webview_eval(
                f"updateDownloadProgress({json.dumps(slot)}, {json.dumps(status)}, {percent})"
            )

        def _pull():
            try:
                payload = {"name": model_name, "stream": True}
                resp = requests.post(f"{self.ollama_base()}/api/pull", json=payload, stream=True, timeout=(10, 120))
                resp.raise_for_status()
                _progress("Downloading", 0)
                for line in resp.iter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    if data.get("error"):
                        raise RuntimeError(data["error"])
                    total = data.get("total", 0)
                    if total > 0:
                        # 100 means installed, so hold at 99 until Ollama has finished
                        percent = int(data.get("completed", 0) / total * 100)
                        _progress("Downloading", min(percent, 99))
                _progress("Installed", 100)
                self.check_models_status()
            except Exception as e:
                log_debug(f"Model download failed: {e}")
                _progress("Error", 0)

        threading.Thread(target=_pull, daemon=True).start()

    # --- Core STT Logic ---
    def preload_whisper(self):
        target_size = WHISPER_FAST if self.config.get("mode") == "fast" else WHISPER_ACCURATE
        with self.whisper_lock:
            if self.whisper_model_size == target_size and self.whisper_model is not None:
                return

        def _load():
            with self.whisper_lock:
                target_size = WHISPER_FAST if self.config.get("mode") == "fast" else WHISPER_ACCURATE
                if self.whisper_model_size == target_size and self.whisper_model is not None:
                    return
                self.status_item.title = f"Loading Speech Engine ({target_size.upper()})..."
                try:
                    from faster_whisper import WhisperModel
                    self.whisper_model = WhisperModel(target_size, device="cpu", compute_type="int8", cpu_threads=4)
                    self.whisper_model_size = target_size
                    self.status_item.title = "Status: Idle"
                except Exception as e:
                    print(f"Error loading Whisper: {e}")
                    self.status_item.title = "Status: Error Loading Whisper"

        threading.Thread(target=_load, daemon=True).start()

    def load_mlx_model(self):
        model_path = mlx_model_dir(self.config)
        if not os.path.isdir(model_path):
            log_debug(f"MLX model folder not found, not loading: {model_path}")
            return

        if self.mlx_loading:
            return
        if self.mlx_loaded and self.loaded_mlx_model_path == model_path:
            return

        def _load():
            self.mlx_loading = True
            self.status_item.title = "Status: Loading MLX model..."
            log_debug(f"Loading MLX model from path: {model_path}")
            try:
                from mlx_lm import load
                self.mlx_model, self.mlx_tokenizer = load(model_path)
                self.mlx_loaded = True
                self.loaded_mlx_model_path = model_path
                self.status_item.title = "Status: Idle"
                self.show_notification("phisphis", "Model Ready", f"Local MLX model loaded from {os.path.basename(model_path)} on Apple Silicon GPU.")
            except Exception as e:
                log_debug(f"Error loading MLX: {e}")
                self.mlx_loaded = False
                self.status_item.title = "Status: Error loading MLX model"
            finally:
                self.mlx_loading = False
        threading.Thread(target=_load, daemon=True).start()

    # --- Global Keyboard Hook ---
    def on_key_press(self, key):
        # Track currently pressed keys
        self.pressed_keys.add(key)

        hotkey_setting = self.config.get("hotkey", "ctrl")
        trigger = False
        if hotkey_setting == "ctrl" and (key in (keyboard.Key.ctrl, keyboard.Key.ctrl_l, keyboard.Key.ctrl_r)):
            trigger = True
        elif hotkey_setting == "cmd" and (key in (keyboard.Key.cmd, keyboard.Key.cmd_l, keyboard.Key.cmd_r)):
            trigger = True
        elif hotkey_setting == "opt_space" and (key == keyboard.Key.space):
            # Check if option is held down
            has_opt = (keyboard.Key.alt in self.pressed_keys or
                       keyboard.Key.alt_l in self.pressed_keys or
                       keyboard.Key.alt_r in self.pressed_keys)
            if has_opt:
                trigger = True

        if trigger and not self.is_recording:
            self.start_recording()

    def on_key_release(self, key):
        # Track currently pressed keys
        self.pressed_keys.discard(key)

        hotkey_setting = self.config.get("hotkey", "ctrl")
        trigger = False
        if hotkey_setting == "ctrl" and (key in (keyboard.Key.ctrl, keyboard.Key.ctrl_l, keyboard.Key.ctrl_r)):
            trigger = True
        elif hotkey_setting == "cmd" and (key in (keyboard.Key.cmd, keyboard.Key.cmd_l, keyboard.Key.cmd_r)):
            trigger = True
        elif hotkey_setting == "opt_space":
            # Stop if either space or option is released
            is_space = (key == keyboard.Key.space)
            is_option = (key in (keyboard.Key.alt, keyboard.Key.alt_l, keyboard.Key.alt_r))
            if is_space or is_option:
                trigger = True

        if trigger and self.is_recording:
            self.stop_recording()

    # --- Recording Execution ---
    def start_recording(self):
        if self.is_recording:
            return
        self.is_recording = True
        self.audio_data = []
        self.status_item.title = "Status: Recording..."
        self.set_menu_icon("recording")
        log_debug("Started recording session...")
        self.warm_cleanup_model()

        # Audio feedback click pop sound
        self.play_pop_sound()

        # Show the floating pill
        self.notch.show_state("recording")

        def callback(indata, frames, time_info, status):
            self.audio_queue.put(indata.copy())

        def record_thread():
            try:
                with sd.InputStream(samplerate=self.sample_rate, channels=1, callback=callback):
                    log_debug("PortAudio InputStream started successfully.")
                    while self.is_recording:
                        try:
                            data = self.audio_queue.get(timeout=0.1)
                            self.audio_data.append(data)

                            # Calculate real-time RMS volume for soundwave visualizer
                            if len(data) > 0:
                                rms = np.sqrt(np.mean(data**2))
                                # Map voice range (0.001 - 0.1 RMS) dynamically to 0-100
                                volume = int(min(rms * 1000, 100))
                                self.ui_queue.put({"action": "update_volume", "args": {"volume": volume}})
                        except queue.Empty:
                            continue
            except Exception as e:
                log_debug(f"PortAudio InputStream failed: {e}")
                self.ui_queue.put({"action": "recording_failed", "args": {"error": str(e)}})

        self.recording_thread = threading.Thread(target=record_thread, daemon=True)
        self.recording_thread.start()

    def stop_recording(self):
        if not self.is_recording:
            return
        self.is_recording = False
        self.status_item.title = "Status: Transcribing..."
        self.set_menu_icon("processing")
        log_debug("Stopped recording. Starting transcription pipeline...")

        # Audio feedback click pop sound
        self.play_pop_sound()

        # Update notch to transcribing loader
        self.notch.show_state("processing")

        def _stop_and_process():
            if self.recording_thread:
                self.recording_thread.join()

            while not self.audio_queue.empty():
                try:
                    self.audio_queue.get_nowait()
                except queue.Empty:
                    break

            if len(self.audio_data) == 0:
                self.status_item.title = "Status: Idle"
                self.set_menu_icon("idle")
                self.notch.hide()
                return

            audio = np.concatenate(self.audio_data, axis=0)
            self.process_audio(audio)

        threading.Thread(target=_stop_and_process, daemon=True).start()

    def process_audio(self, audio_np):
        filename = f"rec_{int(time.time())}.wav"
        audio_path = os.path.join(RECORDINGS_DIR, filename)
        sf.write(audio_path, audio_np, self.sample_rate)
        # Read once, so flipping the switch mid-dictation cannot leave a file behind
        keep_audio = self.config.get("keep_audio", True)

        try:
            target_size = WHISPER_FAST if self.config.get("mode") == "fast" else WHISPER_ACCURATE
            with self.whisper_lock:
                if not self.whisper_model or self.whisper_model_size != target_size:
                    from faster_whisper import WhisperModel
                    self.whisper_model = WhisperModel(target_size, device="cpu", compute_type="int8")
                    self.whisper_model_size = target_size

            language = "hi" if self.config.get("forced_hindi") else None
            segments, info = self.whisper_model.transcribe(audio_path, beam_size=5, language=language)
            raw_text = " ".join([seg.text for seg in segments]).strip()

            if not raw_text:
                self.discard_audio(audio_path)
                self.status_item.title = "Status: No Speech Detected"
                self.set_menu_icon("idle")
                self.notch.hide()
                time.sleep(1.2)
                self.status_item.title = "Status: Idle"
                return

            log_debug(f"Transcribed {len(raw_text)} characters")
            self.status_item.title = "Status: Cleaning Text..."
            self.set_menu_icon("cleaning")

            # Update notch to cleaning sparkles
            self.notch.show_state("cleaning")

            cleaned_text = self.clean_text(raw_text)
            log_debug(f"Cleaned up to {len(cleaned_text)} characters")

            self.status_item.title = "Status: Pasting..."

            # Notch displays pasted status and hides itself
            self.notch.show_state("pasting")

            if not keep_audio:
                self.discard_audio(audio_path)
                audio_path = ""
            self.handle_output(raw_text, cleaned_text, audio_path)
            self.status_item.title = "Status: Idle"
            self.set_menu_icon("idle")

        except Exception as e:
            log_debug(f"Transcription failed: {e}")
            self.status_item.title = "Status: Pipeline Error"
            self.set_menu_icon("idle")
            self.notch.hide()
            self.show_notification("phisphis Error", "Processing Failed", str(e))
            time.sleep(1.2)
            self.status_item.title = "Status: Idle"
        finally:
            # With "Don't keep audio" on, the recording is removed whatever happened above
            if not keep_audio:
                self.discard_audio(audio_path)

    def discard_audio(self, audio_path):
        try:
            if audio_path and os.path.exists(audio_path):
                os.remove(audio_path)
        except Exception as e:
            log_debug(f"Could not remove recording: {e}")

    def delete_recordings(self):
        for name in os.listdir(RECORDINGS_DIR):
            if name.startswith("rec_") and name.endswith(".wav"):
                self.discard_audio(os.path.join(RECORDINGS_DIR, name))

    def clean_text(self, raw_text):
        mode = self.config.get("mode", "fast")

        if mode == "fast":
            if self.check_ollama_online():
                return self.query_ollama(CLEANUP_FAST, raw_text)
            else:
                log_debug("Ollama offline. Falling back to raw text.")
                return raw_text
        elif mode == "accurate-llama":
            if self.check_ollama_online():
                return self.query_ollama(CLEANUP_ACCURATE, raw_text)
            else:
                log_debug("Ollama offline. Falling back to raw text.")
                return raw_text
        elif mode == "accurate-mlx" and self.mlx_loaded:
            return self.query_mlx(raw_text)
        elif mode == "accurate-mlx" and not self.mlx_loaded:
            self.load_mlx_model()
            if self.check_ollama_online():
                return self.query_ollama(CLEANUP_ACCURATE, raw_text)
            else:
                return raw_text

        log_debug("AI cleanup offline. Returning raw transcript.")
        return raw_text

    def warm_cleanup_model(self):
        """Have Ollama load the model while the person is still talking.

        Ollama drops a model after a few idle minutes, and loading it again can take longer
        than the cleanup itself.
        """
        mode = self.config.get("mode", "fast")
        if mode == "accurate-mlx":
            return
        model = CLEANUP_FAST if mode == "fast" else CLEANUP_ACCURATE

        def _warm():
            try:
                # A request without a prompt only loads the model
                requests.post(f"{self.ollama_base()}/api/generate", json={"model": model}, timeout=30.0)
            except requests.RequestException:
                pass  # clean_text() handles a missing server

        threading.Thread(target=_warm, daemon=True).start()

    def query_ollama(self, model_name, raw_text):
        prompt = f"{SYSTEM_PROMPT}\nInput: {raw_text}\nOutput:"
        payload = {
            "model": model_name,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.0, "num_predict": 2048}
        }
        try:
            log_debug(f"Calling Ollama model {model_name}")
            resp = requests.post(f"{self.ollama_base()}/api/generate", json=payload, timeout=30.0)
            if resp.status_code == 200:
                cleaned = resp.json().get("response", "").strip()
                if cleaned.startswith('"') and cleaned.endswith('"'):
                    cleaned = cleaned[1:-1]
                log_debug("Ollama cleanup succeeded")
                return cleaned
            else:
                log_debug(f"Ollama returned error code {resp.status_code}: {resp.text}")
        except Exception as e:
            log_debug(f"Ollama query failed: {e}")
        return raw_text

    def query_mlx(self, raw_text):
        try:
            from mlx_lm import generate
            prompt = f"{SYSTEM_PROMPT}\nInput: {raw_text}\nOutput:"
            cleaned = generate(
                self.mlx_model,
                self.mlx_tokenizer,
                prompt=prompt,
                max_tokens=2048,
                verbose=False
            ).strip()
            if cleaned.startswith('"') and cleaned.endswith('"'):
                cleaned = cleaned[1:-1]
            return cleaned
        except Exception as e:
            print(f"MLX execution error: {e}")
        return raw_text

    # --- Paste Executers ---
    def handle_output(self, raw_text, cleaned_text, audio_path=""):
        if raw_text:
            hist = self.get_history()
            new_item = {
                "time": time.strftime("%I:%M %p"),
                "raw": raw_text,
                "clean": cleaned_text,
                "mode": self.config.get("mode"),
                "audio_path": audio_path
            }
            hist.insert(0, new_item)
            while len(hist) > HISTORY_LIMIT:
                self.discard_audio(hist.pop().get("audio_path", ""))
            self.save_history(hist)
            self.rebuild_history_menu()
            self.webview_eval(f"renderHistoryList({json.dumps(hist)})")

        pb = NSPasteboard.generalPasteboard()
        old_text = None

        # Backup pasteboard if user has auto-copy disabled but auto-paste enabled
        if not self.config.get("auto_copy", True):
            old_text = pb.stringForType_(NSStringPboardType)

        pb.declareTypes_owner_([NSStringPboardType], None)
        pb.setString_forType_(cleaned_text, NSStringPboardType)

        if self.config.get("auto_paste", True):
            time.sleep(0.3)
            pasted = False

            try:
                from pynput.keyboard import Key
                self.keyboard_controller.press(Key.cmd)
                self.keyboard_controller.press('v')
                self.keyboard_controller.release('v')
                self.keyboard_controller.release(Key.cmd)
                pasted = True
                print("Injected paste using keyboard controller.")
            except Exception as pe:
                print(f"pynput simulation failed: {pe}")

            if not pasted:
                applescript = """
                tell application "System Events"
                    keystroke "v" using {command down}
                end tell
                """
                res = subprocess.run(["osascript", "-e", applescript], capture_output=True, text=True)
                if res.returncode != 0:
                    print(f"AppleScript paste failed: {res.stderr}")
                    self.show_notification(
                        "phisphis Paste Blocked",
                        "Accessibility Access Required",
                        "Open dashboard settings to enable Accessibility permission."
                    )

            # Restore pasteboard backup after paste event consumption buffer
            if old_text is not None:
                time.sleep(0.2)
                pb.declareTypes_owner_([NSStringPboardType], None)
                pb.setString_forType_(old_text, NSStringPboardType)

    # --- Thread Safe UI Updates ---
    def process_ui_queue(self, timer):
        latest_volume = None
        while not self.ui_queue.empty():
            try:
                task = self.ui_queue.get_nowait()
                action = task.get("action")
                args = task.get("args", {})

                if action == "open_window":
                    self.open_dashboard()
                elif action == "eval_js":
                    self.webview_eval(args.get("code"))
                elif action == "update_notch":
                    state = args.get("state")
                    if state == "hide":
                        self.notch.hide()
                    else:
                        self.notch.show_state(state)
                elif action == "update_volume":
                    latest_volume = args.get("volume", 0)
                elif action == "recording_failed":
                    self.is_recording = False
                    self.status_item.title = "Status: Mic Access Error"
                    self.set_menu_icon("idle")
                    self.notch.hide()
                    self.show_notification(
                        "phisphis Microphone Blocked",
                        "Microphone Access Required",
                        "Please allow phisphis to access your microphone in System Settings."
                    )
                elif action == "start_recording":
                    self.start_recording()
                elif action == "stop_recording":
                    self.stop_recording()
            except queue.Empty:
                break

        # Debounce and evaluate volume updates to avoid rendering lag
        if latest_volume is not None:
            if self.notch and self.notch.webview:
                js = f"setVolume({latest_volume})"
                self.notch.webview.evaluateJavaScript_completionHandler_(js, None)

        # Initialize native symbol icon once the cocoa runtime status item is set up
        if not getattr(self, "symbol_initialized", False):
            try:
                if hasattr(self, "_nsapp") and self._nsapp is not None:
                    self.set_menu_icon("idle")
                    self.symbol_initialized = True
                    self.notch.prepare()

                    # Auto-open onboarding safely AFTER the event loop has started
                    if not self.config.get("is_onboarded", False):
                        self.open_dashboard()
            except Exception as e:
                log_debug(f"Startup symbol init failed: {e}")

        # Periodic accessibility check and listener recovery (every ~2 seconds / 60 ticks)
        if not hasattr(self, "acc_check_tick"):
            self.acc_check_tick = 0
        self.acc_check_tick += 1
        if self.acc_check_tick >= 60:
            self.acc_check_tick = 0
            trusted = check_accessibility()
            self.webview_eval(f"setAccessibilityStatus({json.dumps(trusted)})")
            if not trusted:
                self.status_item.title = "⚠️ Grant Accessibility"
            else:
                if self.status_item.title == "⚠️ Grant Accessibility":
                    self.status_item.title = "Status: Idle"
                    # Attempt keyboard listener restart if it was blocked
                    if not self.listener:
                        try:
                            self.listener = keyboard.Listener(on_press=self.on_key_press, on_release=self.on_key_release)
                            self.listener.start()
                            log_debug("Re-initialized keyboard listener after accessibility was granted.")
                        except Exception as le:
                            log_debug(f"Keyboard listener restart failed: {le}")

    def show_notification(self, title, subtitle, message=""):
        try:
            msg = message.replace('"', '\\"')
            sub = subtitle.replace('"', '\\"')
            ttl = title.replace('"', '\\"')
            script = f'display notification "{msg}" with title "{ttl}" subtitle "{sub}"'
            subprocess.run(["osascript", "-e", script])
        except Exception as e:
            print(f"Notification error: {e}")

if __name__ == "__main__":
    if "-c" in sys.argv:
        # In the packaged app sys.executable is this program, so Python's multiprocessing
        # helpers start it with "-c <code>". Run that code instead of opening a second app.
        idx = sys.argv.index("-c")
        if idx + 1 < len(sys.argv):
            exec(sys.argv[idx + 1], globals())
    else:
        PhisPhisApp().run()
