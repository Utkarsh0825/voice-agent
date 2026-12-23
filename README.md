# Station Agent Trainer

Hands-free voice role-play for NYC Subway Station Agents. You are the agent at the booth; a local AI plays the
customer. When it ends you get coaching: what you missed, what to say instead and what to ask. No scores.

```bash
scripts/start.sh --open      # → http://127.0.0.1:8100
scripts/stop.sh              # also clears this run's logs
```

## How a session works
1. Pick a card or **Random customer**. The customer starts talking right away.
2. Just speak. A short pause ends your turn. Or set **Settings → Microphone → Booth button** and hold the on-screen
   button (or space bar) to talk, with your voice amplified like a booth speaker.
3. The app decides when it ends: the key steps are covered, the talk stops moving forward, you say goodbye, or the
   length limit is reached (Settings). **End conversation** stops it any time; 90 s of silence also ends it.
4. **Coaching notes** appear automatically.

Conversations are held in memory only and vanish when the app closes.

## Adding scenarios
- **In the app:** *Add scenario* (stored in `config/my_scenarios.json`).
- **In a file:** add entries to `config/daily_scenarios.json`. A step starting with `!` is safety-critical.
- Built-in scenarios with live MTA data are in `backend/app/scenarios.py`.

New entries show up without a restart.

## Models (all local, not in this repository)
| Job | Model | Folder under `models/` |
|---|---|---|
| Customer, step tracking, coaching | Qwen3-4B-Instruct-2507-4bit (default) or Llama-3.2-3B-Instruct-4bit | `llm/` |
| Speech to text | whisper.cpp large-v3-turbo q5 | `whisper/` |
| Voice | Kokoro-82M | `tts/` |

Runs on Apple Silicon (MLX). Needs `brew install whisper-cpp`, Python 3.11 (`backend/requirements.lock`) and
`npm install` in `frontend/`. Only the MTA alert, elevator and arrival feeds use the internet.

## Limits
Step tracking and coaching come from a 4B model and can be wrong, including invented details. This is practice
support, not official NYCT procedure.
