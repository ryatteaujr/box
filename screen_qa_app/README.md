# ScreenBob

A Windows-first Python desktop app that captures your current screen, marks the mouse pointer location, records a voice question, asks an OpenAI multimodal model to answer about that screen, and optionally speaks the answer aloud.

## Requirements

- Windows
- Python 3.11+
- An OpenAI API key in `.env` or the `OPENAI_API_KEY` environment variable

## Setup

```powershell
cd D:\junk\qbert\screen_qa_app
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Before running the app, edit `.env` and set:

```text
OPENAI_API_KEY=your_api_key_here
```

You can also set `OPENAI_API_KEY` in Windows environment variables if you prefer.

## How It Works

### Voice Flow

1. Press `F8` to start recording.
2. The app changes the mouse cursor and records your microphone while recording is active.
3. Press `F8` again when you are done talking.
4. The app restores the normal cursor, waits briefly, captures the full desktop, current pointer position, active program, and window under the mouse, then sends the recording, screenshot, metadata, and session context.
5. The app transcribes your voice, asks OpenAI about the screenshot, displays the answer, and optionally plays the answer aloud.
6. While the answer is playing, press `F8` to cancel playback.

When `POP_UP_ON_SEND` is enabled, the app window pops up after you stop recording and shows the transcript and answer while it is reading the response aloud.

The on-screen voice button remains as a fallback, but you do not need to click it during normal use.

### Background Mode

By default, the app starts as a normal visible window and registers `F8` as a global Windows hotkey. You can still work in other programs and press `F8` from any app to use ScreenBob in the background. This avoids the low-level keyboard hook behavior that can interfere with normal typing. Use the tray icon menu to hide or quit the app if you want.

At startup the app runs a short self-test loop to confirm the hotkey listener is alive before staying hidden. Diagnostics are written to `screen_qa_app.log` in the app folder.

### Typed Flow

1. Type a question in the app.
2. Click `Ask Typed Question About Screen`.
3. The app captures the current screen and pointer position, sends them with the question, displays the answer, and optionally plays the answer aloud.

### Compact Mode

Enable `Compact` to hide the text and answer panels and keep a small always-on-top controller.

The main window uses a modern assistant-panel layout with a dark header, status strip, transcript area, answer area, and bottom action bar.
The header includes a small mascot whose eyes follow the mouse. Answers can include clickable `https://` links, which open in your default browser.

Both flows save annotated screenshots in `screenshots/`, save audio files in `audio/`, and store recent turns in `session_memory.json` for follow-up context.

## Configuration

Edit `config.py` to change:

- `VISION_MODEL`
- `TRANSCRIPTION_MODEL`
- `TTS_MODEL`
- `VOICE_NAME`
- `TTS_SPEED`
- `TTS_INSTRUCTIONS`
- `MAX_IMAGE_DIMENSION`
- `RECENT_TURN_LIMIT`
- `MIC_SAMPLE_RATE`
- `MIC_CHANNELS`
- `HOTKEY_NAME`
- `HOTKEY_DISPLAY_NAME`
- `SCREENSHOT_CAPTURE_DELAY_MS`
- `START_HIDDEN_TO_TRAY`
- `HIDE_TO_TRAY_DELAY_MS`
- `POP_UP_ON_SEND`

Runtime settings are also available from the app:

- Click the mascot eyes to open `Settings`
- Click the `Box` title or use the tray menu to open `About`
- `Settings` lets you change the active LLM model, personality, instructions, and knowledge set
- When you stop recording, Box attempts to return keyboard focus to the window you were using before recording

### Website Proof Of Concept

To make Box answer questions about a website using a local markdown knowledge base:

1. Open `Settings`.
2. In `Knowledge Set (RAG Data)`, enter either:
   - the full markdown text, or
   - a file reference like `@file:D:\junk\qbert\profitpoint\househasson-knowledge-base.md`
3. Save settings.
4. Open the website in your browser.
5. Ask questions while pointing at the page or while the page is visible on screen.

This is a lightweight proof of concept, not a full retrieval pipeline. The app loads the referenced file into the model prompt as supporting context and combines it with the current screenshot and pointer location.

## Verification Rule

Always verify behavior after UI or interaction changes.

- Click the exact control that changed
- Confirm the expected window or action appears
- Run an automated smoke test when possible before calling the change done
- Check `screen_qa_app.log` for foreground-window restore messages when debugging hotkey focus issues
