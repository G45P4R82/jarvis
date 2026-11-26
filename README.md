# J.A.R.V.I.S

> Voice-first desktop assistant for Linux / Wayland, inspired by the one from Iron Man.
> Local STT (Whisper) + any LLM (OpenAI / Anthropic / Azure) + local TTS (Piper).
> PT-BR by default, easily switchable to other languages.

## Features

- 🎙️ **Global dictation**: press `F2`, speak, text is typed into the focused app (via `wtype`).
- 💬 **Voice question**: press `Shift+F2`, speak, LLM answers with text + voice.
- 🌊 **Streaming conversation**: continuous loop (listen → think → speak → listen) with context memory.
- 🧠 **Adaptive VAD**: calibrates ambient noise each turn, ignores clicks/coughs, responsive hangover.
- 🎨 **JARVIS-style GUI** (Kivy) with arc reactor, grid HUD and cyan theme.
- 🔒 **100% local** STT and TTS — only the LLM call leaves your machine (and you choose which provider).
- 🎯 **Multi-provider**: OpenAI, Anthropic, Azure OpenAI, Azure Anthropic (via opencode.json reuse).

## Status

Early but functional. Daily-driven by the author.

## Requirements

- Ubuntu 24.04 (or Debian-ish) with Wayland (GNOME tested).
- Python 3.11+.
- A microphone (USB headset recommended).
- An API key for your chosen LLM provider.

## Quick install

```bash
git clone https://github.com/G45P4R82/jarvis.git
cd jarvis
bash install.sh
```

The installer:
1. installs system packages (sox, wtype, portaudio, ffmpeg, wev…),
2. creates a Python venv and installs deps (faster-whisper, piper-tts, kivy, anthropic, psutil…),
3. downloads the Whisper `small` model (~460MB),
4. downloads a PT-BR Piper voice (`cadu-medium`, ~63MB),
5. downloads JARVIS fonts (Orbitron + JetBrains Mono),
6. creates `config.toml` from the example,
7. registers GNOME global shortcuts `F2` / `Shift+F2`,
8. adds a `.desktop` entry so you can find "J.A.R.V.I.S" in the apps menu.

## Configure your LLM

Edit `config.toml` after install. Two easy options:

**Option A — environment variable (recommended)**
```bash
export OPENAI_API_KEY=sk-...
# or
export ANTHROPIC_API_KEY=sk-ant-...
```
Then in `config.toml`:
```toml
[llm]
provider = "openai"
model = "gpt-4o-mini"
```

**Option B — reuse opencode.json** (if you use [opencode](https://opencode.ai)):
```toml
[llm]
provider = "openai"       # or "anthropic", "openai_azure"...
model = "gpt-4o-mini"
opencode_config = "~/.config/opencode/opencode.json"
```

## Usage

### GUI
```bash
./bin/voice-gui
```
Or launch "J.A.R.V.I.S" from your apps menu.

### CLI
```bash
./bin/voice-dictate    # toggle dictation
./bin/voice-ask        # toggle ask
./bin/voice-stream     # streaming conversation (Ctrl+C or say "tchau")
```

### Global shortcuts (GNOME)
| Key | Action |
|---|---|
| `F2` | Dictate (toggle) |
| `Shift+F2` | Ask (toggle) |

Change the shortcut via:
```bash
gsettings set org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/jarvis-dictate/ binding '<Super>d'
```

## Architecture

```
┌──────────┐  wav   ┌──────────────┐  text   ┌──────────────┐
│ mic  🎤  │──────▶│ faster-       │────────▶│ LLM          │
│ (16kHz)  │       │ whisper small │         │ (OpenAI,     │
└──────────┘       │ (local, CPU)  │         │  Anthropic,  │
                   └──────────────┘         │  Azure, …)   │
                                            └──────┬───────┘
                                                   │ text
                            ┌──────────────────────┴───────┐
                            ▼                              ▼
                     ┌─────────────┐              ┌─────────────┐
                     │ wtype /     │              │ piper 1.8+  │
                     │ wl-copy     │              │ (local TTS) │
                     └─────────────┘              └─────────────┘
```

### VAD (voice activity detection)
1. **Calibration** — measures ambient noise for ~400ms at turn start.
2. **Adaptive threshold** — `threshold = noise * vad_noise_margin` (default 2.5x).
3. **Start of speech** — requires `vad_min_voice_s` (0.25s) of continuous audio above threshold → ignores clicks.
4. **End of speech** — stops after `vad_silence_hangover_s` (0.8s) of silence post-voice.
5. **Timeout** — if no speech in `vad_max_wait_voice_s` (15s), ends the turn.

All tunable in `config.toml` under `[audio]`.

## File layout

```
jarvis/
├── install.sh              # one-shot installer
├── config.example.toml     # copy to config.toml
├── config.toml             # your config (gitignored)
├── bin/
│   ├── voice-core.py       # library: record, VAD, STT, type, LLM, TTS, streaming
│   ├── voice-dictate       # dictation toggle
│   ├── voice-ask           # question toggle
│   ├── voice-stream        # streaming CLI
│   └── voice-gui           # Kivy GUI (JARVIS theme)
├── gui/
│   ├── theme.py            # palette, fonts, state colors
│   ├── animations.py       # easing, smooth values
│   └── widgets/
│       ├── arc_reactor.py        # pulsing orbe (central hero)
│       ├── waveform.py           # mic level bars
│       ├── transcript.py         # terminal-style chat
│       ├── hud_button.py         # stroke-only buttons w/ chamfered corners
│       ├── status_chip.py        # on/off chips
│       ├── system_readout.py     # CPU/MEM/clock header
│       └── grid_background.py    # cyberpunk grid + vignette
├── assets/fonts/           # Orbitron + JetBrains Mono (gitignored, downloaded by installer)
├── models/                 # Whisper + Piper models (gitignored)
├── logs/                   # runtime logs (gitignored)
└── .venv/                  # Python env (gitignored)
```

## Troubleshooting

| Problem | Fix |
|---|---|
| Nothing happens on `F2` | `tail -f logs/voice.log` ; check `gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings` |
| "wtype failed" | app blocks synthetic input — falls back to clipboard, paste with Ctrl+V |
| Poor transcription | switch to `whisper.model_size = "medium"` (slower, better) |
| Wrong mic picked | set `audio.input_device_name` to a substring of your mic name |
| LLM 404 | your provider/endpoint/key is wrong; check env var and `config.toml` |
| Stuck recording | `rm /tmp/voice-*.pid /tmp/voice-*.stop` |
| `av` error in Whisper | `pip install 'av==13.1.0'` inside the venv |
| Piper crashes `"not a single codepoint"` | you have an old piper binary; make sure config uses `piper-tts` from pip (`python -m piper`) |

## Privacy

- STT and TTS run **100% on your machine**. Nothing leaves.
- `voice-dictate` **never** sends anything to the cloud.
- `voice-ask` and `voice-stream` send the transcribed text (not the audio) to your chosen LLM provider.
- No telemetry.

## Credits

- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) — Whisper inference.
- [Piper](https://github.com/OHF-Voice/piper1-gpl) — neural TTS.
- [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices) — PT-BR voices.
- [Google Fonts](https://fonts.google.com/) — Orbitron and JetBrains Mono (SIL OFL).

## License

MIT — see [LICENSE](LICENSE).
