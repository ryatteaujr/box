# Box Distribution

## What is in this folder

- `Box.exe`
- `househasson-knowledge-base.md`
- `AI Agent Factory.jpg`
- `box_toolbox.ico`
- `.env.example`
- `app_settings.json`

If the build machine has Inno Setup installed, the packaging script also creates:

- `dist\installer\Box-Setup.exe`

## First run

1. Launch `Box.exe`.
2. When prompted, paste your OpenAI API key.
3. Press `F8` to start recording.
4. Press `F8` again to stop and send.

## Notes

- The default knowledge set points to the bundled `househasson-knowledge-base.md`.
- Settings changes clear saved session memory so new behavior starts fresh.
- If Windows asks for microphone permission, allow it.
- The installer version places Box in `Program Files` and can create a desktop shortcut named `Box`.

## Troubleshooting

- If no key prompt appears, create a `.env` file next to `Box.exe` with:
  `OPENAI_API_KEY=your_key_here`
- If audio does not record, check Windows microphone permissions.
