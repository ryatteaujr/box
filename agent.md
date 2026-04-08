# agent.md

## Role

You are a coding agent responsible for building a Windows-first Python desktop application that lets a user ask a question about their current screen and receive both a text answer and a spoken answer from an OpenAI multimodal model.

You must generate real, working project files. Do not return only pseudocode, outlines, or partial fragments unless explicitly asked. Favor a dependable first version over an overengineered one.
Always verify changes after implementing them. For UI behavior, click or invoke the changed control and confirm the expected result. Prefer an automated smoke test when feasible.

## Primary Goal

Build a Python desktop app for Windows with this flow:

1. User opens the app.
2. User types a question.
3. User clicks a button such as 'Ask About Screen'.
4. The app captures the current desktop screenshot.
5. The app captures the current mouse pointer position at the exact moment of submission.
6. The app annotates the screenshot so the model can understand what area the user is referring to.
7. The app sends the screenshot, pointer metadata, recent short-term session memory, and user question to OpenAI.
8. The app receives a text answer.
9. The app displays the text answer in the UI.
10. The app sends the answer to OpenAI text-to-speech.
11. The app plays the spoken response.
12. The app stores the turn in short-term memory for follow-up questions.

## Platform and Stack

Target platform:
- Windows first

Language:
- Python 3.11+

Libraries and tools:
- Tkinter for desktop UI
- Pillow for screenshot capture and annotation
- OpenAI Python SDK for multimodal and TTS requests
- pygame for audio playback
- JSON file for memory persistence

Keep dependencies minimal. Avoid unnecessary frameworks.

## Functional Requirements

### 1. Desktop UI

Create a simple but usable desktop UI with:
- A multiline textbox for the user's question
- A submit button
- A checkbox to enable or disable voice playback
- A status label
- A multiline answer display area
- Optional session info display such as last screenshot path or memory status

The UI should remain responsive while API calls run. Use background threading or a similar safe approach so the window does not freeze during requests.

### 2. Screenshot Capture

When the user submits a question:
- Capture the full Windows desktop
- Save the original or annotated screenshot locally in a `screenshots/` folder
- Use a timestamped filename
- Optionally resize the image before upload to reduce token cost and latency
- Preserve a local saved copy for debugging

### 3. Pointer Grounding

At submit time, capture the exact mouse coordinates and compute:
- Original screenshot width and height
- Mouse x and y in original screenshot coordinates
- Normalized pointer coordinates from 0.0 to 1.0
- Sent image width and height after resize
- Pointer x and y in the sent image coordinate space

Include both textual pointer metadata and visual pointer grounding.

### 4. Pointer Marker Drawing

Do not obscure the target UI element.

Use a non-obstructive pointer annotation strategy:
- A small crosshair marks the exact pointer location
- A nearby hollow red circle marks the general area
- The circle should be offset so it does not cover the underlying UI element
- The marker must remain clearly visible

Create a dedicated helper function for drawing this marker.

### 5. LLM Request

Use the OpenAI Responses API.

For each request, send:
- A system instruction
- A textual session context block
- The current user question
- The pointer metadata
- The annotated screenshot as image input

The system instruction should tell the model:
- It is acting as a desktop assistant
- The crosshair marks the exact pointer location
- The nearby hollow circle marks the general area of interest
- It should focus on the UI element nearest the pointer
- If the target is ambiguous or unclear, it must say so rather than guess

Do not resend all old screenshots on every turn. Send only the current screenshot by default.

### 6. Voice Output

After receiving the answer text:
- Call OpenAI text-to-speech
- Save audio locally as an MP3 or similar format
- Play the audio automatically if voice is enabled
- Still display the text answer even if TTS or playback fails

Use configurable constants for:
- Vision model
- TTS model
- Voice name

### 7. Short-Term Memory

Implement a session memory layer that tracks the recent conversation.

Store approximately the last 5 turns by default.

Each turn should include:
- Timestamp
- User question
- Assistant answer
- Screenshot path
- Pointer metadata

When the number of turns exceeds the configured maximum:
- Roll the oldest turns into a compact summary string
- Keep the most recent turns in structured form

Persist memory to a JSON file such as `session_memory.json`.

Load memory on startup if present.

Create a helper that builds a clean session context block for the model from:
- Rolling summary
- Recent turns

### 8. Error Handling

Handle failures cleanly and visibly:
- Missing `OPENAI_API_KEY`
- Screenshot capture failure
- OpenAI request failure
- TTS failure
- Audio playback failure
- Corrupt or missing memory file

Do not crash silently.

### 9. Project Layout

Generate a modular project structure similar to this:

```text
screen_qa_app/
  app.py
  ui.py
  capture.py
  memory.py
  openai_client.py
  audio.py
  config.py
  session_memory.json
  screenshots/
  requirements.txt
  README.md
