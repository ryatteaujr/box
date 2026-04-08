from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from config import HOTKEY_DISPLAY_NAME, HOTKEY_NAME
from settings import AppSettings
from ui import ScreenQAApp


class SettingsWindowTests(unittest.TestCase):
    def _destroy_app(self, app: ScreenQAApp) -> None:
        try:
            if app._settings_window is not None and app._settings_window.winfo_exists():
                app._settings_window.destroy()
        except Exception:
            pass
        try:
            if app._about_window is not None and app._about_window.winfo_exists():
                app._about_window.destroy()
        except Exception:
            pass
        try:
            app.destroy()
        except Exception:
            pass

    def test_mascot_click_opens_settings_window(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "app_settings.json"
            app_settings = AppSettings(settings_path)
            app = ScreenQAApp(app_settings=app_settings, enable_background_services=False)
            try:
                app._open_settings_window()
                app.update_idletasks()
                self.assertIsNotNone(app._settings_window)
                self.assertTrue(app._settings_window.winfo_exists())
                self.assertIsNone(app.grab_current())
            finally:
                self._destroy_app(app)

    def test_saving_settings_persists_model_and_about_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "app_settings.json"
            app_settings = AppSettings(settings_path)
            app = ScreenQAApp(app_settings=app_settings, enable_background_services=False)
            try:
                app._open_settings_window()
                app._settings_vars["llm_model"].set("gpt-4.1")
                app._settings_text_widgets["about_bio"].delete("1.0", "end")
                app._settings_text_widgets["about_bio"].insert("1.0", "Builder of Box.")
                app._settings_text_widgets["bitcoin_address"].delete("1.0", "end")
                app._settings_text_widgets["bitcoin_address"].insert("1.0", "bc1-test-address")
                with patch("tkinter.messagebox.showinfo"):
                    app._save_settings()
                saved = AppSettings(settings_path)
                self.assertEqual(saved.data.llm_model, "gpt-4.1")
                self.assertEqual(saved.data.about_bio, "Builder of Box.")
                self.assertEqual(saved.data.bitcoin_address, "bc1-test-address")
            finally:
                self._destroy_app(app)

    def test_about_window_can_open_while_settings_is_open(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "app_settings.json"
            app_settings = AppSettings(settings_path)
            app = ScreenQAApp(app_settings=app_settings, enable_background_services=False)
            try:
                app._open_settings_window()
                app._open_about_window()
                app.update_idletasks()
                self.assertIsNotNone(app._settings_window)
                self.assertTrue(app._settings_window.winfo_exists())
                self.assertIsNotNone(app._about_window)
                self.assertTrue(app._about_window.winfo_exists())
                self.assertIsNone(app.grab_current())
            finally:
                self._destroy_app(app)

    def test_recording_remembers_foreground_window(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "app_settings.json"
            app_settings = AppSettings(settings_path)
            app = ScreenQAApp(app_settings=app_settings, enable_background_services=False)
            try:
                with (
                    patch.object(app, "_get_foreground_window_handle", return_value=43210),
                    patch.object(app.recorder, "start"),
                    patch("ui.play_recording_indicator"),
                    patch("ui.set_recording_cursor"),
                    patch("ui.restore_cursor"),
                ):
                    app._start_voice_question()
                self.assertEqual(app._hotkey_owner_hwnd, 43210)
            finally:
                self._destroy_app(app)

    def test_recording_uses_last_external_window_when_box_is_foreground(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "app_settings.json"
            app_settings = AppSettings(settings_path)
            app = ScreenQAApp(app_settings=app_settings, enable_background_services=False)
            try:
                app._last_external_foreground_hwnd = 99887
                app._last_external_foreground_title = "Editor"
                with (
                    patch.object(app, "_get_foreground_window_handle", return_value=app.winfo_id()),
                    patch.object(app.recorder, "start"),
                    patch("ui.play_recording_indicator"),
                    patch("ui.set_recording_cursor"),
                    patch("ui.restore_cursor"),
                ):
                    app._start_voice_question()
                self.assertEqual(app._hotkey_owner_hwnd, 99887)
            finally:
                self._destroy_app(app)

    def test_releasing_hotkey_restores_previous_foreground_window(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "app_settings.json"
            app_settings = AppSettings(settings_path)
            app = ScreenQAApp(app_settings=app_settings, enable_background_services=False)
            try:
                audio_path = Path(temp_dir) / "question.wav"
                audio_path.write_bytes(b"placeholder")
                app._hotkey_owner_hwnd = 43210
                app.recorder._stream = object()
                app.recorder._path = audio_path
                with (
                    patch.object(app.recorder, "stop", return_value=audio_path),
                    patch.object(app, "_restore_foreground_window", return_value=True) as restore_window,
                    patch.object(app, "_queue_after"),
                    patch("ui._get_wav_duration_seconds", return_value=1.0),
                    patch("ui.restore_cursor"),
                ):
                    app._finish_voice_question()
                restore_window.assert_called_once_with(43210)
                self.assertEqual(app._hotkey_owner_hwnd, 0)
            finally:
                self._destroy_app(app)

    def test_hotkey_listener_uses_configured_f8_key(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "app_settings.json"
            app_settings = AppSettings(settings_path)
            app = ScreenQAApp(app_settings=app_settings, enable_background_services=False)
            try:
                with patch("ui.HotkeyHook") as hook_cls:
                    hook = hook_cls.return_value
                    hook.is_alive.return_value = True
                    app._start_hotkey_listener()
                    hook_cls.assert_called_once()
                    _, kwargs = hook_cls.call_args
                    self.assertEqual(kwargs["virtual_key"], 0x77)
                    self.assertEqual(app.hotkey_binding, (HOTKEY_NAME, HOTKEY_DISPLAY_NAME, 0x77))
            finally:
                self._destroy_app(app)

    def test_hotkey_trigger_toggles_recording(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "app_settings.json"
            app_settings = AppSettings(settings_path)
            app = ScreenQAApp(app_settings=app_settings, enable_background_services=False)
            try:
                with patch.object(app, "_start_voice_question") as start_voice, patch.object(app, "_finish_voice_question") as finish_voice:
                    app._toggle_voice_from_hotkey(HOTKEY_DISPLAY_NAME)
                    start_voice.assert_called_once()
                    app.recorder._stream = object()
                    app._toggle_voice_from_hotkey(HOTKEY_DISPLAY_NAME)
                    finish_voice.assert_called_once()
            finally:
                self._destroy_app(app)


if __name__ == "__main__":
    unittest.main()
