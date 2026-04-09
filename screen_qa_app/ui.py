from __future__ import annotations

import ctypes
import queue
import threading
import time
import wave
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

import pystray
from PIL import Image, ImageDraw, ImageTk

from audio import play_audio, play_recording_indicator, stop_audio
from capture import capture_annotated_screenshot
from config import (
    APP_DIR,
    AUDIO_DIR,
    APP_ICON_PATH,
    FATHER_MULTIMODAL_MODEL,
    HIDE_TO_TRAY_DELAY_MS,
    HOTKEY_DISPLAY_NAME,
    HOTKEY_NAME,
    MIN_AUDIO_SECONDS,
    POP_UP_ON_SEND,
    SCREENSHOT_CAPTURE_DELAY_MS,
    START_HIDDEN_TO_TRAY,
)
from cursor_feedback import restore_cursor, set_recording_cursor
from diagnostics import LOG_PATH, log_event
from hotkey_hook import HotkeyHook
from memory import SessionMemory
from openai_client import ask_about_screen, get_configured_api_key, save_api_key, synthesize_speech, transcribe_audio
from recorder import VoiceRecorder
from settings import AppSettings

GWL_EXSTYLE = -20
GWL_STYLE = -16
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_FRAMECHANGED = 0x0020
WS_EX_TOOLWINDOW = 0x00000080
WS_MINIMIZEBOX = 0x00020000
WS_SYSMENU = 0x00080000
IDLE_MOVEMENT_RESET_PIXELS = 4
DEEP_SLEEP_AFTER_SECONDS = 180.0
HOTKEY_HOLD_SECONDS = 1.0
HOTKEY_RELEASE_POLL_MS = 40
HOTKEY_DOUBLE_TAP_WINDOW_MS = 325


class ScreenQAApp(tk.Tk):
    def __init__(self, app_settings: AppSettings | None = None, enable_background_services: bool = True):
        super().__init__()
        self.title("Box")
        self.geometry("820x620")
        self.memory = SessionMemory()
        self.app_settings = app_settings or AppSettings()
        self.result_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.voice_enabled = tk.BooleanVar(value=True)
        self.compact_mode = tk.BooleanVar(value=False)
        self.recorder = VoiceRecorder()
        self.current_capture = None
        self.is_busy = False
        self.is_playing = False
        self.playback_stop_event = threading.Event()
        self.hotkey_hook: HotkeyHook | None = None
        self.hotkey_binding: tuple[str, str, int] | None = None
        self.recording_started_at = 0.0
        self.tray_icon = None
        self._after_ids: list[str] = []
        self._drag_offset_x = 0
        self._drag_offset_y = 0
        self._hotkey_owner_hwnd = 0
        self._last_external_foreground_hwnd = 0
        self._last_external_foreground_title = ""
        self._blink_until = 0.0
        self._mascot_state = "idle"
        self._talk_until = 0.0
        self._startup_pop_until = 0.0
        self._closing_animation_until = 0.0
        self._last_pointer_position: tuple[int, int] | None = None
        self._last_pointer_move_at = time.monotonic()
        self._next_idle_blink_at = self._last_pointer_move_at + 6.0
        self._is_closing = False
        self._settings_window: tk.Toplevel | None = None
        self._about_window: tk.Toplevel | None = None
        self._about_photo = None
        self._title_label: tk.Label | None = None
        self._settings_vars: dict[str, tk.StringVar] = {}
        self._settings_text_widgets: dict[str, tk.Text] = {}
        self._hotkey_is_pressed = False
        self._hotkey_pressed_at = 0.0
        self._hotkey_release_poll_after_id: str | None = None
        self._hotkey_hold_after_id: str | None = None
        self._pending_single_tap_after_id: str | None = None
        self._double_tap_pending = False
        self._ignore_hotkey_release_action = False
        self._continuous_recording_mode = False
        self._one_shot_model_override: str | None = None
        self._window_icon = None
        self._minimize_to_tray_pending = False
        self._build_ui()
        self._apply_app_icon()
        self._queue_after(1, self._apply_window_style)
        self._queue_after(120, self._run_startup_pop_animation)
        self._queue_after(150, self._track_external_foreground_window)
        if enable_background_services:
            self._start_hotkey_listener()
            self._start_tray_icon()
            self._schedule_startup_self_test()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Unmap>", self._handle_main_window_unmap, add="+")
        if START_HIDDEN_TO_TRAY:
            self.after(HIDE_TO_TRAY_DELAY_MS, self._hide_to_tray)
        self._queue_after(100, self._drain_queue)
        self._queue_after(200, self._ensure_api_key_configured)
        if self.memory.load_warning:
            self._set_status(self.memory.load_warning)
        elif self.app_settings.load_warning:
            self._set_status(self.app_settings.load_warning)

    def _build_ui(self) -> None:
        self.geometry("250x82")
        self.minsize(220, 72)
        self.resizable(False, False)
        self.configure(bg="#f3f4f6")
        self.attributes("-topmost", True)
        self._configure_style()
        self._last_status = "Ready"

        root = ttk.Frame(self, padding=6, style="App.TFrame")
        root.pack(fill=tk.BOTH, expand=True)

        header = tk.Frame(root, bg="#22c55e", padx=10, pady=8)
        header.pack(fill=tk.X)
        header.columnconfigure(0, weight=1)
        header.columnconfigure(1, weight=0, minsize=112)
        self._enable_window_drag(header)

        header_text = tk.Frame(header, bg="#22c55e")
        header_text.grid(row=0, column=0, sticky="nsew")
        self._enable_window_drag(header_text)
        self._title_label = tk.Label(
            header_text,
            text="Box",
            bg="#22c55e",
            fg="#ffffff",
            font=("Segoe UI Semibold", 15),
            cursor="hand2",
        )
        self._title_label.pack(anchor=tk.W)
        self._title_label.bind("<Button-1>", self._open_about_window, add="+")
        self.mascot_canvas = tk.Canvas(header, width=100, height=46, bg="#22c55e", highlightthickness=0)
        self.mascot_canvas.grid(row=0, column=1, sticky="e", padx=(8, 0))
        self.mascot_canvas.configure(cursor="hand2")
        self.mascot_canvas.bind("<Button-1>", self._open_settings_window, add="+")
        self.mascot_canvas.bind("<Button-3>", self._open_about_window, add="+")
        self._draw_mascot()
        self._queue_after(80, self._animate_mascot)

        self.status_label = tk.Label(
            root,
            text=self._last_status,
            bg="#f3f4f6",
            fg="#334155",
            anchor="w",
            justify="left",
            font=("Segoe UI", 9),
            padx=4,
            pady=4,
        )
        self.status_label.pack(fill=tk.X, pady=(4, 0))
        self.update_idletasks()
        self._position_main_window_upper_right()

    def _position_main_window_upper_right(self) -> None:
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        screen_width = self.winfo_screenwidth()
        x = max(0, screen_width - width - 24)
        y = 24
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _apply_app_icon(self) -> None:
        if not APP_ICON_PATH.exists():
            return
        try:
            self.iconbitmap(default=str(APP_ICON_PATH))
        except Exception:
            try:
                self._window_icon = tk.PhotoImage(file=str(APP_ICON_PATH))
                self.iconphoto(True, self._window_icon)
            except Exception:
                pass

    def _ensure_api_key_configured(self) -> None:
        if get_configured_api_key():
            return
        self._show_window(take_focus=True, raise_window=True)
        api_key = simpledialog.askstring(
            "OpenAI API Key",
            "Enter your OpenAI API key for Box.\n\nIt will be saved to the local .env file on this computer.",
            parent=self,
        )
        if not api_key:
            self._set_status("OpenAI API key not set. Open Settings or restart Box to add it.")
            return
        try:
            save_api_key(api_key)
            self._set_status("OpenAI API key saved.")
            messagebox.showinfo("Box", "OpenAI API key saved.")
        except OSError as exc:
            self._set_status(f"Error saving API key: {exc}")
            messagebox.showerror("Box", f"Could not save API key: {exc}")

    def _configure_style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("App.TFrame", background="#f3f4f6")
        style.configure("Header.TFrame", background="#22c55e")
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("HeaderTitle.TLabel", background="#22c55e", foreground="#ffffff", font=("Segoe UI Semibold", 18))
        style.configure("HeaderSubtle.TLabel", background="#22c55e", foreground="#dcfce7", font=("Segoe UI", 10))
        style.configure("Status.TLabel", background="#dcfce7", foreground="#15803d", font=("Segoe UI Semibold", 10))
        style.configure("Section.TLabel", background="#ffffff", foreground="#334155", font=("Segoe UI Semibold", 10))
        style.configure("Subtle.TLabel", background="#f3f4f6", foreground="#64748b", font=("Segoe UI", 9))
        style.configure("Switch.TCheckbutton", background="#f3f4f6", foreground="#334155", font=("Segoe UI", 9))
        style.map("Switch.TCheckbutton", background=[("active", "#f3f4f6")])
        style.configure(
            "Primary.TButton",
            background="#22c55e",
            foreground="#ffffff",
            borderwidth=0,
            focusthickness=0,
            font=("Segoe UI Semibold", 10),
            padding=(16, 10),
        )
        style.map("Primary.TButton", background=[("active", "#16a34a"), ("disabled", "#86efac")])
        style.configure(
            "Ghost.TButton",
            background="#e5e7eb",
            foreground="#374151",
            borderwidth=0,
            focusthickness=0,
            font=("Segoe UI Semibold", 10),
            padding=(14, 10),
        )
        style.map("Ghost.TButton", background=[("active", "#d1d5db"), ("disabled", "#e5e7eb")])

    def _draw_mascot(self, pupil_dx: int = 0, pupil_dy: int = 0, blink: bool = False) -> None:
        canvas = self.mascot_canvas
        canvas.delete("all")
        canvas.create_rectangle(4, 6, 92, 40, fill="#ffd84d", outline="#b7791f", width=2)
        canvas.create_polygon(4, 6, 14, 1, 92, 1, 92, 6, fill="#fff2a8", outline="#b7791f")
        canvas.create_polygon(92, 6, 99, 12, 99, 42, 92, 40, fill="#eab308", outline="#b7791f")
        canvas.create_line(14, 15, 82, 15, fill="#f59e0b", width=2)
        canvas.create_line(14, 33, 82, 33, fill="#f59e0b", width=2)

        thinking = self._mascot_state == "thinking"
        talking = self._mascot_state == "talking"
        sleeping = self._mascot_state in {"sleeping", "deep_sleep"}
        deep_sleep = self._mascot_state == "deep_sleep"
        confused = self._mascot_state == "confused"
        startup_pop = time.monotonic() < self._startup_pop_until
        closing_pop = time.monotonic() < self._closing_animation_until
        if closing_pop:
            left_eye = (12, 5, 47, 38)
            right_eye = (47, 5, 82, 38)
        elif startup_pop:
            pop_phase = int((time.monotonic() * 8) % 2)
            left_eye = (12, 6, 47, 37) if pop_phase == 0 else (14, 8, 45, 35)
            right_eye = (47, 6, 82, 37) if pop_phase == 0 else (49, 8, 80, 35)
        elif talking:
            left_eye = (14, 8, 45, 35)
            right_eye = (49, 8, 80, 35)
        else:
            left_eye = (18, 12, 43, 34)
            right_eye = (53, 12, 78, 34)

        if thinking:
            bounce = int(2 * ((time.monotonic() * 3) % 1))
            canvas.create_text(
                84,
                4 - bounce,
                text="?",
                fill="#0f172a",
                font=("Segoe UI Semibold", 16),
                anchor="s",
            )
        elif confused:
            canvas.create_text(
                84,
                5,
                text="?",
                fill="#0f172a",
                font=("Segoe UI Semibold", 15),
                anchor="s",
            )
        elif deep_sleep:
            phase = time.monotonic()
            z_specs = [
                (74, 12, 10, -((phase * 8) % 6)),
                (84, 6, 12, -((phase * 6) % 5)),
                (92, 2, 9, -((phase * 4) % 4)),
            ]
            for x, y, size, drift in z_specs:
                canvas.create_text(
                    x,
                    y + drift,
                    text="Z",
                    fill="#0f172a",
                    font=("Segoe UI Semibold", size),
                    anchor="center",
                )

        if blink or sleeping:
            canvas.create_line(18, 23, 43, 23, fill="#64748b", width=3)
            canvas.create_line(53, 23, 78, 23, fill="#64748b", width=3)
        else:
            canvas.create_oval(*left_eye, fill="#ffffff", outline="#64748b", width=2)
            canvas.create_oval(*right_eye, fill="#ffffff", outline="#64748b", width=2)
            pupil_y_offset = -6 if closing_pop else (-5 if startup_pop else (-4 if thinking else pupil_dy))
            pupil_size = 11 if (startup_pop or closing_pop) else (10 if talking else 8)
            left_pupil_x = 24 if (startup_pop or talking or closing_pop) else 27
            right_pupil_x = 59 if (startup_pop or talking or closing_pop) else 62
            pupil_top = 14 if closing_pop else (15 if startup_pop else (17 if talking else 20))
            canvas.create_oval(
                left_pupil_x + pupil_dx,
                pupil_top + pupil_y_offset,
                left_pupil_x + pupil_dx + pupil_size,
                pupil_top + pupil_y_offset + pupil_size,
                fill="#020617",
                outline="",
            )
            canvas.create_oval(
                right_pupil_x + pupil_dx,
                pupil_top + pupil_y_offset,
                right_pupil_x + pupil_dx + pupil_size,
                pupil_top + pupil_y_offset + pupil_size,
                fill="#020617",
                outline="",
            )
            canvas.create_oval(
                left_pupil_x + pupil_dx + 3,
                pupil_top + pupil_y_offset + 2,
                left_pupil_x + pupil_dx + 5,
                pupil_top + pupil_y_offset + 4,
                fill="#ffffff",
                outline="",
            )
            canvas.create_oval(
                right_pupil_x + pupil_dx + 3,
                pupil_top + pupil_y_offset + 2,
                right_pupil_x + pupil_dx + 5,
                pupil_top + pupil_y_offset + 4,
                fill="#ffffff",
                outline="",
            )
            if confused:
                canvas.create_line(20, 13, 41, 18, fill="#64748b", width=2)
                canvas.create_line(55, 17, 76, 12, fill="#64748b", width=2)

        if closing_pop:
            canvas.create_oval(40, 28, 53, 41, outline="#7c2d12", width=3)
        elif startup_pop:
            canvas.create_arc(35, 28, 57, 40, start=180, extent=180, style=tk.ARC, outline="#7c2d12", width=3)
        elif talking:
            mouth_phase = int((time.monotonic() * 4) % 2)
            if mouth_phase == 0:
                canvas.create_oval(36, 30, 56, 40, fill="#7c2d12", outline="#7c2d12")
                canvas.create_arc(38, 30, 54, 38, start=180, extent=180, fill="#fca5a5", outline="#fca5a5")
            else:
                canvas.create_line(37, 35, 55, 35, fill="#7c2d12", width=3, capstyle=tk.ROUND)
        elif confused:
            canvas.create_arc(39, 35, 55, 39, start=20, extent=140, style=tk.ARC, outline="#7c2d12", width=2)
        elif sleeping:
            canvas.create_arc(38, 33, 56, 39, start=200, extent=140, style=tk.ARC, outline="#7c2d12", width=2)
        else:
            canvas.create_arc(38, 31, 56, 39, start=200, extent=140, style=tk.ARC, outline="#7c2d12", width=2)

    def _animate_mascot(self) -> None:
        if hasattr(self, "mascot_canvas"):
            now = time.monotonic()
            pointer_x = self.winfo_pointerx()
            pointer_y = self.winfo_pointery()
            self._update_idle_mascot_state(pointer_x, pointer_y, now)
            center_x = self.mascot_canvas.winfo_rootx() + 50
            center_y = self.mascot_canvas.winfo_rooty() + 23
            dx = max(-4, min(4, int((pointer_x - center_x) / 110)))
            dy = max(-3, min(3, int((pointer_y - center_y) / 110)))
            if self._mascot_state == "thinking":
                dx = max(-2, min(2, dx))
            if self._mascot_state in {"sleeping", "deep_sleep"}:
                dx = 0
                dy = 0
            if self._mascot_state in {"talking", "confused"} and now >= self._talk_until:
                self._mascot_state = "idle"
            should_blink = self._mascot_state != "talking" and now < self._blink_until
            self._draw_mascot(dx, dy, blink=should_blink)
        self._queue_after(80, self._animate_mascot)

    def _update_idle_mascot_state(self, pointer_x: int, pointer_y: int, now: float) -> None:
        current_position = (pointer_x, pointer_y)
        if self._last_pointer_position is None:
            self._last_pointer_position = current_position
            self._last_pointer_move_at = now
            self._next_idle_blink_at = now + 6.0
            return

        move_x = abs(current_position[0] - self._last_pointer_position[0])
        move_y = abs(current_position[1] - self._last_pointer_position[1])
        if max(move_x, move_y) >= IDLE_MOVEMENT_RESET_PIXELS:
            self._last_pointer_position = current_position
            self._last_pointer_move_at = now
            self._next_idle_blink_at = now + 6.0
            self._blink_until = 0.0
            if self._mascot_state in {"sleeping", "deep_sleep"}:
                self._mascot_state = "idle"
            return

        idle_seconds = now - self._last_pointer_move_at
        if idle_seconds >= DEEP_SLEEP_AFTER_SECONDS and self._mascot_state not in {"talking", "thinking"}:
            self._mascot_state = "deep_sleep"
            self._blink_until = 0.0
            return

        if idle_seconds >= 60.0 and self._mascot_state not in {"talking", "thinking"}:
            self._mascot_state = "sleeping"
            self._blink_until = 0.0
            return

        if self._mascot_state in {"sleeping", "deep_sleep"}:
            self._mascot_state = "idle"

        if idle_seconds >= 6.0 and now >= self._next_idle_blink_at and self._mascot_state == "idle":
            self._blink_mascot(0.16)
            self._next_idle_blink_at = now + 3.0

    def _blink_mascot(self, duration_seconds: float = 0.16) -> None:
        self._blink_until = max(self._blink_until, time.monotonic() + duration_seconds)

    def _set_mascot_state(self, state: str, duration_seconds: float | None = None) -> None:
        self._mascot_state = state
        if state == "talking":
            self._talk_until = time.monotonic() + (duration_seconds or 0.8)
            self._blink_until = 0.0
        elif state == "confused":
            self._talk_until = time.monotonic() + (duration_seconds or 2.0)
            self._blink_until = 0.0
        elif state != "thinking":
            self._talk_until = 0.0

    def _run_startup_pop_animation(self) -> None:
        self._startup_pop_until = time.monotonic() + 1.0
        self._blink_mascot(0.12)

    def _run_close_animation(self) -> None:
        self._closing_animation_until = time.monotonic() + 0.7
        self._blink_until = 0.0
        self._set_mascot_state("idle")

    def _start_hotkey_listener(self) -> None:
        hotkey_vk = _virtual_key_for_hotkey(HOTKEY_NAME.lower())
        if hotkey_vk is None:
            self._set_status(f"Unsupported hotkey '{HOTKEY_NAME}'. Check config.py.")
            return
        self.hotkey_hook = HotkeyHook(
            hotkey_id=1,
            virtual_key=hotkey_vk,
            on_trigger=lambda: self.result_queue.put(("hotkey_press", HOTKEY_DISPLAY_NAME)),
        )
        self.hotkey_hook.start()
        self.hotkey_binding = (HOTKEY_NAME, HOTKEY_DISPLAY_NAME, hotkey_vk)
        log_event(f"Hotkey listener started for {HOTKEY_DISPLAY_NAME} with virtual key {hotkey_vk}.")
        self._set_status(
            f"Ready. Tap {HOTKEY_DISPLAY_NAME} to record, double-tap for father mode, or hold for continuous recording."
        )

    def _start_tray_icon(self) -> None:
        image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((6, 20, 58, 52), radius=9, fill=(250, 204, 21, 255), outline=(180, 83, 9, 255), width=3)
        draw.rounded_rectangle((16, 12, 48, 24), radius=5, fill=(254, 240, 138, 255), outline=(180, 83, 9, 255), width=3)
        draw.rounded_rectangle((20, 28, 44, 44), radius=4, fill=(255, 255, 255, 255), outline=(100, 116, 139, 255), width=2)
        draw.ellipse((23, 30, 31, 38), fill=(15, 23, 42, 255))
        draw.ellipse((33, 30, 41, 38), fill=(15, 23, 42, 255))
        draw.arc((23, 38, 41, 46), start=200, end=340, fill=(124, 45, 18, 255), width=2)
        draw.line((10, 26, 18, 18), fill=(255, 255, 255, 190), width=2)
        draw.line((54, 26, 46, 18), fill=(217, 119, 6, 220), width=2)

        menu = pystray.Menu(
            pystray.MenuItem("Show", lambda: self.result_queue.put(("show_window", True))),
            pystray.MenuItem("Settings", lambda: self.result_queue.put(("show_settings", None))),
            pystray.MenuItem("About", lambda: self.result_queue.put(("show_about", None))),
            pystray.MenuItem("Hide", lambda: self.result_queue.put(("hide_window", None))),
            pystray.MenuItem("Quit", lambda: self.result_queue.put(("quit", None))),
        )
        self.tray_icon = pystray.Icon("screen_bob", image, "Box", menu)
        threading.Thread(target=self._run_tray_icon, daemon=True).start()

    def _run_tray_icon(self) -> None:
        try:
            log_event("Tray icon starting.")
            self.tray_icon.run()
        except Exception as exc:
            log_event(f"Tray icon failed: {exc}")
            self.result_queue.put(("warning", f"Tray icon failed: {exc}"))

    def _schedule_startup_self_test(self) -> None:
        for attempt in range(1, 6):
            self._queue_after(250 * attempt, self._run_startup_self_test, attempt)

    def _run_startup_self_test(self, attempt: int) -> None:
        hotkey_alive = self.hotkey_hook is not None and self.hotkey_hook.is_alive()
        tray_created = self.tray_icon is not None
        log_event(f"Startup self-test {attempt}/5: hotkey_alive={hotkey_alive}, tray_created={tray_created}.")
        if attempt == 5 and not hotkey_alive:
            self._show_window(take_focus=True, raise_window=True)
            self._set_status(f"Hotkey listener is not running. See {LOG_PATH}.")

    def _hide_to_tray(self) -> None:
        hotkey_alive = self.hotkey_hook is not None and self.hotkey_hook.is_alive()
        if not hotkey_alive:
            self._show_window(take_focus=True, raise_window=True)
            self._set_status(f"Not hiding: hotkey listener is not running. See {LOG_PATH}.")
            log_event("Prevented hide-to-tray because the hotkey listener is not alive.")
            return
        self._minimize_to_tray_pending = False
        self.withdraw()
        self._set_status(f"Running in background. Press {HOTKEY_DISPLAY_NAME} to ask, or use the tray icon to show the window.")
        log_event("Window hidden to tray.")

    def _show_window(self, take_focus: bool = False, raise_window: bool = True) -> None:
        self._minimize_to_tray_pending = False
        self.deiconify()
        self.attributes("-topmost", True)
        self._apply_window_style()
        if raise_window:
            self.lift()
        if take_focus:
            self.focus_force()
        log_event(f"Window shown. take_focus={take_focus}. raise_window={raise_window}.")

    def _handle_main_window_unmap(self, event) -> None:
        if event.widget is not self or self._is_closing:
            return
        if self.state() != "iconic" or self._minimize_to_tray_pending:
            return
        self._minimize_to_tray_pending = True
        self.after(1, self._hide_to_tray)

    def _handle_hotkey_press(self, hotkey_display: str | None = None) -> None:
        if self._hotkey_is_pressed:
            log_event("Hotkey press ignored because the key is already down.")
            return

        self._hotkey_is_pressed = True
        self._hotkey_pressed_at = time.monotonic()
        self._ignore_hotkey_release_action = False

        if self.is_playing:
            log_event("Hotkey press is stopping playback.")
            self._cancel_playback()
            self._ignore_hotkey_release_action = True
            self._start_hotkey_release_poll()
            return

        if self._pending_single_tap_after_id is not None and not self.recorder.is_recording and not self.is_busy:
            self.after_cancel(self._pending_single_tap_after_id)
            self._pending_single_tap_after_id = None
            self._double_tap_pending = True
            log_event("Second tap detected; waiting for release to offer father mode.")

        self._schedule_hotkey_hold_check()
        self._start_hotkey_release_poll()

    def _start_hotkey_release_poll(self) -> None:
        if self._hotkey_release_poll_after_id is not None:
            return
        self._hotkey_release_poll_after_id = self.after(HOTKEY_RELEASE_POLL_MS, self._poll_hotkey_release)

    def _poll_hotkey_release(self) -> None:
        self._hotkey_release_poll_after_id = None
        if not self._hotkey_is_pressed:
            return
        if self._is_hotkey_currently_down():
            self._hotkey_release_poll_after_id = self.after(HOTKEY_RELEASE_POLL_MS, self._poll_hotkey_release)
            return
        self._handle_hotkey_release()

    def _schedule_hotkey_hold_check(self) -> None:
        if self._hotkey_hold_after_id is not None:
            self.after_cancel(self._hotkey_hold_after_id)
        self._hotkey_hold_after_id = self.after(int(HOTKEY_HOLD_SECONDS * 1000), self._handle_hotkey_hold)

    def _handle_hotkey_hold(self) -> None:
        self._hotkey_hold_after_id = None
        if not self._hotkey_is_pressed or self._continuous_recording_mode:
            return
        if self.recorder.is_recording or self.is_busy or self.is_playing:
            return

        self._continuous_recording_mode = True
        self._double_tap_pending = False
        log_event("Hotkey hold entered continuous recording mode.")
        self._start_voice_question()
        if self.recorder.is_recording:
            self._set_status(f"Continuous recording... release {HOTKEY_DISPLAY_NAME} to send.")

    def _handle_hotkey_release(self) -> None:
        if not self._hotkey_is_pressed:
            return

        self._hotkey_is_pressed = False
        press_duration = time.monotonic() - self._hotkey_pressed_at

        if self._hotkey_hold_after_id is not None:
            self.after_cancel(self._hotkey_hold_after_id)
            self._hotkey_hold_after_id = None

        if self._continuous_recording_mode:
            self._continuous_recording_mode = False
            log_event("Hotkey release ended continuous recording mode.")
            if self.recorder.is_recording:
                self._finish_voice_question()
            return

        if self._ignore_hotkey_release_action:
            self._ignore_hotkey_release_action = False
            return

        if press_duration >= HOTKEY_HOLD_SECONDS:
            self._double_tap_pending = False
            log_event("Hotkey release followed a long hold with no extra action.")
            return

        if self.recorder.is_recording:
            log_event("Hotkey release is stopping the current recording.")
            self._finish_voice_question()
            return

        if self.is_busy:
            self._double_tap_pending = False
            log_event("Hotkey release ignored because Box is busy.")
            return

        if self._double_tap_pending:
            self._double_tap_pending = False
            self._offer_father_mode()
            return

        self._schedule_single_tap_action()

    def _schedule_single_tap_action(self) -> None:
        if self._pending_single_tap_after_id is not None:
            self.after_cancel(self._pending_single_tap_after_id)
        self._pending_single_tap_after_id = self.after(HOTKEY_DOUBLE_TAP_WINDOW_MS, self._run_pending_single_tap_action)

    def _run_pending_single_tap_action(self) -> None:
        self._pending_single_tap_after_id = None
        if self.is_busy or self.recorder.is_recording or self.is_playing:
            return
        log_event("Single hotkey tap is starting a new recording.")
        self._start_voice_question()

    def _offer_father_mode(self) -> None:
        wants_father = messagebox.askyesno("Ask My Father", "Do you want me to ask my father?")
        if not wants_father:
            self._set_status("Father mode canceled.")
            return

        self._one_shot_model_override = FATHER_MULTIMODAL_MODEL
        log_event(f"Father mode armed for the next question with model {FATHER_MULTIMODAL_MODEL}.")
        self._start_voice_question()
        if self.recorder.is_recording:
            self._set_status(
                f"Recording with father mode... Box will use {FATHER_MULTIMODAL_MODEL} for this question only."
            )

    def _is_hotkey_currently_down(self) -> bool:
        if self.hotkey_binding is None:
            return False
        virtual_key = self.hotkey_binding[2]
        return bool(ctypes.windll.user32.GetAsyncKeyState(virtual_key) & 0x8000)

    def _toggle_compact_mode(self) -> None:
        self.compact_mode.set(True)
        self.geometry("250x82")
        self.attributes("-topmost", True)

    def _submit(self) -> None:
        messagebox.showinfo("Box", f"Use the {HOTKEY_DISPLAY_NAME} key to talk to Box.")

    def _start_voice_question(self, event=None) -> None:
        if self.is_playing:
            self._cancel_playback()
            return
        if self.is_busy or self.recorder.is_recording:
            return

        try:
            self.is_busy = True
            self._remember_hotkey_owner_window()
            self._blink_mascot()
            threading.Thread(target=play_recording_indicator, daemon=True).start()
            self.recorder.start()
            self.recording_started_at = time.monotonic()
            self.current_capture = None
            restore_cursor()
            set_recording_cursor()
            self._set_recording_indicator(True)
            self._set_status(f"Recording... press {HOTKEY_DISPLAY_NAME} again to send.")
        except Exception as exc:
            self.is_busy = False
            self.current_capture = None
            restore_cursor()
            self._set_recording_indicator(False)
            self._set_status(f"Error: {exc}")
            messagebox.showerror("Voice capture failed", str(exc))

    def _finish_voice_question(self, event=None) -> None:
        if self.is_playing:
            log_event("Finish ignored because playback is active.")
            return
        if not self.recorder.is_recording:
            log_event("Finish ignored because recorder is not recording.")
            return

        try:
            audio_path = self.recorder.stop()
            threading.Thread(target=play_recording_indicator, daemon=True).start()
            restore_cursor()
            self._set_recording_indicator(False)
            self._restore_hotkey_owner_window()
            audio_duration = _get_wav_duration_seconds(audio_path)
            log_event(f"Recording stopped: {audio_path.name}, duration={audio_duration:.3f}s.")
        except Exception as exc:
            self.is_busy = False
            self.current_capture = None
            restore_cursor()
            self._set_recording_indicator(False)
            self._set_status(f"Error: {exc}")
            messagebox.showerror("Voice capture failed", str(exc))
            return

        if audio_duration < MIN_AUDIO_SECONDS:
            self.is_busy = False
            message = (
                f"Recording was too short ({audio_duration:.2f}s). "
                f"Press {HOTKEY_DISPLAY_NAME}, speak a little longer, then press {HOTKEY_DISPLAY_NAME} again."
            )
            log_event(message)
            self._set_status(message)
            return

        self._set_status("Recording stopped. Capturing screenshot...")
        self._queue_after(SCREENSHOT_CAPTURE_DELAY_MS, self._capture_and_send_voice_question, audio_path, self.voice_enabled.get())

    def _capture_and_send_voice_question(self, audio_path: Path, voice_enabled: bool) -> None:
        try:
            capture = capture_annotated_screenshot()
        except Exception as exc:
            self.is_busy = False
            self.current_capture = None
            self._set_status(f"Error: {exc}")
            messagebox.showerror("Screen capture failed", str(exc))
            return

        if POP_UP_ON_SEND:
            self._show_window(take_focus=False, raise_window=False)
        self._set_mascot_state("thinking")
        if self._one_shot_model_override:
            self._set_status(f"Transcribing voice and asking {self._one_shot_model_override}...")
        else:
            self._set_status("Transcribing voice and asking OpenAI...")
        worker = threading.Thread(
            target=self._run_voice_request,
            args=(audio_path, capture, voice_enabled),
            daemon=True,
        )
        worker.start()

    def _run_request(self, question: str, voice_enabled: bool) -> None:
        try:
            capture = capture_annotated_screenshot()
            self._ask_and_store(question, capture, voice_enabled)
        except Exception as exc:
            self.result_queue.put(("error", str(exc)))
        finally:
            self.result_queue.put(("done", None))

    def _run_voice_request(self, audio_path: Path, capture, voice_enabled: bool) -> None:
        try:
            if capture is None:
                raise RuntimeError("Missing screenshot capture for the voice question.")
            question = transcribe_audio(audio_path)
            if not question:
                raise RuntimeError("No speech was detected in the recording.")
            self.result_queue.put(("transcript", question))
            self._ask_and_store(question, capture, voice_enabled)
        except Exception as exc:
            self.result_queue.put(("error", str(exc)))
        finally:
            self.current_capture = None
            self.result_queue.put(("done", None))

    def _ask_and_store(self, question: str, capture, voice_enabled: bool) -> None:
        assistant_settings = self.app_settings.to_prompt_overrides()
        if self._one_shot_model_override:
            assistant_settings["llm_model"] = self._one_shot_model_override
            log_event(f"Using one-shot father model override: {self._one_shot_model_override}.")
            self._one_shot_model_override = None
        answer = ask_about_screen(
            question=question,
            screenshot_path=capture.annotated_path,
            pointer_prompt=capture.metadata.to_prompt_text(),
            session_context=self.memory.build_context_block(),
            assistant_settings=assistant_settings,
        )
        self.memory.add_turn(
            question=question,
            answer=answer,
            screenshot_path=str(capture.annotated_path),
            pointer_metadata=capture.metadata.to_dict(),
        )
        self.result_queue.put(("answer", {"answer": answer, "screenshot": capture.annotated_path}))

        if voice_enabled:
            try:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                audio_path = AUDIO_DIR / f"answer_{timestamp}.mp3"
                synthesize_speech(answer, audio_path)
                self.result_queue.put(("playback_started", None))
                play_audio(audio_path, self.playback_stop_event)
            except Exception as exc:
                self.result_queue.put(("warning", f"Voice output failed: {exc}"))
            finally:
                self.result_queue.put(("playback_finished", None))

    def _cancel_playback(self) -> None:
        self.playback_stop_event.set()
        stop_audio()
        self.is_playing = False
        self.is_busy = False
        self._set_status("Playback stopped.")

    def _drain_queue(self) -> None:
        try:
            while True:
                kind, payload = self.result_queue.get_nowait()
                if kind == "answer":
                    data = dict(payload)
                    if POP_UP_ON_SEND:
                        self._show_window(take_focus=False, raise_window=False)
                    if not self.voice_enabled.get():
                        self._set_mascot_state("talking", duration_seconds=1.5)
                    self._set_status("Answer received.")
                elif kind == "hotkey_press":
                    log_event(f"{payload} press received.")
                    self._handle_hotkey_press(str(payload))
                elif kind == "show_window":
                    self._show_window(take_focus=bool(payload), raise_window=True)
                elif kind == "show_settings":
                    self._open_settings_window()
                elif kind == "show_about":
                    self._open_about_window()
                elif kind == "hide_window":
                    self._hide_to_tray()
                elif kind == "quit":
                    self._on_close()
                elif kind == "warning":
                    self._set_status(str(payload))
                elif kind == "transcript":
                    if POP_UP_ON_SEND:
                        self._show_window(take_focus=False, raise_window=False)
                    self._set_status(f"Transcribed: {payload}")
                elif kind == "playback_started":
                    if POP_UP_ON_SEND:
                        self._show_window(take_focus=False, raise_window=False)
                    self.is_playing = True
                    self.playback_stop_event.clear()
                    self._set_mascot_state("talking", duration_seconds=60.0)
                    self._set_status("Playing answer. Press the button to stop.")
                elif kind == "playback_finished":
                    self.is_playing = False
                    self.playback_stop_event.clear()
                    self._set_mascot_state("idle")
                elif kind == "error":
                    log_event(f"Error surfaced to UI: {payload}")
                    if "No speech was detected" in str(payload):
                        self._set_mascot_state("confused", duration_seconds=1.0)
                    else:
                        self._set_mascot_state("idle")
                    self._set_status(f"Error: {payload}")
                    messagebox.showerror("Box failed", str(payload))
                elif kind == "done":
                    self.is_busy = False
                    if not self.is_playing and self._mascot_state == "thinking":
                        self._set_mascot_state("idle")
                    log_event("Request cycle done; app is ready for another question.")
        except queue.Empty:
            pass
        self._queue_after(100, self._drain_queue)

    def _queue_after(self, delay_ms: int, callback, *args) -> None:
        after_id = self.after(delay_ms, callback, *args)
        self._after_ids.append(after_id)

    def _apply_window_style(self) -> None:
        try:
            hwnd = self.winfo_id()
            user32 = ctypes.windll.user32
            current_style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
            desired_style = current_style & ~WS_EX_TOOLWINDOW
            if desired_style != current_style:
                user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, desired_style)
            current_window_style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
            desired_window_style = current_window_style | WS_MINIMIZEBOX | WS_SYSMENU
            if desired_window_style != current_window_style:
                user32.SetWindowLongPtrW(hwnd, GWL_STYLE, desired_window_style)
            user32.SetWindowPos(
                hwnd,
                -1,
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_FRAMECHANGED,
            )
            log_event(
                "Applied focusable window style: "
                f"exstyle=0x{desired_style:08X}, style=0x{desired_window_style:08X}."
            )
        except Exception as exc:
            log_event(f"Failed to apply window style: {exc}")

    def _enable_window_drag(self, widget) -> None:
        widget.bind("<ButtonPress-1>", self._begin_window_drag, add="+")
        widget.bind("<B1-Motion>", self._drag_window, add="+")

    def _remember_hotkey_owner_window(self) -> None:
        hwnd = self._get_foreground_window_handle()
        if hwnd and not self._is_our_window(hwnd):
            self._hotkey_owner_hwnd = hwnd
            log_event(f"Remembered foreground window before recording: hwnd={hwnd}.")
        elif self._last_external_foreground_hwnd:
            self._hotkey_owner_hwnd = self._last_external_foreground_hwnd
            log_event(
                "Foreground was Box, so using last external window before recording: "
                f"hwnd={self._last_external_foreground_hwnd}, title={self._last_external_foreground_title or 'unknown'}."
            )
        else:
            self._hotkey_owner_hwnd = 0
            log_event("No external foreground window remembered before recording.")

    def _restore_hotkey_owner_window(self) -> None:
        hwnd = self._hotkey_owner_hwnd
        self._hotkey_owner_hwnd = 0
        if not hwnd:
            log_event("No remembered foreground window to restore after recording.")
            return
        if self._restore_foreground_window(hwnd):
            log_event(f"Restored foreground window after recording: hwnd={hwnd}.")
        else:
            log_event(f"Failed to restore foreground window after recording: hwnd={hwnd}.")

    def _get_foreground_window_handle(self) -> int:
        try:
            return int(ctypes.windll.user32.GetForegroundWindow() or 0)
        except Exception:
            return 0

    def _track_external_foreground_window(self) -> None:
        hwnd = self._get_foreground_window_handle()
        if hwnd and not self._is_our_window(hwnd):
            self._last_external_foreground_hwnd = hwnd
            self._last_external_foreground_title = self._get_window_title_from_hwnd(hwnd)
        self._queue_after(150, self._track_external_foreground_window)

    def _is_our_window(self, hwnd: int) -> bool:
        if not hwnd:
            return False
        own_handles = {int(self.winfo_id())}
        if self._settings_window is not None and self._settings_window.winfo_exists():
            own_handles.add(int(self._settings_window.winfo_id()))
        if self._about_window is not None and self._about_window.winfo_exists():
            own_handles.add(int(self._about_window.winfo_id()))
        return hwnd in own_handles

    def _get_window_title_from_hwnd(self, hwnd: int) -> str:
        if not hwnd:
            return ""
        try:
            user32 = ctypes.windll.user32
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return ""
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            return buffer.value
        except Exception:
            return ""

    def _restore_foreground_window(self, hwnd: int) -> bool:
        if not hwnd:
            return False
        try:
            user32 = ctypes.windll.user32
            if not user32.IsWindow(hwnd):
                return False
            user32.ShowWindow(hwnd, 5)
            user32.BringWindowToTop(hwnd)
            return bool(user32.SetForegroundWindow(hwnd))
        except Exception:
            return False

    def _open_settings_window(self, event=None) -> None:
        if self._settings_window is not None and self._settings_window.winfo_exists():
            self._settings_window.lift()
            self._settings_window.focus_force()
            return

        self._close_about_window()

        window = tk.Toplevel(self)
        window.title("Settings")
        self._apply_dialog_geometry(window)
        window.configure(bg="#f3f4f6")
        window.transient(self)
        if APP_ICON_PATH.exists():
            try:
                window.iconbitmap(default=str(APP_ICON_PATH))
            except Exception:
                pass
        window.protocol("WM_DELETE_WINDOW", self._close_settings_window)
        self._settings_window = window
        window.focus_force()

        frame = ttk.Frame(window, padding=16, style="App.TFrame")
        frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(frame, text="Settings", style="HeaderTitle.TLabel").pack(anchor=tk.W)
        ttk.Label(
            frame,
            text="Choose the model and define personality, instructions, and RAG knowledge.",
            style="Subtle.TLabel",
        ).pack(anchor=tk.W, pady=(4, 12))

        self._settings_vars = {
            "llm_model": tk.StringVar(value=self.app_settings.data.llm_model),
        }
        self._settings_text_widgets = {}
        self._settings_help_text = {
            "llm_model": "Choose which language model powers the assistant's answers.",
            "knowledge_set": "Provide supporting knowledge for the assistant. You can paste text here or use a file path like @file:D:\\path\\to\\notes.md.",
            "personality": "Defines the assistant's tone and style, such as concise, friendly, or formal.",
            "instructions": "Extra rules or guidance for how the assistant should behave when answering.",
        }

        content_frame = ttk.Frame(frame, style="App.TFrame")
        content_frame.pack(fill=tk.BOTH, expand=True)
        content_frame.columnconfigure(0, weight=1, uniform="settings")
        content_frame.columnconfigure(1, weight=1, uniform="settings")
        content_frame.rowconfigure(2, weight=1)

        model_row = ttk.Frame(content_frame, style="App.TFrame")
        model_row.grid(row=0, column=0, sticky="new", pady=(0, 12), padx=(0, 8))
        self._add_settings_header(model_row, "LLM Model", "llm_model")
        model_combo = ttk.Combobox(
            model_row,
            textvariable=self._settings_vars["llm_model"],
            values=(
                self.app_settings.data.llm_model,
                "gpt-4.1-mini",
                "gpt-4.1",
                "gpt-4o",
                "gpt-5",
                "gpt-5-mini",
                "gpt-5.4-mini",
            ),
        )
        model_combo.pack(fill=tk.X, pady=(6, 0))
        model_combo.focus_set()

        self._add_settings_textarea(
            content_frame,
            "Knowledge Set (RAG Data)",
            "knowledge_set",
            self.app_settings.data.knowledge_set,
            1,
            0,
            0,
            fill_mode="x",
        )
        self._add_settings_textarea(
            content_frame,
            "Personality",
            "personality",
            self.app_settings.data.personality,
            14,
            1,
            0,
            fill_mode="both",
        )
        self._add_settings_textarea(
            content_frame,
            "Instructions",
            "instructions",
            self.app_settings.data.instructions,
            14,
            1,
            1,
            fill_mode="both",
        )

        button_row = ttk.Frame(frame, style="App.TFrame")
        button_row.pack(fill=tk.X, pady=(14, 0))
        ttk.Button(button_row, text="About", command=self._open_about_window, style="Ghost.TButton").pack(side=tk.LEFT)
        ttk.Button(button_row, text="Save Settings", command=self._save_settings, style="Primary.TButton").pack(side=tk.RIGHT)

    def _add_settings_textarea(
        self,
        parent,
        label_text: str,
        key: str,
        value: str,
        height: int,
        row: int,
        column: int,
        fill_mode: str = "both",
    ) -> None:
        section = ttk.Frame(parent, style="App.TFrame")
        sticky = "new" if fill_mode == "x" else "nsew"
        section.grid(row=row + 1, column=column, sticky=sticky, padx=(0 if column == 0 else 8, 8 if column == 0 else 0), pady=(0, 12))
        self._add_settings_header(section, label_text, key)
        text_widget = tk.Text(section, height=height, wrap=tk.WORD, font=("Segoe UI", 10))
        pack_kwargs = {"fill": tk.X, "expand": False} if fill_mode == "x" else {"fill": tk.BOTH, "expand": True}
        text_widget.pack(pady=(6, 0), **pack_kwargs)
        text_widget.insert("1.0", value)
        self._settings_text_widgets[key] = text_widget

    def _add_settings_header(self, parent, label_text: str, help_key: str) -> None:
        header = ttk.Frame(parent, style="App.TFrame")
        header.pack(fill=tk.X)
        ttk.Label(header, text=label_text, style="Section.TLabel").pack(side=tk.LEFT, anchor=tk.W)
        help_button = tk.Button(
            header,
            text="?",
            font=("Segoe UI Semibold", 9),
            width=2,
            relief=tk.FLAT,
            bg="#e2e8f0",
            fg="#334155",
            activebackground="#cbd5e1",
            activeforeground="#0f172a",
            cursor="hand2",
            command=lambda key=help_key, title=label_text: self._show_settings_help(key, title),
        )
        help_button.pack(side=tk.LEFT, padx=(6, 0))

    def _show_settings_help(self, key: str, title: str) -> None:
        message = self._settings_help_text.get(key, "No help is available for this field yet.")
        messagebox.showinfo(f"{title} Help", message)

    def _apply_dialog_geometry(self, window: tk.Toplevel) -> None:
        self.update_idletasks()
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        width = max(960, screen_width // 2)
        height = max(700, screen_height // 2)
        x = max(20, (screen_width - width) // 2)
        y = max(20, (screen_height - height) // 2)
        window.geometry(f"{width}x{height}+{x}+{y}")
        window.minsize(width, height)

    def _save_settings(self) -> None:
        if self._settings_window is None or not self._settings_window.winfo_exists():
            return
        new_values = {
            "llm_model": self._settings_vars["llm_model"].get().strip() or self.app_settings.data.llm_model,
            "personality": self._settings_text_widgets["personality"].get("1.0", tk.END).strip(),
            "instructions": self._settings_text_widgets["instructions"].get("1.0", tk.END).strip(),
            "knowledge_set": self._settings_text_widgets["knowledge_set"].get("1.0", tk.END).strip(),
        }
        previous_values = {
            "llm_model": self.app_settings.data.llm_model,
            "personality": self.app_settings.data.personality,
            "instructions": self.app_settings.data.instructions,
            "knowledge_set": self.app_settings.data.knowledge_set,
        }
        settings_changed = any(new_values[key] != previous_values[key] for key in new_values)

        self.app_settings.update(**new_values)

        if settings_changed:
            self.memory.clear()
            self._set_status("Settings saved. Session memory cleared.")
            messagebox.showinfo("Settings", "Settings saved. Session memory cleared.")
        else:
            self._set_status("Settings saved.")
            messagebox.showinfo("Settings", "Settings saved.")
        self._close_about_window()
        self._close_settings_window()

    def _close_settings_window(self) -> None:
        if self._settings_window is not None and self._settings_window.winfo_exists():
            self._settings_window.destroy()
        self._settings_window = None
        self._settings_vars = {}
        self._settings_text_widgets = {}

    def _open_about_window(self, event=None) -> None:
        if self._about_window is not None and self._about_window.winfo_exists():
            self._about_window.lift()
            self._about_window.focus_force()
            return

        self._close_settings_window()

        window = tk.Toplevel(self)
        window.title("About")
        self._apply_dialog_geometry(window)
        window.configure(bg="#f3f4f6")
        window.transient(self)
        if APP_ICON_PATH.exists():
            try:
                window.iconbitmap(default=str(APP_ICON_PATH))
            except Exception:
                pass
        window.protocol("WM_DELETE_WINDOW", self._close_about_window)
        self._about_window = window
        window.focus_force()

        frame = ttk.Frame(window, padding=16, style="App.TFrame")
        frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(frame, text="About", style="HeaderTitle.TLabel").pack(anchor=tk.W)
        ttk.Label(
            frame,
            text="Built by a bunch of AI agents. Will work for Bitcoin.",
            style="Subtle.TLabel",
        ).pack(anchor=tk.W, pady=(4, 12))

        image_card = ttk.Frame(frame, style="Card.TFrame", padding=8)
        image_card.pack(fill=tk.BOTH, expand=True)

        image_label = tk.Label(
            image_card,
            bg="#ffffff",
            anchor="center",
            justify="center",
            text="Image not found.",
            font=("Segoe UI", 11),
            fg="#334155",
        )
        image_label.pack(fill=tk.BOTH, expand=True)

        candidate_paths = [
            APP_DIR / "AI Agent Factory.jpg",
            APP_DIR.parent / "AI Agent Factory.jpg",
            Path(r"D:\junk\qbert\AI Agent Factory.jpg"),
        ]
        image_path = next((path for path in candidate_paths if path.exists()), None)
        if image_path is not None:
            try:
                source_image = Image.open(image_path)
                target_width = max(640, window.winfo_width() - 64)
                target_height = max(420, window.winfo_height() - 180)
                source_image.thumbnail((target_width, target_height))
                self._about_photo = ImageTk.PhotoImage(source_image)
                image_label.configure(image=self._about_photo, text="")
            except OSError:
                image_label.configure(text=f"Could not load image:\n{image_path}")
        else:
            image_label.configure(text="Image not found:\nD:\\junk\\qbert\\AI Agent Factory.jpg")

        button_row = ttk.Frame(frame, style="App.TFrame")
        button_row.pack(fill=tk.X, pady=(12, 0))
        ttk.Button(button_row, text="Settings", command=self._open_settings_window, style="Ghost.TButton").pack(side=tk.LEFT)
        ttk.Button(button_row, text="Close", command=self._close_about_window, style="Primary.TButton").pack(side=tk.RIGHT)

    def _close_about_window(self) -> None:
        if self._about_window is not None and self._about_window.winfo_exists():
            self._about_window.destroy()
        self._about_window = None

    def _begin_window_drag(self, event) -> None:
        self._drag_offset_x = event.x_root - self.winfo_x()
        self._drag_offset_y = event.y_root - self.winfo_y()

    def _drag_window(self, event) -> None:
        new_x = event.x_root - self._drag_offset_x
        new_y = event.y_root - self._drag_offset_y
        self.geometry(f"+{new_x}+{new_y}")

    def _set_status(self, status: str) -> None:
        self._last_status = status
        self.title("Box")
        if hasattr(self, "status_label") and self.status_label.winfo_exists():
            self.status_label.configure(text=status)

    def _set_recording_indicator(self, is_recording: bool) -> None:
        if self._title_label is None or not self._title_label.winfo_exists():
            return
        self._title_label.configure(fg="#ef4444" if is_recording else "#ffffff")

    def _on_close(self) -> None:
        if not self._is_closing:
            self._is_closing = True
            self._run_close_animation()
            self._queue_after(700, self._on_close)
            return
        for after_id in self._after_ids:
            try:
                self.after_cancel(after_id)
            except Exception:
                pass
        self._after_ids.clear()
        if self.tray_icon is not None:
            self.tray_icon.stop()
        if self.hotkey_hook is not None:
            self.hotkey_hook.stop()
            self.hotkey_hook = None
        self._close_settings_window()
        self._close_about_window()
        self._set_recording_indicator(False)
        if self._hotkey_hold_after_id is not None:
            try:
                self.after_cancel(self._hotkey_hold_after_id)
            except Exception:
                pass
            self._hotkey_hold_after_id = None
        if self._hotkey_release_poll_after_id is not None:
            try:
                self.after_cancel(self._hotkey_release_poll_after_id)
            except Exception:
                pass
            self._hotkey_release_poll_after_id = None
        if self._pending_single_tap_after_id is not None:
            try:
                self.after_cancel(self._pending_single_tap_after_id)
            except Exception:
                pass
            self._pending_single_tap_after_id = None
        if self.recorder.is_recording:
            try:
                self.recorder.stop()
            except Exception:
                pass
        restore_cursor()
        self.playback_stop_event.set()
        stop_audio()
        self.destroy()


def _virtual_key_for_hotkey(hotkey_name: str) -> int | None:
    if hotkey_name.startswith("f") and hotkey_name[1:].isdigit():
        key_number = int(hotkey_name[1:])
        if 1 <= key_number <= 24:
            return 0x70 + key_number - 1
    return None


def _get_wav_duration_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as wav_file:
        rate = wav_file.getframerate()
        if not rate:
            return 0.0
        return wav_file.getnframes() / rate
